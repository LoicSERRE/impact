"""Self-contained checks on a tiny generated repository (no external fixture needed)."""
import subprocess
import textwrap

import pytest

from impact import sqlscan, prisma
from impact.cli import run
from impact.model import CHECK, HOMONYM, MODIFY, TESTS
from impact.workspace import Workspace

SCHEMA = """
model Account {
  id      String  @id
  syncId  String? @unique
  label   String  @map("display_label")
  txs     Transaction[]
}

model Transaction {
  id        String  @id
  syncId    String  @unique
  accountId String
  account   Account @relation(fields: [accountId], references: [id])
  @@map("transactions")
}
"""

FILES = {
    "prisma/schema.prisma": SCHEMA,
    "worker/db.py": textwrap.dedent('''
        def find(cur, sid):
            cur.execute('SELECT id FROM "Account" WHERE "syncId" = %s', (sid,))

        def find_tx(cur, sid):
            cur.execute('SELECT id FROM "transactions" WHERE "syncId" = %s', (sid,))

        def both(cur):
            cur.execute("""
                SELECT a.id FROM "Account" a JOIN "transactions" t ON t."accountId" = a.id
                WHERE a."syncId" LIKE 'x%%'
            """)
    '''),
    "worker/notify.py": textwrap.dedent('''
        import os
        import requests

        def ping():
            url = os.environ.get("APP_URL")
            requests.post(f"{url}/api/hooks/ping", timeout=5)
    '''),
    "lib/accounts.ts": textwrap.dedent('''
        import { prisma } from "./db";
        export async function synced() {
          return prisma.account.findMany({ where: { syncId: { not: null } } });
        }
    '''),
    "lib/transactions.ts": textwrap.dedent('''
        import { prisma } from "./db";
        export async function byKey(k: string) {
          return prisma.transaction.findUnique({ where: { syncId: k } });
        }
    '''),
    "lib/db.ts": "export const prisma: any = {};\n",
    "app/api/hooks/ping/route.ts": "export async function POST() { return new Response(null); }\n",
    "proxy.ts": "const PUBLIC = [/^\\/api\\/hooks(?:\\/.*)?$/];\nexport default PUBLIC;\n",
    "docs/notes.md": "The `syncId` of an Account.\n",
    # The full path "/hooks/pong" appears nowhere: only Code System Graph can join prefix and route.
    "svc/api.py": textwrap.dedent('''
        from fastapi import APIRouter, FastAPI

        router = APIRouter(prefix="/hooks")


        @router.post("/pong")
        def pong():
            return {"ok": True}


        app = FastAPI()
        app.include_router(router)
    '''),
}


@pytest.fixture(scope="module")
def repo(tmp_path_factory):
    root = tmp_path_factory.mktemp("synthetic")
    for rel, text in FILES.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@localhost", "commit", "-qm", "init"],
                   cwd=root, check=True)
    return root


def groups(result):
    out = {}
    for h in result.merged():
        out.setdefault(h.path, set()).add(h.group)
    return out


def test_prisma_maps_table_and_column():
    models = prisma.parse(SCHEMA, "schema.prisma", "r")
    assert models["Transaction"].table == "transactions"
    assert models["Account"].fields["label"].column == "display_label"
    assert models["Account"].fields["txs"].is_relation
    assert not models["Account"].fields["syncId"].is_relation


@pytest.mark.parametrize("sql, expected", [
    ('SELECT id FROM "Account" WHERE "syncId" = %s', ("Account", "syncId", "single-table")),
    ('SELECT a.id FROM "Account" a JOIN "T" t ON t.x = a.id WHERE a."syncId" = 1', ("Account", "syncId", "qualified")),
    ('INSERT INTO "Account" (id, "syncId") VALUES (%s, %s)', ("Account", "syncId", "insert-list")),
    ('SELECT "syncId" FROM "Account", "T"', ("Account|T", "syncId", "ambiguous")),
])
def test_sql_attribution(sql, expected):
    assert expected in sqlscan.statement_usages(sql, {})


def test_sql_schema_resolves_unqualified_column():
    usages = sqlscan.statement_usages('SELECT "syncId" FROM "Account", "T"', {"Account": {"syncId"}, "T": {"x"}})
    assert ("Account", "syncId", "schema-resolved") in usages


def test_column_separates_homonyms(repo):
    r = run("Account.syncId", Workspace.load(repo), str(repo))
    g = groups(r)
    assert MODIFY in g["prisma/schema.prisma"]
    assert MODIFY in g["worker/db.py"]
    assert MODIFY in g["lib/accounts.ts"]
    assert g["lib/transactions.ts"] == {HOMONYM}
    lines = {h.line: h.group for h in r.merged() if h.path == "worker/db.py"}
    assert lines[6] == HOMONYM  # the "transactions" table query
    assert lines[3] == MODIFY
    assert MODIFY not in g.get("docs/notes.md", set())


def test_route_finds_handler_caller_and_prefix_rule(repo):
    r = run("/api/hooks/ping", Workspace.load(repo), str(repo))
    g = groups(r)
    assert MODIFY in g["app/api/hooks/ping/route.ts"]
    assert MODIFY in g["worker/notify.py"]
    assert g["proxy.ts"] == {CHECK}


def test_route_behind_a_router_prefix(repo):
    r = run("/hooks/pong", Workspace.load(repo), str(repo))
    assert MODIFY in groups(r).get("svc/api.py", set())


def test_file_lists_importers(repo):
    r = run("lib/db.ts", Workspace.load(repo), str(repo))
    g = groups(r)
    assert g["lib/accounts.ts"] == {CHECK}
    assert g["lib/transactions.ts"] == {CHECK}
    assert TESTS not in g.get("lib/accounts.ts", set())
