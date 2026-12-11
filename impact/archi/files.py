"""Files page: each repository's import graph folded into folders, the most imported files, import cycles."""
import collections

from .. import deps, gitutil
from . import md_table, mermaid_id, mermaid_label

TOOLS = ("depcruise",)
TITLE = "files_title"
TOP_EDGES = 20


def folder(path, depth=2):
    parts = path.split("/")[:-1]
    return "/".join(parts[:depth]) or "(root)"


def build(ctx):
    parts = [ctx.t("files_intro") + "\n"]
    js_files = py_files = edges_total = 0
    for repo in ctx.ws.repos:
        graph = deps.repo_graph(repo, ctx.files[repo.name], ctx.ws.cache_dir, ctx.files.key(repo.name))
        graph = {src: [d for d in dsts if _kept(d)] for src, dsts in graph.items() if _kept(src)}
        js_files += sum(1 for f in graph if f.endswith(deps.JS_EXT))
        py_files += sum(1 for f in graph if f.endswith(".py"))
        edges_total += sum(len(d) for d in graph.values())
        if ctx.multi():
            parts.append(f"## {repo.name}\n")
        level = "###" if ctx.multi() else "##"
        parts.append(f"{level} {ctx.t('files_top')}\n\n```mermaid\n{folder_mermaid(graph, depth=1)}```\n")
        parts.append(f"{level} {ctx.t('files_sub', n=TOP_EDGES)}\n\n```mermaid\n"
                     f"{folder_mermaid(graph, depth=2, top=TOP_EDGES)}```\n")
        parts.append(f"{level} {ctx.t('files_hubs')}\n\n" + _hubs(ctx, graph))
        cycles = cycles_of(graph)
        parts.append(f"{level} {ctx.t('files_cycles')}\n\n" + (
            md_table([ctx.t("col_files"), ctx.t("col_cycle")],
                     [[len(c), ", ".join(f"`{f}`" for f in c)] for c in cycles[:20]])
            if cycles else ctx.t("files_no_cycle") + "\n"))
    ctx.used["depcruise"] = ctx.t("used_depcruise", files=js_files, edges=edges_total)
    ctx.used["ast"] = ctx.t("used_ast", files=py_files)
    return "\n".join(parts)


def _kept(path):
    return not gitutil.is_test(path) and "/generated/" not in path


def folder_edges(graph, depth):
    edges = collections.Counter()
    for src, dsts in graph.items():
        for d in dsts:
            a, b = folder(src, depth), folder(d, depth)
            if a != b:
                edges[(a, b)] += 1
    return edges


def folder_mermaid(graph, depth, top=None):
    """Folder-level import graph; with `top`, only the heaviest edges (and the folders they join)."""
    edges = folder_edges(graph, depth)
    chosen = sorted(edges.items(), key=lambda kv: (-kv[1], kv[0]))[:top] if top else sorted(edges.items())
    nodes = {n for (a, b), _ in chosen for n in (a, b)}
    if not top:  # every folder, even one without cross-folder imports
        nodes |= {folder(f, depth) for f in graph}
    nodes = sorted(nodes)
    lines = ["flowchart LR"]
    lines += [f"    {mermaid_id(f)}[{mermaid_label(f)}]" for f in nodes]
    lines += [f"    {mermaid_id(a)} -->|{n}| {mermaid_id(b)}" for (a, b), n in chosen]
    return "\n".join(lines) + "\n"


def _hubs(ctx, graph, limit=15):
    rev = deps.reverse(graph)
    top = sorted(rev.items(), key=lambda kv: (-len(kv[1]), kv[0]))[:limit]
    return md_table([ctx.t("col_files"), ctx.t("col_imported_by")], [[f"`{f}`", len(s)] for f, s in top if s]) \
        or ctx.t("none") + "\n"


def cycles_of(graph):
    """Strongly connected components of more than one file (Tarjan, iterative): files that import each other."""
    index, low, on, stack, out, counter = {}, {}, set(), [], [], [0]
    nodes = sorted(set(graph) | {d for ds in graph.values() for d in ds})
    for root in nodes:
        if root in index:
            continue
        work = [(root, iter(sorted(graph.get(root, []))))]
        index[root] = low[root] = counter[0]
        counter[0] += 1
        stack.append(root)
        on.add(root)
        while work:
            node, it = work[-1]
            nxt = next(it, None)
            if nxt is not None:
                if nxt not in index:
                    index[nxt] = low[nxt] = counter[0]
                    counter[0] += 1
                    stack.append(nxt)
                    on.add(nxt)
                    work.append((nxt, iter(sorted(graph.get(nxt, [])))))
                elif nxt in on:
                    low[node] = min(low[node], index[nxt])
                continue
            work.pop()
            if work:
                low[work[-1][0]] = min(low[work[-1][0]], low[node])
            if low[node] == index[node]:
                comp = []
                while True:
                    w = stack.pop()
                    on.discard(w)
                    comp.append(w)
                    if w == node:
                        break
                if len(comp) > 1:
                    out.append(sorted(comp))
    return sorted(out, key=lambda c: (-len(c), c))
