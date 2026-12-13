"""How to use the site and `impact` to assess a change, with one worked example per kind of target.

The examples are picked from the code (the most used table, the most called
route, the most imported file, the most called function) and computed while
the site is generated, so they always show real output for this code base.
"""
import pathlib
import re
import time

from .. import cbm, column, deps, filetarget, gitutil, prisma, route, symbol
from ..model import CHECK, GROUP_ORDER, INDIRECT, MODIFY, Result
from ..tools import ToolError
from . import cell, database, md_table

TITLE = "assess_title"
TOOLS = ()  # the page itself always exists; each example says why it is missing
DOCS = "https://loicserre.github.io/impact/"
ROWS = 12


def build(ctx):
    parts = [ctx.t("assess_intro", docs=DOCS) + "\n",
             f"```bash\n{ctx.t('assess_install')}\n```\n",
             f"## {ctx.t('assess_which')}\n\n```mermaid\n{_decision(ctx)}```\n",
             md_table([ctx.t("col_group"), ctx.t("col_meaning")],
                      [[ctx.t(f"grp_{g}"), ctx.t(f"grp_{g}_means")] for g in GROUP_ORDER]),
             f"## {ctx.t('assess_steps_title')}\n\n{ctx.t('assess_steps')}\n",
             f"## {ctx.t('assess_pages_title')}\n\n" + md_table(
                 [ctx.t("col_question"), ctx.t("col_page")],
                 [[ctx.t(f"q_{slug}"), f"[{ctx.t(title)}]({slug}.md)"] for slug, title in (
                     ("database", "db_title"), ("system", "system_title"), ("files", "files_title"),
                     ("libraries", "libs_title"), ("code-analysis", "ca_title"), ("call-graph", "cg_title"))]),
             f"## {ctx.t('assess_examples')}\n\n{ctx.t('assess_examples_intro')}\n"]
    for kind, pick in (("column", _pick_column), ("route", _pick_route), ("file", _pick_file),
                       ("symbol", _pick_symbol)):
        parts.append(f"### {ctx.t('kind_' + kind)}\n")
        try:
            target = pick(ctx)
            parts.append(_example(ctx, kind, target) if target else ctx.t("assess_no_example") + "\n")
        except (ToolError, RuntimeError, OSError, ValueError) as e:
            parts.append(f"!!! warning \"{ctx.t('unavailable')}\"\n    {cell(e)}\n")
    return "\n".join(parts)


def _decision(ctx):
    rows = [("column", "Model.field"), ("route", "/api/..."), ("file", "lib/x.ts"), ("symbol", "functionName")]
    lines = ["flowchart LR", f"    Q{{{{\"{ctx.t('assess_q')}\"}}}}"]
    for kind, example in rows:
        lines.append(f"    Q -->|\"{ctx.t('kind_' + kind)}\"| {kind}[\"impact {example}\"]")
    lines.append(f"    column & route & file & symbol --> R[\"{ctx.t('grp_modify')}, {ctx.t('grp_check')}, "
                 f"{ctx.t('grp_tests')}, ...\"]")
    return "\n".join(lines) + "\n"


def _example(ctx, kind, target):
    result = Result(_shown(target), kind)
    start = time.monotonic()
    _analyze(ctx, kind, target, result)
    elapsed = time.monotonic() - start
    hits = result.merged()
    files = {g: sorted({(h.repo, h.path) for h in hits if h.group == g}) for g in GROUP_ORDER}
    counts = ", ".join(f"{len(files[g])} {ctx.t('grp_' + g).lower()}" for g in GROUP_ORDER if files[g])
    by_file = {}
    for h in sorted(hits):
        if h.group in (MODIFY, CHECK):
            entry = by_file.setdefault((h.group != MODIFY, h.repo, h.path), [h.group, [], h.source, h.reason])
            entry[1].append(h.line)
            if h.source not in entry[2].split(", "):
                entry[2] += ", " + h.source
    head = [ctx.t("col_location"), ctx.t("col_group"), ctx.t("col_found_by")]
    if ctx.lang == "fr":  # analysers write their reasons in French
        head.append(ctx.t("col_reason"))
    rows = [[f"`{ctx.name(repo, path)}:{_lines(lines)}`", ctx.t("grp_" + group), source]
            + ([cell(reason)] if ctx.lang == "fr" else [])
            for (_, repo, path), (group, lines, source, reason) in sorted(by_file.items())[:ROWS]]
    more = len(by_file) - ROWS
    return (f"```bash\nimpact {_shown(target)} --brief\n```\n\n"
            + ctx.t("assess_result", counts=counts or ctx.t("none"), seconds=f"{elapsed:.1f}") + "\n\n"
            + (md_table(head, rows) + "\n" if rows else "")
            + (ctx.t("assess_more", n=more) + "\n\n" if more > 0 else "")
            + (ctx.t("assess_indirect", n=len(files[INDIRECT])) + "\n" if files[INDIRECT] else ""))


