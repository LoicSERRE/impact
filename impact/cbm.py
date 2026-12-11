"""codebase-memory-mcp (MIT), driven through its one-shot `cli` mode.

Only the binary is used: its `install` subcommand edits editor configurations
and is never called. Indexes live in the tool's own cache, one project per
repository, named after the workspace so two workspaces never collide.
"""
import json
import tempfile

from . import gitutil
from .tools import VENDOR, ToolError, first_json, fresh, mark, run

BIN = VENDOR / "cbm" / "codebase-memory-mcp"


def available():
    return BIN.is_file()


def project_name(ws, repo):
    return f"impact-{ws.id}-{repo.name}"


def _cli(tool, args, timeout=300):
    with tempfile.NamedTemporaryFile("w", suffix=".json") as f:
        json.dump(args, f)
        f.flush()
        out = run([BIN, "cli", "--quiet", tool, "--args-file", f.name], timeout=timeout)
    return first_json(out)


def ensure_indexed(ws, repo, state_key):
    """Index `repo` unless the last index was built from the same repository state."""
    if not available():
        raise ToolError(f"codebase-memory-mcp missing: run setup.sh ({BIN})")
    stamp = ws.cache_dir / "cbm" / f"{repo.name}.stamp"
    if fresh(stamp, state_key):
        return project_name(ws, repo)
    _cli("index_repository", {"repo_path": repo.path, "name": project_name(ws, repo), "mode": "fast"}, timeout=1800)
    mark(stamp, state_key)
    return project_name(ws, repo)


def architecture(project, aspects):
    return _cli("get_architecture", {"project": project, "aspects": aspects, "format": "json"})


def callers(repo, project, symbol, depth=3):
    """[(path, depth, caller_name)] of functions that call `symbol`, resolved to repo files."""
    data = _cli("trace_path", {"project": project, "function_name": symbol, "direction": "inbound",
                                "depth": depth, "format": "json"})
    by_module = _module_index(repo, project)
    out = []
    for group in (data.get("callers") or {}).get("groups", []):
        path = by_module.get(group.get("qn_prefix", ""))
        for name, hop in group.get("rows", []):
            if path:
                out.append((path, int(hop), name))
    return out


def _module_index(repo, project):
    """cbm qualified-name prefix (project.dir.file, extension dropped) -> repo file path."""
    index = {}
    for path in gitutil.tracked_files(repo.path):
        stem = path.rsplit(".", 1)[0] if "." in path.rsplit("/", 1)[-1] else path
        index[f"{project}.{stem.replace('/', '.')}"] = path
    return index


def forget(ws, repo):
    """Drop the index of `repo` (temporary workspaces, tests)."""
    if available():
        try:
            _cli("delete_project", {"project": project_name(ws, repo)})
        except ToolError:
            pass
    (ws.cache_dir / "cbm" / f"{repo.name}.stamp").unlink(missing_ok=True)
