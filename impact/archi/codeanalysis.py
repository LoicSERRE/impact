"""Code analysis page: Archify's static analysis report, one per repository and language."""
from .. import archify
from . import cell, md_table

TOOLS = ("archify",)
TITLE = "ca_title"


def build(ctx):
    if not archify.available():
        return ctx.t("tool_missing", tool="Archify") + "\n"
    parts = [ctx.t("ca_intro") + "\n"]
    reports = 0
    for repo in ctx.ws.repos:
        for lang in archify.languages_of(ctx.files[repo.name]):
            summary, html = archify.code_analysis(repo, lang, ctx.assets, locale="en")
            reports += 1
            counts = summary.get("counts", {})
            files = (summary.get("coverage", {}).get("files") or {}).get("analyzed", "?")
            title = f"{repo.name} ({lang})" if ctx.multi() else lang.upper() if lang == "ts" else "Python"
            parts.append(f"## {title}\n\n" + ctx.t("ca_findings", errors=counts.get("error", 0),
                                                   warnings=counts.get("warning", 0), infos=counts.get("info", 0),
                                                   files=files)
                         + f"\n\n[{ctx.t('open_full')}](assets/{html.name}){{ target=_blank }}\n")
            leads = summary.get("leads") or []
            if leads:
                parts.append(f"### {ctx.t('ca_leads')}\n\n" + md_table(
                    [ctx.t("col_severity"), ctx.t("col_message"), ctx.t("col_where")],
                    [[lead.get("severity", ""), cell(lead.get("message", "")), f"`{lead.get('where', '')}`"]
                     for lead in leads[:10]]))
    ctx.used["archify-analysis"] = ctx.t("used_archify_ca", reports=reports)
    return "\n".join(parts)
