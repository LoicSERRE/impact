"""Libraries page: dependencies declared in each manifest and the source files that import them."""
import collections
import json
import pathlib
import re
import sys
import tomllib

from .. import deps, gitutil
from . import md_table

TOOLS = ("depcruise",)
TITLE = "libs_title"
# Python distributions whose import name differs from the package name.
PY_IMPORT_NAMES = {"psycopg2-binary": "psycopg2", "python-jose": "jose", "pyyaml": "yaml", "beautifulsoup4": "bs4",
                   "pillow": "PIL", "scikit-learn": "sklearn", "python-dateutil": "dateutil",
                   "opencv-python": "cv2", "python-dotenv": "dotenv", "python-multipart": "multipart"}
REQ_RE = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)")


def build(ctx):
    parts = [ctx.t("libs_intro") + "\n"]
    for repo in ctx.ws.repos:
        declared = declared_dependencies(repo, ctx.files[repo.name])
        importers = imported_packages(ctx, repo)
        if ctx.multi():
            parts.append(f"## {repo.name}\n")
        level = "###" if ctx.multi() else "##"
        rows, seen = [], set()
        for (eco, name), (manifest, kind) in sorted(declared.items()):
            key = (eco, _import_name(eco, name))
            seen.add(key)
            rows.append([f"`{name}`", eco, f"`{manifest}`", ctx.t("kind_dev" if kind == "dev" else "kind_prod"),
                         len(importers.get(key, ()))])
        parts.append(md_table([ctx.t("col_library"), "", ctx.t("col_declared"), ctx.t("col_kind"),
                               ctx.t("col_importers")], rows) or ctx.t("none") + "\n")
        missing = sorted((k, v) for k, v in importers.items() if k not in seen)
        if missing:
            parts.append(f"{level} {ctx.t('libs_undeclared')}\n\n" + md_table(
                [ctx.t("col_library"), "", ctx.t("col_importers")],
                [[f"`{name}`", eco, ", ".join(f"`{f}`" for f in sorted(files)[:4]) + (f" +{len(files) - 4}" if len(files) > 4 else "")]
                 for (eco, name), files in missing]))
    return "\n".join(parts)


def _import_name(eco, name):
    if eco != "python":
        return name
    low = name.lower()
    return PY_IMPORT_NAMES.get(low, low.replace("-", "_"))


def declared_dependencies(repo, files):
    """(ecosystem, name) -> (manifest path, 'prod'|'dev') from package.json, requirements*.txt and pyproject.toml."""
    out = {}
    root = pathlib.Path(repo.path)
    for path in sorted(files):
        base = path.rsplit("/", 1)[-1]
        if "node_modules/" in path:
            continue
        try:
            if base == "package.json":
                data = json.loads((root / path).read_text())
                for section, kind in (("dependencies", "prod"), ("peerDependencies", "prod"), ("devDependencies", "dev")):
                    for name in data.get(section) or {}:
                        out.setdefault(("npm", name), (path, kind))
            elif re.fullmatch(r"requirements[\w.-]*\.txt", base):
                kind = "dev" if re.search(r"dev|test", base) else "prod"
                for line in (root / path).read_text().splitlines():
                    m = REQ_RE.match(line)
                    if m and not line.lstrip().startswith(("-", "#")):
                        out.setdefault(("python", m.group(1).lower()), (path, kind))
            elif base == "pyproject.toml":
                project = tomllib.loads((root / path).read_text()).get("project", {})
                for spec in project.get("dependencies", []):
                    m = REQ_RE.match(spec)
                    if m:
                        out.setdefault(("python", m.group(1).lower()), (path, "prod"))
        except (OSError, ValueError):
            continue
    return out


def imported_packages(ctx, repo):
    """(ecosystem, import name) -> {files}; tests excluded."""
    out = collections.defaultdict(set)
    files = ctx.files[repo.name]
    for src, pkgs in deps.js_packages(repo, files, ctx.ws.cache_dir, ctx.files.key(repo.name)).items():
        if not gitutil.is_test(src):
            for p in pkgs:
                out[("npm", p)].add(src)
    local = _local_python_modules(files)
    root = pathlib.Path(repo.path)
    for path in files:
        if not path.endswith(".py") or gitutil.is_test(path):
            continue
        here = {m.split(".")[0] for m in _siblings(files, path)}
        for name, level in deps._py_imports((root / path).read_text(errors="replace")):
            top = name.split(".")[0]
            if level or not top or top in sys.stdlib_module_names or top in local or top in here:
                continue
            out[("python", top.lower())].add(path)
    return out


def _local_python_modules(files):
    return {f.split("/", 1)[0].removesuffix(".py") for f in files if f.endswith(".py")}


def _siblings(files, path):
    folder = path.rsplit("/", 1)[0] + "/" if "/" in path else ""
    return {f[len(folder):].split("/", 1)[0].removesuffix(".py") for f in files
            if f.startswith(folder) and f.endswith(".py")}
