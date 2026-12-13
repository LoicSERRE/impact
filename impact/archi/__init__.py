"""`impact archi`: an architecture website for a workspace, built from every tool without any AI.

Each page module exposes TOOLS (the tool names `--skip` can drop), TITLE (an
i18n key) and build(ctx) -> markdown. A tool that is missing or fails turns
its page into a short notice instead of stopping the build.
"""
import datetime
import json
import pathlib
import re
import shutil
from dataclasses import dataclass, field

from .. import gitutil
from ..tools import ToolError
from ..workspace import Files, Workspace
from .i18n import STRINGS

SLUGS = ("index", "assess", "system", "files", "database", "libraries", "code-analysis", "call-graph")


@dataclass
class Context:
    ws: Workspace
    files: Files
    docs: pathlib.Path
    lang: str
    skip: set = field(default_factory=set)
    used: dict = field(default_factory=dict)  # tool -> what it produced, for the overview

    def t(self, key, **kw):
        text = STRINGS[self.lang].get(key) or STRINGS["en"][key]
        return text.format(**kw) if kw else text

    @property
    def assets(self):
        path = self.docs / "assets"
        path.mkdir(parents=True, exist_ok=True)
        return path

    def multi(self):
        return len(self.ws.repos) > 1

    def name(self, repo, path):
        return f"{repo}/{path}" if self.multi() else path


def md_table(headers, rows):
    if not rows:
        return ""
    out = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    out += ["| " + " | ".join(cell(c) for c in r) + " |" for r in rows]
    return "\n".join(out) + "\n"


def cell(value):
    return str(value).replace("|", "\\|").replace("\n", " ")


def mermaid_id(text):
    return "n_" + re.sub(r"\W", "_", text)


def mermaid_label(text):
    return '"' + str(text).replace('"', "'") + '"'


def _pages():
    from . import assess, callgraph, codeanalysis, database, files, libraries, overview, system
    return {"index": overview, "assess": assess, "system": system, "files": files, "database": database,
            "libraries": libraries, "code-analysis": codeanalysis, "call-graph": callgraph}


def build_site(ws, out, lang="en", skip=()):
    """Write a MkDocs project (mkdocs.yml + docs/) for `ws` into `out`; return the list of page notices."""
    out = pathlib.Path(out)
    docs = out / "docs"
    if docs.exists():
        shutil.rmtree(docs)
    docs.mkdir(parents=True)
    ctx = Context(ws, Files(ws), docs, lang, set(skip))
    pages, notices = _pages(), []
    bodies = {}
    for slug in SLUGS:
        if slug == "index":
            continue  # written last: it summarises what the other pages could use
        bodies[slug] = _build_page(ctx, pages[slug], notices)
    bodies["index"] = _build_page(ctx, pages["index"], notices)
    for slug, body in bodies.items():
        (docs / f"{slug}.md").write_text(body)
    (out / "mkdocs.yml").write_text(_mkdocs_yml(ctx, pages))
    return notices


def _build_page(ctx, module, notices):
    title = ctx.t(module.TITLE)
    skipped = [t for t in module.TOOLS if t in ctx.skip]
    if skipped and len(skipped) == len(module.TOOLS):
        return f"# {title}\n\n" + ctx.t("skipped", tools=", ".join(skipped)) + "\n"
    try:
        return f"# {title}\n\n" + module.build(ctx)
    except (ToolError, RuntimeError, OSError, json.JSONDecodeError) as e:
        notices.append(f"{title}: {e}")
        return f"# {title}\n\n!!! warning \"{ctx.t('unavailable')}\"\n    {cell(e)}\n"


def _mkdocs_yml(ctx, pages):
    nav = "\n".join(f"  - {json.dumps(ctx.t(pages[s].TITLE), ensure_ascii=False)}: {s}.md" for s in SLUGS)
    repos = ", ".join(r.name for r in ctx.ws.repos)
    return f"""site_name: {json.dumps(ctx.t('site_name', repos=repos), ensure_ascii=False)}
docs_dir: docs
strict: true
theme:
  name: material
  language: {ctx.lang}
  features: [navigation.top, content.code.copy, search.highlight]
  palette:
    - scheme: default
      toggle: {{ icon: material/weather-night, name: Dark }}
    - scheme: slate
      toggle: {{ icon: material/weather-sunny, name: Light }}
markdown_extensions:
  - admonition
  - tables
  - attr_list
  - pymdownx.details
  - pymdownx.superfences:
      custom_fences:
        - name: mermaid
          class: mermaid
          format: !!python/name:pymdownx.superfences.fence_code_format
nav:
{nav}
"""


def generated_line(ctx):
    heads = ", ".join(f"{r.name} @ {gitutil.run(['git', 'rev-parse', '--short', 'HEAD'], r.path).stdout.strip()}" for r in ctx.ws.repos)
    return ctx.t("generated", date=datetime.date.today().isoformat(), heads=heads)