def _shown(target):
    return target[1] if isinstance(target, tuple) else target


def _lines(nums, limit=6):
    nums = sorted(set(nums))
    return ",".join(map(str, nums[:limit])) + (f",+{len(nums) - limit}" if len(nums) > limit else "")


def _analyze(ctx, kind, target, result):
    ws, files = ctx.ws, ctx.files
    if kind == "column":
        column.analyze(ws, files, prisma.load(ws, files), target, result)
    elif kind == "route":
        route.analyze(ws, files, target, result, files.keys_by_repo())
    elif kind == "file":
        repo, path = target
        filetarget.analyze(ws, files, path, result, files.keys_by_repo(), ws.repo(repo).path)
        result.target = path
    else:
        symbol.analyze(ws, files, target, result)


def _pick_column(ctx):
    """A distinctive field of the table that the most files use: its name appears in few files, but at least 5."""
    if "prisma" in ctx.skip:
        return None
    models = prisma.load(ctx.ws, ctx.files)
    if not models:
        return None
    use = database.usage(ctx, models)
    for busiest in sorted(models.values(), key=lambda m: (-sum(len(v) for v in use[m.name].values()), m.name)):
        foreign = {k for f in busiest.fields.values() for k in f.relation_fields}
        plain = [f.name for f in busiest.fields.values() if not f.is_relation and f.name != "id"
                 and f.name not in foreign and not f.name.endswith("At")]
        if plain:
            break
    else:
        return None
    texts = [(pathlib.Path(r.path) / p).read_text(errors="replace")
             for r in ctx.ws.repos for p in ctx.files[r.name]
             if p.endswith(deps.JS_EXT + (".py", ".sql")) and "/generated/" not in p]
    spread = {name: sum(1 for t in texts if re.search(rf"\b{name}\b", t)) for name in plain}
    fit = sorted((n, name) for name, n in spread.items() if n >= 5)
    return f"{busiest.name}.{(fit[0][1] if fit else plain[0])}"


def _pick_route(ctx):
    """The route with the most callers."""
    if "csgraph" in ctx.skip:
        return None
    from .. import csg
    db = csg.ensure_scanned(ctx.ws, ctx.files.keys_by_repo())
    callers = {}
    for role, _method, path, *_ in csg.http_links(db):
        if role == "caller":
            callers[path] = callers.get(path, 0) + 1
    return max(callers, key=lambda p: (callers[p], p)) if callers else None


def _pick_file(ctx):
    """The most imported source file, as (repo, path)."""
    if "depcruise" in ctx.skip:
        return None
    best = None
    for repo in ctx.ws.repos:
        js = [f for f in ctx.files[repo.name] if f.endswith(deps.JS_EXT)]
        if not js:
            continue
        graph = deps.js_graph(repo, js, ctx.ws.cache_dir, ctx.files.key(repo.name))
        for path, users in deps.reverse(graph).items():
            if gitutil.is_test(path) or "/generated/" in path:
                continue
            score = (len(users), repo.name, path)
            if best is None or score > best[0]:
                best = (score, (repo.name, path))
    return best[1] if best else None


def _pick_symbol(ctx):
    """The function with the most callers, according to codebase-memory-mcp."""
    if not cbm.available() or "cbm" in ctx.skip:
        return None
    best = None
    for repo in ctx.ws.repos:
        project = cbm.ensure_indexed(ctx.ws, repo, ctx.files.key(repo.name))
        prefix = project + "."
        for qn, fan_in in (cbm.architecture(project, ["hotspots"]).get("hotspots") or {}).get("rows") or []:
            name = qn.rpartition(".")[2]
            if qn.startswith(prefix) and name.isidentifier() and (best is None or int(fan_in) > best[0]):
                best = (int(fan_in), name)
    return best[1] if best else None
