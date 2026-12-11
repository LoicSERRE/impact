"""Impact of changing a database column: `Model.field` or `table.column`."""
import ast
import pathlib
import re

from . import deps, gitutil, prisma, sqlscan
from .model import CHECK, HOMONYM, MODIFY, REFERENCE, TESTS, Hit

JS_EXT = deps.JS_EXT
PRISMA_OPS = ("findMany|findUnique|findUniqueOrThrow|findFirst|findFirstOrThrow|create|createMany|"
              "createManyAndReturn|update|updateMany|updateManyAndReturn|upsert|delete|deleteMany|"
              "count|aggregate|groupBy")
QUERY_RE = re.compile(r"\.\s*(\w+)\s*\.\s*(?:" + PRISMA_OPS + r")\s*\(")
DECL_RE = re.compile(r"^\s*(?:readonly\s+)?(\w+)\??\s*:")
OWNER_DECL_RE = re.compile(r"\b(?:interface|type|class)\s+(\w+)")


class Target:
    def __init__(self, models, spec):
        owner, _, name = spec.partition(".")
        if not owner or not name:
            raise ValueError(f"expected Model.field or table.column, got '{spec}'")
        self.models = models
        self.model = prisma.resolve(models, owner)
        self.field = None
        if self.model:
            self.field = self.model.fields.get(name) or next(
                (f for f in self.model.fields.values() if f.column == name), None)
        self.table = self.model.table if self.model else owner
        self.column = self.field.column if self.field else name
        self.prop = self.field.name if self.field else name
        self.name = self.model.name if self.model else owner
        self.homonyms = sorted(m.name for m in models.values()
                               if m is not self.model and any(f.name == self.prop or f.column == self.column
                                                              for f in m.fields.values() if not f.is_relation))
        self.homonym_tables = {models[n].table for n in self.homonyms}
        self.homonym_accessors = {models[n].accessor for n in self.homonyms}
        self.accessor = self.model.accessor if self.model else None
        # relation fields that lead to the target model, e.g. Institution.accounts
        self.relations = {f.name for m in models.values() for f in m.fields.values()
                          if self.model and f.is_relation and f.type == self.model.name}


def models_in(t, repo, path):
    return [m for m in t.models.values() if m.repo == repo and m.file == path]


def _schema_owner(models, line):
    """Model whose block contains `line` (models are listed in file order)."""
    best = None
    for m in sorted(models, key=lambda m: m.line):
        if m.line <= line:
            best = m
    return best


def _owner_hint(lines, idx):
    """Name of the interface/type/class enclosing line idx, if any (scan upwards)."""
    depth = 0
    for j in range(idx, max(-1, idx - 200), -1):
        text = lines[j]
        depth += text.count("}") - (text.count("{") if j != idx else 0)
        m = OWNER_DECL_RE.search(text)
        if m and depth <= 0:
            return m.group(1)
    return None


def _py_string_lines(text):
    """{line: value} for every string constant (docstrings included) of a Python file."""
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return {}
    out = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            end = getattr(node, "end_lineno", node.lineno) or node.lineno
            for ln in range(node.lineno, end + 1):
                out.setdefault(ln, node.value)
    return out


