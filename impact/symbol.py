"""Impact of changing a function, class or method: its callers, from codebase-memory-mcp and GitNexus.

Both tools build a call graph without any language model; their answers are
merged, and a caller found by only one of them says so.
"""
from . import cbm, gitnexus, gitutil
from .model import INDIRECT, MODIFY, TESTS, Hit
from .tools import ToolError


def analyze(ws, files, target, result):
    name = target.rsplit(".", 1)[-1]  # Class.method -> method: both tools index methods by name
    tools = [t for t, mod in (("cbm", cbm), ("gitnexus", gitnexus)) if mod.available()]
    if not tools:
        result.notes.append("ni codebase-memory-mcp ni GitNexus installé : lancer setup.sh")
        return
    for repo in ws.repos:
        found = {}  # path -> (depth, caller, {tools})
        for tool in tools:
            try:
                rows = _callers(tool, ws, repo, files.key(repo.name), name)
            except ToolError as e:
                result.notes.append(f"{tool} : {e}")
                continue
            for path, depth, caller in rows:
                d, c, by = found.get(path, (depth, caller, set()))
                found[path] = (min(d, depth), c, by | {tool})
        for path, (depth, caller, by) in sorted(found.items()):
            line = _line_of(repo, path, name)
            src = "+".join(sorted(by))
            why = f"appelle {name}" + (f" (dans {caller})" if caller else "")
            why += "" if len(by) == len(tools) else f", vu par {src} seul"
            if gitutil.is_test(path):
                group = TESTS
            elif depth == 1:
                group = MODIFY
            else:
                group, why = INDIRECT, f"appelle {name} via {depth - 1} fonction(s)" + (f" ({caller})" if caller else "")
            result.add(Hit(repo.name, path, line, group, why, src))
    if not result.hits:
        result.notes.append(f"aucun appelant de {name} trouvé (symbole inconnu, ou appelé seulement par réflexion)")


def _callers(tool, ws, repo, key, name):
    if tool == "cbm":
        project = cbm.ensure_indexed(ws, repo, key)
        return cbm.callers(repo, project, name)
    alias = gitnexus.ensure_indexed(ws, repo, key)
    return [(path, depth, caller) for path, depth, caller, _conf in gitnexus.impact(alias, name)]


def _line_of(repo, path, name):
    """First line using `name` in `path`, preferring a call over the import that brings it in."""
    lines = [(ln, text) for p, ln, text in gitutil.grep(repo.path, name, word=True) if p == path]
    calls = [ln for ln, text in lines if not text.lstrip().startswith(("import ", "from ", "export {"))]
    return (calls or [ln for ln, _ in lines] or [1])[0]
