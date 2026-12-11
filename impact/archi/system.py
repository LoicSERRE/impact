"""Applications page: deployed services, the HTTP calls between them, and every route with its callers.

Files are placed in a service by their top-level folder when it carries a
deployment's name (`sync/main.py` -> `sync`); other files of a repository go
to its main service (the deployment folder with the most files). Without any
deployment (no compose file), each top-level folder stands for a component.
"""
import collections

from .. import archify, csg, gitutil
from ..tools import ToolError
from . import cell, md_table, mermaid_id, mermaid_label

TOOLS = ("csgraph", "archify")
TITLE = "system_title"
DB_HINTS = ("db", "postgres", "mysql", "mariadb", "redis", "mongo", "sqlite")


def build(ctx):
    if "csgraph" in ctx.skip:
        return ctx.t("skipped", tools="csgraph") + "\n"
    db = csg.ensure_scanned(ctx.ws, ctx.files.keys_by_repo())
    names, calls = csg.deployments(db)
    links = csg.http_links(db)
    place = placer(ctx, names)
    edges = collections.Counter()
    for sides in _by_route(links).values():
        for crepo, cfile, *_ in sides["caller"]:
            for hrepo, hfile, *_ in sides["handler"]:
                a, b = place(crepo, cfile), place(hrepo, hfile)
                if a != b:
                    edges[(a, b)] += 1
    nodes = sorted(set(names) | {n for e in edges for n in e})
    ctx.used["csgraph"] = ctx.t("used_csgraph", services=len(names), routes=len({(r[1], r[2]) for r in links}),
                                links=sum(1 for r in links if r[0] == "caller"))
    parts = [ctx.t("system_intro") + "\n"]
    if not nodes:
        parts.append(ctx.t("system_none") + "\n")
    elif "archify" not in ctx.skip:
        parts.append(_archify(ctx, nodes, calls, edges))
    if nodes:
        parts.append(f"## {ctx.t('system_mermaid')}\n\n```mermaid\n{_mermaid(nodes, calls, edges)}```\n")
    parts.append(f"## {ctx.t('system_http')}\n\n{ctx.t('system_http_intro')}\n\n" + _routes_table(ctx, links))
    return "\n".join(parts)


def placer(ctx, deployments):
    """(repo_path, file) -> service name."""
    by_path = {r.path: r for r in ctx.ws.repos}
    main = {}
    for r in ctx.ws.repos:
        counts = collections.Counter(f.split("/", 1)[0] for f in ctx.files[r.name] if "/" in f)
        matched = [d for d in deployments if counts.get(d)]
        main[r.path] = max(matched, key=lambda d: counts[d]) if matched else r.name

    def place(repo_path, file):
        top = file.split("/", 1)[0]
        if top in deployments and "/" in file:
            return top
        if not deployments:
            return top if "/" in file else "(root)"
        repo = by_path.get(repo_path)
        return main.get(repo_path, repo.name if repo else repo_path)
    return place


def _by_route(links):
    routes = collections.defaultdict(lambda: {"caller": [], "handler": []})
    for role, method, path, repo, file, line, symbol in links:
        routes[(method, path)][role].append((repo, file, line, symbol))
    return routes


def _kind(name):
    return "database" if any(h in name.lower() for h in DB_HINTS) else "backend"


def _mermaid(nodes, calls, edges):
    lines = ["flowchart LR"]
    for n in nodes:
        shape = f"[({mermaid_label(n)})]" if _kind(n) == "database" else f"[{mermaid_label(n)}]"
        lines.append(f"    {mermaid_id(n)}{shape}")
    for a, b in calls:
        lines.append(f"    {mermaid_id(a)} --> {mermaid_id(b)}")
    for (a, b), n in sorted(edges.items()):
        lines.append(f"    {mermaid_id(a)} -->|{n} HTTP| {mermaid_id(b)}")
    return "\n".join(lines) + "\n"


def architecture_ir(ctx, nodes, calls, edges):
    comps = [{"id": mermaid_id(n), "type": _kind(n), "label": n} for n in nodes]
    conns = [{"id": f"c{i}", "from": mermaid_id(a), "to": mermaid_id(b)} for i, (a, b) in enumerate(calls)]
    conns += [{"id": f"h{i}", "from": mermaid_id(a), "to": mermaid_id(b), "label": f"{n} HTTP", "variant": "emphasis"}
              for i, ((a, b), n) in enumerate(sorted(edges.items()))]
    return {"schema_version": 1, "diagram_type": "architecture",
            "meta": {"title": ctx.t("system_title"), "output": "architecture.html", "locale": "en"},
            "layout": {"mode": "auto"}, "components": comps, "connections": conns}


def _archify(ctx, nodes, calls, edges):
    if not archify.available():
        return f"!!! note \"Archify\"\n    {ctx.t('tool_missing', tool='Archify')}\n"
    try:
        archify.render("architecture", architecture_ir(ctx, nodes, calls, edges), ctx.assets / "architecture.html")
    except ToolError as e:
        return f"!!! warning \"Archify\"\n    {cell(e)}\n"
    ctx.used["archify-architecture"] = ctx.t("used_archify_arch")
    return (f"## {ctx.t('system_archify')}\n\n[{ctx.t('open_full')}](assets/architecture.html){{ target=_blank }}\n\n"
            '<iframe src="../assets/architecture.html" style="width:100%;height:560px;border:0"></iframe>\n')


def _routes_table(ctx, links):
    by_path = {r.path: r.name for r in ctx.ws.repos}
    rows = []
    for (method, path), sides in sorted(_by_route(links).items(), key=lambda kv: (kv[0][1], kv[0][0])):
        handlers = sorted({f"`{ctx.name(by_path.get(h[0], h[0]), h[1])}:{h[2]}`" for h in sides["handler"]})
        callers = sorted({f"`{ctx.name(by_path.get(c[0], c[0]), c[1])}:{c[2]}`" for c in sides["caller"]
                          if not gitutil.is_test(c[1])})
        rows.append([method, f"`{path}`", "<br>".join(handlers) or "-", "<br>".join(callers[:6]) +
                     (f"<br>+{len(callers) - 6}" if len(callers) > 6 else "") if callers else "-"])
    return md_table(["", ctx.t("col_route"), ctx.t("col_handler"), ctx.t("col_caller_files")], rows) or ctx.t("none") + "\n"