def analyze(ws, files, models, spec, result):
    t = Target(models, spec)
    if t.model and t.field:
        result.add(Hit(t.model.repo, t.model.file, t.field.line, MODIFY,
                       f"champ Prisma {t.name}.{t.prop}" + (f" (colonne {t.column})" if t.column != t.prop else ""),
                       "prisma"))
    elif t.model:
        result.notes.append(f"{t.name} n'a pas de champ '{spec.partition('.')[2]}' dans le schéma Prisma")
    else:
        result.notes.append(f"aucun modèle Prisma '{t.name}' : recherche SQL et texte sur {t.table}.{t.column}")
    if t.homonyms:
        result.notes.append(f"même nom de champ dans : {', '.join(t.homonyms)} (classés à part)")

    columns_by_table = {m.table: {f.column for f in m.fields.values() if not f.is_relation} for m in models.values()}
    sql_lines = set()
    for repo in ws.repos:
        root = pathlib.Path(repo.path)
        for path in files[repo.name]:
            if not path.endswith((".py", ".sql", ".sh")):
                continue
            text = (root / path).read_text(errors="replace")
            if t.column not in text:
                continue
            for line, table, col, how in sqlscan.scan(path, text, columns_by_table):
                migration = "/migrations/" in path
                if how == "unparsed":
                    if re.search(r"\b" + re.escape(t.column) + r"\b", col):
                        result.add(Hit(repo.name, path, line, REFERENCE if migration else CHECK,
                                       "SQL non analysable qui cite la colonne", "sql"))
                        sql_lines.add((repo.name, path, line))
                    continue
                if col != t.column:
                    continue
                tables = table.split("|")
                if t.table in tables:
                    if how == "ambiguous":
                        group, why = CHECK, f"SQL ambigu (tables {table})"
                    else:
                        group = REFERENCE if migration else TESTS if gitutil.is_test(path) else MODIFY
                        why = f"SQL {t.table}.{t.column}" + (" (migration appliquée)" if migration else "")
                elif t.homonym_tables & set(tables):
                    group, why = HOMONYM, f"SQL sur {table}"
                else:
                    continue
                result.add(Hit(repo.name, path, line, group, why, "sql"))
                sql_lines.add((repo.name, path, line))

    _text_mentions(ws, files, t, result, sql_lines)
    return t


def _text_mentions(ws, files, t, result, sql_lines):
    for repo in ws.repos:
        root = pathlib.Path(repo.path)
        by_file = {}
        for path, line, text in gitutil.grep(repo.path, t.prop, word=True):
            if "/generated/" in path:
                continue
            by_file.setdefault(path, []).append((line, text))
        if t.column != t.prop:
            for path, line, text in gitutil.grep(repo.path, t.column, word=True):
                by_file.setdefault(path, []).append((line, text))
        for path, hits in by_file.items():
            if gitutil.is_doc(path):
                for line, _ in hits:
                    result.add(Hit(repo.name, path, line, REFERENCE, "documentation", "text"))
                continue
            full = root / path
            content = full.read_text(errors="replace")
            lines = content.splitlines()
            if path.endswith(JS_EXT):
                queried = set(QUERY_RE.findall(content))
                via_relation = bool(t.relations) and re.search(
                    r"\b(" + "|".join(map(re.escape, t.relations)) + r")\s*:\s*(\{|true)", content)
                touches_target = (t.accessor in queried) or bool(via_relation)
                touches_homonym = bool(queried & t.homonym_accessors)
                calls = [(content.count("\n", 0, m.start()) + 1, m.group(1)) for m in QUERY_RE.finditer(content)]
                for line, text in hits:
                    result.add(_classify_js(repo.name, path, line, text, lines, t, touches_target, touches_homonym,
                                            _nearest_call(calls, line)))
            elif path.endswith(".py"):
                strings = _py_string_lines(content)
                for line, text in hits:
                    if (repo.name, path, line) in sql_lines:
                        continue
                    if gitutil.is_comment_line(text):
                        group, why = REFERENCE, "commentaire"
                    elif strings.get(line) == t.column:
                        group, why = CHECK, "clé de résultat SQL"
                    elif line in strings:
                        group, why = REFERENCE, "texte"
                    else:
                        group, why = CHECK, "même nom dans du code Python"
                    if group == CHECK and gitutil.is_test(path):
                        group = TESTS
                    result.add(Hit(repo.name, path, line, group, why, "text"))
            elif path.endswith(".prisma"):
                for line, text in hits:
                    owner = _schema_owner(models_in(t, repo.name, path), line)
                    if owner is not None and owner.name in t.homonyms:
                        result.add(Hit(repo.name, path, line, HOMONYM, f"champ du modèle {owner.name}", "prisma"))
                    elif owner is not None and t.model is owner and t.field and line == t.field.line:
                        continue
                    else:
                        result.add(Hit(repo.name, path, line, CHECK,
                                       f"schéma, modèle {owner.name if owner else '?'}", "prisma"))
            else:
                for line, text in hits:
                    if (repo.name, path, line) in sql_lines:
                        continue
                    if gitutil.is_comment_line(text) or "/migrations/" in path:
                        group, why = REFERENCE, "commentaire" if gitutil.is_comment_line(text) else "migration appliquée"
                    else:
                        group, why = CHECK, "même nom (fichier non analysé)"
                    result.add(Hit(repo.name, path, line, group, why, "text"))
    _propagation(ws, files, t, result)


