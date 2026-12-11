"""Fail when the code moves and the documentation no longer describes it.

Pure text checks: they run without the vendored tools, in the docs workflow too.
"""
import ast
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
PKG = ROOT / "impact"


def read(rel):
    return (ROOT / rel).read_text()


def all_docs():
    return "\n".join(p.read_text() for p in DOCS.rglob("*.md"))


def test_every_module_appears_in_the_architecture_page():
    page = read("docs/architecture.md")
    modules = [str(p.relative_to(PKG)) for p in PKG.rglob("*.py") if not p.name.startswith("__")]
    assert modules, "no module found"
    assert [m for m in modules if m not in page] == []


def test_every_cli_option_is_documented():
    tree = ast.parse(read("impact/cli.py"))
    options = [
        str(a.value) for node in ast.walk(tree)
        if isinstance(node, ast.Call) and getattr(node.func, "attr", "") == "add_argument"
        for a in node.args if isinstance(a, ast.Constant) and str(a.value).startswith("--")
    ]
    assert options, "no option found"
    text = all_docs() + read("README.md")
    assert [o for o in options if o not in text] == []


def test_every_output_group_is_explained_on_the_home_page():
    tree = ast.parse(read("impact/cli.py"))
    labels = next(
        node.value for node in ast.walk(tree)
        if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "LABELS" for t in node.targets)
    )
    assert isinstance(labels, ast.Dict)
    heads = [str(v.value).split(" (")[0] for v in labels.values if isinstance(v, ast.Constant)]
    page = read("docs/index.md")
    assert len(heads) >= 6
    assert [h for h in heads if h not in page] == []


def test_hit_sources_listed_in_the_architecture_page_match_the_code():
    used = {
        str(node.args[-1].value)
        for p in PKG.rglob("*.py") for node in ast.walk(ast.parse(p.read_text()))
        if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "Hit"
        and node.args and isinstance(node.args[-1], ast.Constant)
    }
    documented = set(re.findall(r"`([a-z-]+)`", read("docs/architecture.md").split("`source`", 1)[1].split("\n")[0]))
    assert used and used == documented


def test_csgraph_version_is_the_same_everywhere():
    found = re.search(r'^PINNED = "([\d.]+)"', read("impact/csg.py"), re.M)
    assert found
    pinned = found.group(1)
    assert re.search(rf'^CSG_VERSION="{re.escape(pinned)}"', read("setup.sh"), re.M)
    mentioned = set(re.findall(r"csgraph\s+([\d]+\.[\d]+\.[\d]+)", all_docs() + read("README.md")))
    assert mentioned == {pinned}


def test_every_page_is_in_the_navigation():
    nav = read("mkdocs.yml")
    pages = [str(p.relative_to(DOCS)) for p in DOCS.rglob("*.md")]
    assert [p for p in pages if p not in nav] == []
