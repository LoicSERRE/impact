"""GitNexus (PolyForm Noncommercial 1.0.0), used for call-graph impact, communities and processes.

`analyze --index-only` is the only indexing mode used: it writes `.gitnexus/`
inside the repository (GitNexus adds it to `.git/info/exclude`) and none of
the AGENTS.md, CLAUDE.md, skill or hook files of its default mode. `setup`,
which edits editor configurations, and `wiki`, which calls a language model,
are never run.
"""
import re

from .tools import VENDOR, ToolError, first_json, fresh, mark, run

BIN = VENDOR / "gitnexus" / "node_modules" / ".bin" / "gitnexus"


def available():
    return BIN.is_file()


def alias(ws, repo):
    return f"impact-{ws.id}-{repo.name}"


def ensure_indexed(ws, repo, state_key):
    if not available():
        raise ToolError(f"GitNexus missing: run setup.sh ({BIN})")
    stamp = ws.cache_dir / "gitnexus" / f"{repo.name}.stamp"
    if not fresh(stamp, state_key):
        run([BIN, "analyze", "--index-only", "--skip-agents-md", "--skip-skills", "--no-stats",
             "--name", alias(ws, repo), "--allow-duplicate-name", repo.path], cwd=repo.path, timeout=1800)
        mark(stamp, state_key)
    return alias(ws, repo)


def impact(repo_alias, symbol, depth=3):
    """[(path, depth, caller_name, confidence)] upstream of `symbol`, or [] when GitNexus does not know it."""
    try:
        data = first_json(run([BIN, "impact", symbol, "-r", repo_alias, "--depth", str(depth)], timeout=300))
    except ToolError:
        return []
    out = []
    for level, items in (data.get("byDepth") or {}).items():
        for it in items:
            if it.get("filePath"):
                out.append((it["filePath"], int(level), it.get("name", ""), float(it.get("confidence") or 0)))
    return out


def cypher(repo_alias, query):
    """Rows (lists of cell strings) of a read-only Cypher query; GitNexus answers with a Markdown table."""
    data = first_json(run([BIN, "cypher", query, "-r", repo_alias], timeout=300))
    if isinstance(data, list):  # empty results come back as a bare JSON list
        return [[str(v) for v in d.values()] if isinstance(d, dict) else [str(d)] for d in data]
    rows = []
    for line in data.get("markdown", "").splitlines()[2:]:
        cells = [c.strip() for c in re.split(r"(?<!\\)\|", line.strip())[1:-1]]
        if cells:
            rows.append(cells)
    return rows


def cycles(repo_alias):
    data = first_json(run([BIN, "check", "--cycles", "--json", "-r", repo_alias], timeout=300, ok=(0, 1)))
    return data


def forget(ws, repo):
    """Drop the index and registry entry of `repo` (temporary workspaces, tests)."""
    if available():
        try:
            run([BIN, "remove", "--force", alias(ws, repo)], timeout=120)
        except ToolError:
            pass
    (ws.cache_dir / "gitnexus" / f"{repo.name}.stamp").unlink(missing_ok=True)
