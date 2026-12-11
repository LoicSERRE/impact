"""Cross-repository HTTP links from Code System Graph.

`csgraph scan` runs only when a repository's state key changed. The graph is
then read straight from its SQLite store (read-only), which gives file and
line evidence that the `impact` CLI command does not print. The store layout
is internal to csgraph, so it is pinned to the version setup.sh installs and
checked before use.
"""
import json
import pathlib
import sqlite3
import subprocess

VENDOR = pathlib.Path(__file__).resolve().parent.parent / "vendor"
CSGRAPH = VENDOR / "csgraph"
PINNED = "1.2.1"
REQUIRED_TABLES = {"nodes", "edges", "edge_evidence", "evidence", "repositories"}


class CsgError(RuntimeError):
    pass


def _manifest(ws):
    lines = ["version: 1", f'name: "impact-{ws.id}"', "allowedRoots:"]
    lines += [f"  - {json.dumps(r.path)}" for r in ws.repos]
    lines.append("repos:")
    for r in ws.repos:
        lines += [f"  {json.dumps(r.name)}:", f"    path: {json.dumps(r.path)}", "    useGitignore: true"]
    return "\n".join(lines) + "\n"


def ensure_scanned(ws, state_keys):
    if not CSGRAPH.exists():
        raise CsgError(f"csgraph missing: run setup.sh ({CSGRAPH})")
    ver = subprocess.run([str(CSGRAPH), "--version"], capture_output=True, text=True).stdout.split()[-1:]
    if ver != [PINNED]:
        raise CsgError(f"csgraph {ver} found, {PINNED} expected (store layout is version-specific)")
    d = ws.cache_dir / "csg"
    d.mkdir(exist_ok=True)
    manifest = d / "code-system-graph.yaml"
    manifest.write_text(_manifest(ws))
    stamp = d / "stamp.json"
    want = json.dumps(state_keys, sort_keys=True)
    db = d / "graph.db"
    if db.exists() and stamp.exists() and stamp.read_text() == want:
        return db
    res = subprocess.run([str(CSGRAPH), "scan", "--quiet", "--config", str(manifest), "--database", str(db)],
                         capture_output=True, text=True)
    if res.returncode != 0:
        raise CsgError(f"csgraph scan failed: {(res.stderr or res.stdout).strip()[-600:]}")
    stamp.write_text(want)
    return db


def _connect(db):
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    tables = {r[0] for r in con.execute("select name from sqlite_master where type='table'")}
    if not REQUIRED_TABLES <= tables:
        con.close()
        raise CsgError(f"unexpected csgraph store layout, missing {REQUIRED_TABLES - tables}")
    return con


def _repos(con):
    return {rid: path.removesuffix("/.git") for rid, path in
            con.execute("select id, git_common_path_display from repositories")}


def http_links(db):
    """[(role, method, path, repo_path, file, line, symbol)] for every HTTP operation with evidence.

    role is 'handler' (implemented_by) or 'caller' (consumes).
    """
    con = _connect(db)
    try:
        repos = _repos(con)
        rows = con.execute(
            """
            select e.kind, s.label, t.label, ev.repo_id, ev.file_path, ev.start_line
            from edges e
            join nodes s on s.id = e.source_node_id
            join nodes t on t.id = e.target_node_id
            join edge_evidence ee on ee.edge_id = e.id
            join evidence ev on ev.id = ee.evidence_id
            where e.kind in ('"consumes"', '"implemented_by"')
              and (s.kind = '"http_operation"' or t.kind = '"http_operation"')
            """).fetchall()
    finally:
        con.close()
    out = []
    for kind, src, dst, repo_id, file, line in rows:
        op, symbol = (dst, src) if kind == '"consumes"' else (src, dst)
        method, _, path = op.partition(" ")
        role = "caller" if kind == '"consumes"' else "handler"
        out.append((role, method, path, repos.get(repo_id, ""), file, line, symbol))
    return out


def route_links(db, route):
    """[(role, method, repo_path, file, line, symbol)] for one URL path, all methods."""
    return [(role, method, repo, file, line, symbol)
            for role, method, path, repo, file, line, symbol in http_links(db)
            if path.rstrip("/") == route.rstrip("/")]


def deployments(db):
    """(names of deployed units, [(source, target)] remote calls between them) from compose files and code."""
    con = _connect(db)
    try:
        names = sorted({r[0] for r in con.execute("select label from nodes where kind = '\"deployment\"'")})
        calls = sorted(set(con.execute(
            """
            select s.label, t.label from edges e
            join nodes s on s.id = e.source_node_id
            join nodes t on t.id = e.target_node_id
            where e.kind = '"calls_remote"' and s.kind in ('"deployment"', '"service"') and t.kind = '"deployment"'
            """).fetchall()))
    finally:
        con.close()
    return names, [c for c in calls if c[0] != c[1]]
