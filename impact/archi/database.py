"""Database page: entity-relationship diagram (Archify and Mermaid) and the files that use each table."""
import pathlib
import re

from .. import archify, gitutil, prisma, sqlscan
from ..column import PRISMA_OPS
from ..deps import JS_EXT
from ..tools import ToolError
from . import cell, md_table

TOOLS = ("prisma", "archify")
TITLE = "db_title"
CALL_RE = re.compile(r"\.\s*(\w+)\s*\.\s*(" + PRISMA_OPS + r")\s*\(")
WRITE_OPS = re.compile(r"^(create|update|upsert|delete)")
ERD_COLS = 6


def build(ctx):
    models = prisma.load(ctx.ws, ctx.files)
    if not models:
        return ctx.t("db_none") + "\n"
    ctx.used["prisma"] = ctx.t("used_prisma", n=len(models))
    parts = [ctx.t("db_intro", n=len(models)) + "\n"]
    if "archify" not in ctx.skip:
        parts.append(_archify_erd(ctx, models))
    parts.append(f"## {ctx.t('db_mermaid')}\n\n```mermaid\n{mermaid_er(models)}```\n")
    parts.append(f"## {ctx.t('db_usage')}\n\n{ctx.t('db_usage_intro')}\n\n" + _usage_table(ctx, models))
    return "\n".join(parts)


def _archify_erd(ctx, models):
    if not archify.available():
        return f"!!! note \"Archify\"\n    {ctx.t('tool_missing', tool='Archify')}\n"
    try:
        archify.render("erd", erd_ir(models, ctx), ctx.assets / "erd.html")
    except ToolError as e:
        return f"!!! warning \"Archify\"\n    {cell(e)}\n"
    ctx.used["archify-erd"] = ctx.t("used_archify_erd")
    return (f"## {ctx.t('db_archify')}\n\n{ctx.t('db_archify_intro')}\n\n"
            f"[{ctx.t('open_full')}](assets/erd.html){{ target=_blank }}\n\n"
            '<iframe src="../assets/erd.html" style="width:100%;height:720px;border:0"></iframe>\n')


def _foreign_keys(model, models):
    """local field name -> (parent model, parent column) for every owning relation side."""
    out = {}
    for f in model.fields.values():
        parent = models.get(f.type)
        if not (f.is_relation and parent):
            continue
        for local, ref in zip(f.relation_fields, f.relation_references):
            target = parent.fields.get(ref)
            out[local] = (parent, target.column if target else ref)
    return out


def _keys(model, models):
    fks = _foreign_keys(model, models)
    for f in model.fields.values():
        if f.is_relation:
            continue
        key = "pk" if "@id" in f.attrs else "fk" if f.name in fks else "uk" if "@unique" in f.attrs else None
        yield f, key, fks.get(f.name)


def relations(models):
    """(child, parent, fk_fields, optional, one_to_one) for each owning `@relation(fields: [...])` side."""
    for m in models.values():
        for f in m.fields.values():
            if f.is_relation and f.relation_fields and f.type in models:
                one = all("@unique" in m.fields[n].attrs for n in f.relation_fields if n in m.fields)
                yield m, models[f.type], f.relation_fields, f.optional, one


