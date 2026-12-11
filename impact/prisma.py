"""Minimal Prisma schema reader: models, their table, scalar and relation fields."""
import re
from dataclasses import dataclass, field

MODEL_RE = re.compile(r"^\s*model\s+(\w+)\s*\{")
FIELD_RE = re.compile(r"^\s*(\w+)\s+(\w+)(\[\])?(\?)?(.*)$")
MAP_RE = re.compile(r'@map\(\s*"([^"]+)"\s*\)')
TABLE_MAP_RE = re.compile(r'@@map\(\s*"([^"]+)"\s*\)')
SCALARS = {"String", "Int", "BigInt", "Float", "Decimal", "Boolean", "DateTime", "Json", "Bytes",
           "Unsupported"}


@dataclass
class Field:
    name: str
    column: str
    type: str
    line: int
    is_relation: bool
    is_list: bool = False
    optional: bool = False
    attrs: str = ""  # the raw attribute text after the type (@id, @unique, @relation(...))

    @property
    def relation_fields(self):
        """Local foreign-key fields of an owning relation side: `@relation(fields: [a, b], ...)`."""
        return self._list("fields")

    @property
    def relation_references(self):
        """Referenced fields of the other model, aligned with relation_fields."""
        return self._list("references")

    def _list(self, key):
        m = re.search(key + r":\s*\[([^\]]*)\]", self.attrs)
        return [f.strip() for f in m.group(1).split(",")] if m else []


@dataclass
class Model:
    name: str
    table: str
    file: str   # repo-relative
    repo: str
    line: int
    fields: dict = field(default_factory=dict)

    @property
    def accessor(self):
        """Name on the Prisma client: `prisma.<accessor>.findMany`."""
        return self.name[0].lower() + self.name[1:]


def parse(text, file, repo):
    models, cur, enums = {}, None, set()
    lines = text.splitlines()
    for i, raw in enumerate(lines, 1):
        e = re.match(r"^\s*enum\s+(\w+)", raw)
        if e:
            enums.add(e.group(1))
    for i, raw in enumerate(lines, 1):
        line = raw.split("//", 1)[0]
        m = MODEL_RE.match(line)
        if m:
            cur = Model(m.group(1), m.group(1), file, repo, i)
            models[cur.name] = cur
            continue
        if cur is None:
            continue
        if line.strip() == "}":
            cur = None
            continue
        tm = TABLE_MAP_RE.search(line)
        if tm:
            cur.table = tm.group(1)
            continue
        f = FIELD_RE.match(line)
        if not f or f.group(1).startswith("@@"):
            continue
        name, ftype, rest = f.group(1), f.group(2), f.group(5)
        mm = MAP_RE.search(rest)
        is_rel = ftype not in SCALARS and ftype not in enums
        cur.fields[name] = Field(name, mm.group(1) if mm else name, ftype, i, is_rel,
                                 is_list=bool(f.group(3)), optional=bool(f.group(4)), attrs=rest)
    return models


def load(workspace, files_by_repo):
    """All models of every *.prisma file in the workspace, keyed by model name."""
    import pathlib
    models = {}
    for repo in workspace.repos:
        for path in files_by_repo[repo.name]:
            if path.endswith(".prisma"):
                text = (pathlib.Path(repo.path) / path).read_text(errors="replace")
                models.update(parse(text, path, repo.name))
    return models


def resolve(models, owner):
    """Model by model name or by table name (case-sensitive first, then not)."""
    for m in models.values():
        if owner in (m.name, m.table):
            return m
    low = owner.lower()
    for m in models.values():
        if low in (m.name.lower(), m.table.lower()):
            return m
    return None
