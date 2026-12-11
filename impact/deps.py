"""File-level import graphs: dependency-cruiser for JS/TS, the ast module for Python.

Both are cached per repository state key, so a second call on an unchanged
checkout costs a JSON read.
"""
import ast
import json
import os
import pathlib
import subprocess

from . import gitutil

VENDOR = pathlib.Path(__file__).resolve().parent.parent / "vendor"
DEPCRUISE = VENDOR / "depcruise" / "node_modules" / ".bin" / "depcruise"
JS_EXT = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs")

DEPCRUISE_CONFIG = """module.exports = {
  options: {
    doNotFollow: { path: "node_modules" },
    exclude: { path: "^(\\\\.next|dist|build|coverage)/" },
    tsPreCompilationDeps: true,
    %TSCONFIG%
    enhancedResolveOptions: { exportsFields: ["exports"], conditionNames: ["import", "require", "node", "default", "types"],
      extensions: [".ts", ".tsx", ".js", ".mjs", ".cjs", ".jsx", ".json", ".d.ts"] },
  },
};
"""


def _cached(cache_dir, name, key, build):
    path = cache_dir / f"{name}.json"
    if path.is_file():
        data = json.loads(path.read_text())
        if data.get("key") == key:
            return data["value"]
    value = build()
    path.write_text(json.dumps({"key": key, "value": value}))
    return value


def js_graph(repo, files, cache_dir, key):
    """{file: [imported repo files]} for JS/TS sources (generated and ignored files skipped)."""
    return _js_raw(repo, files, cache_dir, key)["graph"]


def js_packages(repo, files, cache_dir, key):
    """{file: [npm package names it imports]} for JS/TS sources."""
    return _js_raw(repo, files, cache_dir, key)["packages"]


def package_of(specifier):
    """npm package of an import specifier: `next/server` -> `next`, `@prisma/client/x` -> `@prisma/client`."""
    parts = specifier.split("/")
    return "/".join(parts[:2]) if specifier.startswith("@") else parts[0]


def _is_package(dep):
    """An npm import: resolved into node_modules, or unresolved and neither relative nor an alias."""
    if dep.get("coreModule"):
        return False
    if dep["resolved"].startswith("node_modules") or any(t.startswith("npm") for t in dep.get("dependencyTypes", [])):
        return True
    return bool(dep.get("couldNotResolve")) and not dep["module"].startswith((".", "/", "@/", "~/", "#"))


def _js_raw(repo, files, cache_dir, key):
    sources = [f for f in files if f.endswith(JS_EXT) and "/generated/" not in f and not f.endswith(".d.ts")]
    if not sources:
        return {"graph": {}, "packages": {}}

    def build():
        if not DEPCRUISE.exists():
            raise RuntimeError(f"dependency-cruiser missing: run setup.sh ({DEPCRUISE})")
        tsconfig = os.path.join(repo.path, "tsconfig.json")
        cfg = cache_dir / f"depcruise-{repo.name}.cjs"
        cfg.write_text(DEPCRUISE_CONFIG.replace(
            "%TSCONFIG%", f'tsConfig: {{ fileName: {json.dumps(tsconfig)} }},' if os.path.isfile(tsconfig) else ""))
        listing = cache_dir / f"depcruise-{repo.name}.files"
        listing.write_text("\n".join(sources))
        res = subprocess.run([str(DEPCRUISE), "--config", str(cfg), "--output-type", "json", *sources],
                             cwd=repo.path, capture_output=True, text=True)
        if res.returncode not in (0, 1) or not res.stdout.strip():
            raise RuntimeError(f"dependency-cruiser failed in {repo.name}: {res.stderr.strip()[:400]}")
        data = json.loads(res.stdout)
        graph, packages = {}, {}
        for mod in data["modules"]:
            src = mod["source"]
            if src.startswith("node_modules") or mod.get("coreModule"):
                continue
            deps_ = mod.get("dependencies", [])
            graph[src] = sorted({d["resolved"] for d in deps_
                                 if not d.get("couldNotResolve") and not d["resolved"].startswith("node_modules")
                                 and not d.get("coreModule")})
            packages[src] = sorted({package_of(d["module"]) for d in deps_ if _is_package(d)})
        return {"graph": graph, "packages": packages}

    return _cached(cache_dir, f"jsdeps2-{repo.name}", key, build)


def _py_imports(text):
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return []
    out = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            out += [(a.name, 0) for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            out.append((base, node.level))
            out += [((base + "." if base else "") + a.name, node.level) for a in node.names]
    return out


def py_graph(repo, files, cache_dir, key):
    """{file: [imported repo files]}; a module resolves against its own directory, then the repo root."""
    sources = [f for f in files if f.endswith(".py")]
    if not sources:
        return {}
    known = set(sources)

    def resolve(mod, level, src):
        parts = mod.split(".") if mod else []
        bases = []
        here = pathlib.PurePosixPath(src).parent
        if level:
            base = here
            for _ in range(level - 1):
                base = base.parent
            bases.append(base)
        else:
            bases += [here, pathlib.PurePosixPath("")]
        for base in bases:
            cand = base.joinpath(*parts) if parts else base
            for c in (os.path.normpath(f"{cand}.py"), os.path.normpath(f"{cand}/__init__.py")):
                if c in known:
                    return c
        return None

    def build():
        graph = {}
        for src in sources:
            text = pathlib.Path(repo.path, src).read_text(errors="replace")
            deps = {resolve(m, lvl, src) for m, lvl in _py_imports(text)}
            graph[src] = sorted(d for d in deps if d and d != src)
        return graph

    return _cached(cache_dir, f"py-{repo.name}", key, build)


def reverse(graph):
    rev = {}
    for src, deps in graph.items():
        for d in deps:
            rev.setdefault(d, []).append(src)
    return rev


def dependents(graph, target, max_depth=3):
    """{file: depth} of files that import `target`, directly (1) or through others."""
    rev = reverse(graph)
    seen, frontier = {}, [target]
    for depth in range(1, max_depth + 1):
        nxt = []
        for f in frontier:
            for d in rev.get(f, []):
                if d not in seen and d != target:
                    seen[d] = depth
                    nxt.append(d)
        frontier = nxt
    return seen


def repo_graph(repo, files, cache_dir, key):
    graph = dict(js_graph(repo, files, cache_dir, key))
    graph.update(py_graph(repo, files, cache_dir, key))
    return graph


def is_test(path):
    return gitutil.is_test(path)
