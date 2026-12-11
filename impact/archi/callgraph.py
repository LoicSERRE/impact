"""Call graph page: GitNexus functional areas (communities), execution flows (processes) and cycles."""
from .. import gitnexus
from . import cell, md_table

TOOLS = ("gitnexus",)
TITLE = "cg_title"


def build(ctx):
    if not gitnexus.available():
        return ctx.t("tool_missing", tool="GitNexus") + "\n"
    parts = [ctx.t("cg_intro") + "\n"]
    n_comm = n_proc = 0
    for repo in ctx.ws.repos:
        alias = gitnexus.ensure_indexed(ctx.ws, repo, ctx.files.key(repo.name))
        level = "###" if ctx.multi() else "##"
        if ctx.multi():
            parts.append(f"## {repo.name}\n")
        comms = gitnexus.cypher(alias, "MATCH (c:Community) RETURN c.label AS label, c.symbolCount AS n, "
                                       "c.cohesion AS cohesion ORDER BY n DESC LIMIT 20")
        procs = gitnexus.cypher(alias, "MATCH (p:Process) RETURN p.label AS label, p.stepCount AS steps "
                                       "ORDER BY steps DESC LIMIT 15")
        n_comm += int(_count(alias, "Community"))
        n_proc += int(_count(alias, "Process"))
        parts.append(f"{level} {ctx.t('cg_communities')}\n\n" + (md_table(
            [ctx.t("col_area"), ctx.t("col_symbols"), ctx.t("col_cohesion")],
            [[cell(label), n, f"{float(coh):.2f}" if _num(coh) else coh] for label, n, coh in comms])
            or ctx.t("none") + "\n"))
        parts.append(f"{level} {ctx.t('cg_processes')}\n\n" + (md_table(
            [ctx.t("col_flow"), ctx.t("col_steps")], [[cell(label), steps] for label, steps in procs])
            or ctx.t("none") + "\n"))
        cyc = gitnexus.cycles(alias).get("cycles") or []
        parts.append(f"{level} {ctx.t('cg_cycles')}\n\n" + (md_table(
            [ctx.t("col_cycle")], [[" → ".join(f"`{f}`" for f in c.get("files", []))] for c in cyc[:20]])  # a real path
            if cyc else ctx.t("files_no_cycle") + "\n"))
    ctx.used["gitnexus"] = ctx.t("used_gitnexus", communities=n_comm, processes=n_proc)
    return "\n".join(parts)


def _count(alias, label):
    rows = gitnexus.cypher(alias, f"MATCH (x:{label}) RETURN count(x) AS n")
    return rows[0][0] if rows and rows[0] and _num(rows[0][0]) else 0


def _num(text):
    try:
        float(text)
        return True
    except (TypeError, ValueError):
        return False
