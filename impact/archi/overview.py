"""Overview page: repositories, what each tool contributed, codebase-memory-mcp graph summary and hotspots."""
import collections
import re

from .. import cbm
from ..tools import ToolError
from . import cell, generated_line, md_table

TOOLS = ()  # never skipped as a whole; `--skip cbm` only drops the graph summary
TITLE = "overview_title"
LANG_EXT = {".ts": "TypeScript", ".tsx": "TypeScript", ".js": "JavaScript", ".jsx": "JavaScript", ".mjs": "JavaScript",
            ".py": "Python", ".sql": "SQL", ".sh": "Shell", ".prisma": "Prisma", ".go": "Go", ".rs": "Rust",
            ".java": "Java", ".kt": "Kotlin", ".rb": "Ruby", ".php": "PHP", ".cs": "C#"}
PAGES = (("system", "system_title"), ("files", "files_title"), ("database", "db_title"),
         ("libraries", "libs_title"), ("code-analysis", "ca_title"), ("call-graph", "cg_title"))
TOOL_NAMES = (("csgraph", "Code System Graph"), ("depcruise", "dependency-cruiser"), ("ast", "Python ast"),
              ("prisma", "Prisma schema"), ("archify-erd", "Archify (ERD)"),
              ("archify-architecture", "Archify (architecture)"), ("archify-analysis", "Archify (code analysis)"),
              ("gitnexus", "GitNexus"), ("cbm", "codebase-memory-mcp"))


def build(ctx):
    parts = [generated_line(ctx) + "\n", f"## {ctx.t('overview_repos')}\n\n" + _repos(ctx)]
    graph = "" if "cbm" in ctx.skip else _cbm(ctx)
    parts.append(f"## {ctx.t('overview_tools')}\n\n" + md_table(
        [ctx.t("col_tool"), ctx.t("col_result")],
        [[name, ctx.used.get(key, ctx.t("tool_not_used"))] for key, name in TOOL_NAMES]))
    parts.append(graph)
    parts.append(f"## {ctx.t('overview_pages')}\n\n" + "\n".join(f"- [{ctx.t(t)}]({slug}.md)" for slug, t in PAGES) + "\n")
    return "\n".join(p for p in parts if p)


def _repos(ctx):
    rows = []
    for r in ctx.ws.repos:
        langs = collections.Counter(LANG_EXT[e] for f in ctx.files[r.name]
                                    for e in [("." + f.rsplit(".", 1)[-1]) if "." in f else ""] if e in LANG_EXT)
        rows.append([r.name, len(ctx.files[r.name]), ", ".join(f"{n} ({c})" for n, c in langs.most_common(5))])
    return md_table([ctx.t("col_repo"), ctx.t("col_files"), ctx.t("col_languages")], rows)


def _cbm(ctx):
    if not cbm.available():
        return f"!!! note \"codebase-memory-mcp\"\n    {ctx.t('tool_missing', tool='codebase-memory-mcp')}\n"
    rows, hot = [], []
    nodes = edges = 0
    try:
        for repo in ctx.ws.repos:
            project = cbm.ensure_indexed(ctx.ws, repo, ctx.files.key(repo.name))
            data = cbm.architecture(project, ["routes", "hotspots"])
            nodes += int(data.get("total_nodes") or 0)
            edges += int(data.get("total_edges") or 0)
            routes = len((data.get("routes") or {}).get("rows") or [])
            rows.append([repo.name, data.get("total_nodes", "?"), data.get("total_edges", "?"), routes])
            prefix = project + "."
            for qn, fan_in in (data.get("hotspots") or {}).get("rows") or []:
                if qn.startswith(prefix):  # skip builtins and third-party symbols
                    hot.append((int(fan_in), _short(qn[len(prefix):]), repo.name))
    except ToolError as e:
        return f"!!! warning \"codebase-memory-mcp\"\n    {cell(e)}\n"
    ctx.used["cbm"] = ctx.t("used_cbm", nodes=nodes, edges=edges)
    hot.sort(key=lambda h: (-h[0], h[1]))
    head = [ctx.t("col_symbol"), ctx.t("col_callers")] + ([ctx.t("col_repo")] if ctx.multi() else [])
    return (f"## {ctx.t('overview_graph')}\n\n" + md_table(
        [ctx.t("col_repo"), ctx.t("col_nodes"), ctx.t("col_edges"), ctx.t("col_routes")], rows)
        + f"\n### {ctx.t('overview_hotspots')}\n\n"
        + md_table(head, [[f"`{name}`", n] + ([repo] if ctx.multi() else []) for n, name, repo in hot[:15]]))


def _short(qn):
    """`lib.auth-context.getViewer` -> `lib/auth-context.getViewer` (module path, then symbol)."""
    module, _, symbol = qn.rpartition(".")
    return re.sub(r"\.", "/", module) + "." + symbol if module else symbol