def _nearest_call(calls, line, window=40):
    """Accessor of the closest Prisma call starting at most `window` lines above `line`."""
    before = [(ln, acc) for ln, acc in calls if line - window <= ln <= line]
    return before[-1][1] if before else None


def _classify_js(repo, path, line, text, lines, t, touches_target, touches_homonym, nearest):
    if gitutil.is_comment_line(text):
        return Hit(repo, path, line, REFERENCE, "commentaire", "text")
    if gitutil.is_test(path):
        return Hit(repo, path, line, TESTS, "test", "text")
    if touches_target and touches_homonym and nearest == t.accessor:
        return Hit(repo, path, line, MODIFY, f"dans une requête Prisma sur {t.name}", "prisma-client")
    if touches_homonym and nearest in t.homonym_accessors:
        return Hit(repo, path, line, HOMONYM, f"dans une requête Prisma sur {nearest}", "prisma-client")
    if touches_target and not touches_homonym:
        return Hit(repo, path, line, MODIFY, f"fichier qui requête {t.name}", "prisma-client")
    if touches_target and touches_homonym:
        return Hit(repo, path, line, CHECK, f"fichier qui requête {t.name} et {', '.join(t.homonyms)}", "prisma-client")
    if touches_homonym:
        return Hit(repo, path, line, HOMONYM, f"fichier qui ne requête que {', '.join(t.homonyms)}", "prisma-client")
    owner = None
    if DECL_RE.match(text):
        owner = _owner_hint(lines, line - 1)
    else:
        m = re.search(r"(\w+)\??\.\s*" + re.escape(t.prop) + r"\b", text)
        owner = m.group(1) if m else None
    low = (owner or "").lower()
    hom = [h for h in t.homonyms if h.lower() in low]
    if hom and t.name.lower() not in low.replace(hom[0].lower(), ""):
        return Hit(repo, path, line, HOMONYM, f"porté par {owner}", "text")
    if owner and t.name.lower() in low:
        return Hit(repo, path, line, CHECK, f"type {owner} qui porte le champ", "text")
    return Hit(repo, path, line, CHECK, "même nom, propriétaire inconnu" + (f" ({owner})" if owner else ""), "text")


def _propagation(ws, files, t, result):
    """Files that query the target model and import a module whose types carry the field."""
    if not t.accessor:
        return
    carriers = {(h.repo, h.path) for h in result.hits
                if h.source == "text" and h.reason.startswith("type ") and h.group == CHECK}
    if not carriers:
        return
    already = {(h.repo, h.path) for h in result.hits if h.group in (MODIFY, CHECK, TESTS)}
    for repo in ws.repos:
        graph = deps.js_graph(repo, files[repo.name], ws.cache_dir, files.key(repo.name))
        root = pathlib.Path(repo.path)
        reached = {}
        for repo_name, carrier in carriers:
            if repo_name != repo.name:
                continue
            for src in deps.dependents(graph, carrier, max_depth=2):
                reached.setdefault(src, carrier)
        for src, carrier in sorted(reached.items()):
            if (repo.name, src) in already or gitutil.is_test(src):
                continue
            via = [carrier]
            content = (root / src).read_text(errors="replace")
            m = re.search(r"\.\s*" + re.escape(t.accessor) + r"\s*\.\s*(?:" + PRISMA_OPS + r")\s*\(", content)
            if m:
                line = content.count("\n", 0, m.start()) + 1
                result.add(Hit(repo.name, src, line, CHECK,
                               f"passe des {t.name} à un type qui porte le champ ({via[0]})", "deps"))
