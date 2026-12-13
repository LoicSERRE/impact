"""Self-contained checks on a tiny generated repository (no external fixture needed)."""
import re
import subprocess
import textwrap

import pytest

from impact import archify, cbm, gitnexus, prisma, sqlscan
from impact.cli import run
from impact.archi import build_site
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
    "package.json": '{"dependencies": {"left-pad": "1.3.0", "unused-lib": "1.0.0"}}\n',
    "requirements.txt": "fastapi>=0.100\nrequests==2.32.0\n",
    "lib/pad.ts": 'import leftPad from "left-pad";\nexport const pad = (s: string) => leftPad(s, 4);\n',
    "lib/report.ts": textwrap.dedent('''
        import { formatTotal } from "./format";
        export function report(n: number) {
          return formatTotal(n);
        }
    '''),
    "lib/summary.ts": textwrap.dedent('''
        import { formatTotal } from "./format";
        export function summary(n: number) {
          return "total " + formatTotal(n);
        }
    '''),
    "lib/format.ts": "export function formatTotal(n: number) {\n  return n.toFixed(2);\n}\n",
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
    yield root
    ws = Workspace.load(root)
    for r in ws.repos:
        cbm.forget(ws, r)
        gitnexus.forget(ws, r)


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


@pytest.mark.skipif(not (cbm.available() or gitnexus.available()), reason="no call-graph tool installed")
def test_symbol_lists_direct_callers(repo):
    r = run("formatTotal", Workspace.load(repo), str(repo))
    assert r.kind == "symbol"
    hits = {h.path: h for h in r.merged()}
    assert hits["lib/report.ts"].group == MODIFY
    assert hits["lib/summary.ts"].group == MODIFY
    assert hits["lib/report.ts"].line == 4  # the call, not the import


def test_dotted_name_without_model_is_a_symbol(repo):
    from impact.cli import kind_of
    models = prisma.parse(SCHEMA, "schema.prisma", "r")
    assert kind_of("Account.syncId", str(repo), models) == "column"
    assert kind_of("Reporter.render", str(repo), models) == "symbol"


@pytest.fixture(scope="module")
def site(repo, tmp_path_factory):
    out = tmp_path_factory.mktemp("site")
    notices = build_site(Workspace.load(repo), out, "en")
    return out, notices


def page(site, slug):
    return (site[0] / "docs" / f"{slug}.md").read_text()


def test_site_has_every_page_and_a_navigation(site):
    out, _ = site
    nav = (out / "mkdocs.yml").read_text()
    for slug in ("index", "assess", "system", "files", "database", "libraries", "code-analysis", "call-graph"):
        assert (out / "docs" / f"{slug}.md").is_file()
        assert f"{slug}.md" in nav


def test_site_database_page_matches_the_schema(site):
    text = page(site, "database")
    assert "erDiagram" in text
    assert "account ||--o{ transaction" in text  # one Account, many Transaction rows
    row = next(line for line in text.splitlines() if line.startswith("| `Account`"))
    assert "`worker/db.py`" in row and "`lib/accounts.ts`" in row
    tx = next(line for line in text.splitlines() if line.startswith("| `transactions`"))
    assert "`lib/accounts.ts`" not in tx


def test_site_system_page_links_caller_and_handler(site):
    row = next(line for line in page(site, "system").splitlines() if "`/api/hooks/ping`" in line)
    assert "`app/api/hooks/ping/route.ts" in row and "`worker/notify.py" in row


def test_site_libraries_page_counts_importers(site):
    text = page(site, "libraries")
    left = next(line for line in text.splitlines() if line.startswith("| `left-pad`"))
    unused = next(line for line in text.splitlines() if line.startswith("| `unused-lib`"))
    assert left.rstrip(" |").endswith("1") and unused.rstrip(" |").endswith("0")
    assert "| `requests` | python |" in text


@pytest.mark.skipif(not archify.available(), reason="Archify not installed")
def test_site_renders_archify_diagrams(site):
    out, notices = site
    assert notices == []
    assert (out / "docs" / "assets" / "erd.html").is_file()
    assert (out / "docs" / "assets" / "architecture.html").is_file()


def test_missing_tool_gives_a_notice_not_a_crash(repo, tmp_path, monkeypatch):
    monkeypatch.setattr(archify, "available", lambda: False)
    build_site(Workspace.load(repo), tmp_path, "en", skip={"gitnexus", "cbm"})
    assert "Archify is not installed" in (tmp_path / "docs" / "code-analysis.md").read_text()
    assert "Not generated" in (tmp_path / "docs" / "call-graph.md").read_text()


def test_site_leaves_the_repository_clean(site, repo):
    assert site
    status = subprocess.run(["git", "status", "--porcelain"], cwd=repo, capture_output=True, text=True).stdout
    assert status == ""


def test_cycles_are_found_and_acyclic_parts_ignored():
    from impact.archi.files import cycles_of, folder_edges
    graph = {"a.ts": ["b.ts"], "b.ts": ["c.ts"], "c.ts": ["a.ts"], "d.ts": ["a.ts"], "x/e.ts": ["x/f.ts"], "x/f.ts": []}
    assert cycles_of(graph) == [["a.ts", "b.ts", "c.ts"]]
    assert folder_edges({"app/x.ts": ["lib/y.ts", "lib/z.ts"], "lib/y.ts": ["lib/z.ts"]}, 1) == {("app", "lib"): 2}


def test_tool_output_past_the_pipe_buffer_is_kept():
    from impact.tools import run
    script = "process.stdout.write('x'.repeat(300000)); process.exit(0)"
    assert len(run(["node", "-e", script])) == 300000


def test_site_assess_page_runs_one_example_per_kind(site):
    text = page(site, "assess")
    assert re.search(r"```bash\nimpact (Account|Transaction)\.(syncId|label) --brief", text)  # a plain column
    assert "```bash\nimpact /api/hooks/ping --brief" in text  # the only called route
    route_part = text.split("impact /api/hooks/ping", 1)[1].split("### ", 1)[0]
    assert "`worker/notify.py:" in route_part and "To modify" in route_part
    assert "```bash\nimpact lib/" in text                # the most imported file, shown as a path
    assert "('" not in text


@pytest.mark.skipif(not cbm.available(), reason="codebase-memory-mcp not installed")
def test_site_assess_symbol_example_lists_callers(site):
    part = page(site, "assess").rsplit("### ", 1)[1]
    assert "```bash\nimpact formatTotal --brief" in part
    assert "`lib/report.ts:4`" in part and "`lib/summary.ts:4`" in part