def erd_ir(models, ctx):
    """Archify ERD description written from the schema: one entity per model, one link per foreign key."""
    names = sorted(models)
    entities = []
    for i, name in enumerate(names):
        m = models[name]
        attrs = []
        for f, key, ref in _keys(m, models):
            a = {"name": f.column, "type": f.type + ("?" if f.optional else "")}
            if key:
                a["key"] = key
            if ref:
                a["references"] = f"{_eid(ref[0].name)}.{ref[1]}"
            attrs.append(a)
        entities.append({"id": _eid(name), "label": m.table, "row": i // ERD_COLS, "col": i % ERD_COLS,
                         "attributes": attrs[:14] + ([{"name": f"+{len(attrs) - 14}", "type": ""}] if len(attrs) > 14 else [])})
    rels = []
    for child, parent, fields, optional, one in relations(models):
        rels.append({"id": f"{_eid(child.name)}__{_eid(parent.name)}__{'_'.join(fields)}", "from": _eid(child.name),
                     "to": _eid(parent.name), "label": ", ".join(fields),
                     "fromCardinality": "one" if one else "many", "toCardinality": "one", "toOptional": optional})
    return {"schema_version": 1, "diagram_type": "erd",
            "meta": {"title": ctx.t("db_erd_title"), "locale": "zh-CN" if ctx.lang == "zh" else "en"},
            "layout": {"mode": "grid", "gapX": 56, "gapY": 40}, "entities": entities, "relationships": rels}


def _eid(name):
    return re.sub(r"\W", "_", name).lower()


def mermaid_er(models):
    lines = ["erDiagram"]
    for name in sorted(models):
        m = models[name]
        lines.append(f"    {_eid(name)}[\"{m.table}\"] {{")
        for f, key, _ref in _keys(m, models):
            ftype = re.sub(r"\W", "", f.type) or "value"
            lines.append(f"        {ftype} {re.sub(r'[^A-Za-z0-9_]', '_', f.column)}" + (f" {key.upper()}" if key else ""))
        lines.append("    }")
    for child, parent, fields, optional, one in relations(models):
        left = "|o" if optional else "||"
        right = "|o" if one else "o{"
        lines.append(f"    {_eid(parent.name)} {left}--{right} {_eid(child.name)} : \"{', '.join(fields)}\"")
    return "\n".join(lines) + "\n"


def usage(ctx, models):
    """model name -> {"read": set, "write": set, "sql": set, "migrations": set} of (repo, path)."""
    by_accessor = {m.accessor: m.name for m in models.values()}
    by_table = {m.table: m.name for m in models.values()}
    by_table.update({m.table.lower(): m.name for m in models.values()})
    columns_by_table = {m.table: {f.column for f in m.fields.values() if not f.is_relation} for m in models.values()}
    out = {name: {"read": set(), "write": set(), "sql": set(), "migrations": set()} for name in models}
    for repo in ctx.ws.repos:
        root = pathlib.Path(repo.path)
        for path in ctx.files[repo.name]:
            if gitutil.is_test(path) or "/generated/" in path:
                continue
            if path.endswith(JS_EXT):
                text = (root / path).read_text(errors="replace")
                for acc, op in CALL_RE.findall(text):
                    if acc in by_accessor:
                        out[by_accessor[acc]]["write" if WRITE_OPS.match(op) else "read"].add((repo.name, path))
            elif path.endswith((".py", ".sql", ".sh")):
                text = (root / path).read_text(errors="replace")
                kind = "migrations" if "/migrations/" in path else "sql"
                for _line, table, _col, how in sqlscan.scan(path, text, columns_by_table):
                    if how == "unparsed" or not table:
                        continue
                    for t in table.split("|"):
                        name = by_table.get(t) or by_table.get(t.lower())
                        if name:
                            out[name][kind].add((repo.name, path))
    return out


def _usage_table(ctx, models):
    data = usage(ctx, models)
    rows = []
    for name in sorted(models):
        u = data[name]
        rows.append([f"`{models[name].table}`", _files(ctx, u["write"]), _files(ctx, u["read"] - u["write"]),
                     _files(ctx, u["sql"]), len(u["migrations"])])
    return md_table([ctx.t("col_table"), ctx.t("col_writes"), ctx.t("col_reads"), ctx.t("col_sql"),
                     ctx.t("col_migrations")], rows)


def _files(ctx, items, limit=6):
    names = sorted(ctx.name(r, p) for r, p in items)
    shown = "<br>".join(f"`{n}`" for n in names[:limit])
    return shown + (f"<br>+{len(names) - limit}" if len(names) > limit else "") if names else "-"
