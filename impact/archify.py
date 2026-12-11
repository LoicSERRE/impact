"""Archify (Apache-2.0): only its deterministic parts.

- `code-analysis prepare` analyses one language of one repository and writes a
  standalone HTML report (module graph, cycles, coupling, complexity, Atlas).
- `render` draws an ERD or architecture diagram from a JSON description; impact
  writes that JSON from the code itself, where Archify's own workflow has an
  AI agent write it.
"""
import json
import pathlib
import shutil
import tempfile

from .tools import VENDOR, ToolError, run

ROOT = VENDOR / "archify"
CLI = ROOT / "bin" / "archify.mjs"
LANGUAGES = {"ts": (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs"), "py": (".py",)}


def available():
    return CLI.is_file() and shutil.which("node") is not None


def languages_of(files):
    """Archify adapters worth running for a repository's tracked files."""
    return [lang for lang, exts in LANGUAGES.items() if any(f.endswith(exts) for f in files)]


def code_analysis(repo, language, out_dir, locale="en"):
    """Run the analysis; return (summary dict, path of the standalone HTML report)."""
    work = pathlib.Path(tempfile.mkdtemp(prefix="impact-archify-"))
    try:
        out = run(["node", CLI, "code-analysis", "prepare", repo.path, "--out", work,
                   "--language", language, "--locale", locale], timeout=1800)
        data = json.loads(out[out.index("{"):])
        html = pathlib.Path(data.get("html") or work / "analysis" / "repo.analysis.html")
        if not html.is_file():
            raise ToolError("Archify produced no report")
        out_dir.mkdir(parents=True, exist_ok=True)
        target = out_dir / f"{repo.name}-{language}.html"
        shutil.copyfile(html, target)
        return data.get("summary", {}), target
    finally:
        shutil.rmtree(work, ignore_errors=True)


def render(kind, ir, out_html):
    """Validate and render one diagram description (`erd`, `architecture`) to a standalone HTML file."""
    with tempfile.NamedTemporaryFile("w", suffix=f".{kind}.json", delete=False) as f:
        json.dump(ir, f)
    try:
        run(["node", CLI, "render", kind, f.name, out_html], timeout=600)
    finally:
        pathlib.Path(f.name).unlink(missing_ok=True)
    if not pathlib.Path(out_html).is_file():
        raise ToolError(f"Archify did not render the {kind} diagram")
    return pathlib.Path(out_html)
