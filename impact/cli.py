"""impact: list what a planned change touches, across one or several repositories.

    impact Account.syncId          a database column (Prisma model or SQL table)
    impact /api/alerts/check       an HTTP route
    impact lib/domain/sync-ids.ts  a file

No AI is involved: Prisma schema, SQL parsing (sqlglot), import graphs
(dependency-cruiser, Python ast), Code System Graph and git grep.
"""
import argparse
import json
import os
import sys
import time

from . import column, filetarget, gitutil, prisma, route
from .model import CHECK, GROUP_ORDER, HOMONYM, INDIRECT, MODIFY, REFERENCE, TESTS, Result
from .workspace import Workspace, WorkspaceError

LABELS = {MODIFY: "À MODIFIER", CHECK: "À VÉRIFIER", TESTS: "TESTS", INDIRECT: "INDIRECTS (via d'autres fichiers)",
          HOMONYM: "HOMONYMES (autre propriétaire)",
          REFERENCE: "RÉFÉRENCE (doc, commentaires, migrations appliquées)"}
FOLDED = (INDIRECT, HOMONYM, REFERENCE)  # counted, listed only with --all


class Files(dict):
    """Repo name -> tracked + untracked files, with each repo's state key."""

    def __init__(self, ws):
        super().__init__()
        self._keys = {}
        for r in ws.repos:
            self[r.name] = gitutil.tracked_files(r.path)
            self._keys[r.name] = gitutil.state_key(r.path)

    def key(self, name):
        return self._keys[name]

    def keys_by_repo(self):
        return dict(self._keys)


def kind_of(target, cwd):
    if target.startswith("/"):
        return "route"
    if "/" in target or os.path.exists(os.path.join(cwd, target)) or os.path.splitext(target)[1] in (
            ".ts", ".tsx", ".js", ".py", ".jsx", ".mjs"):
        return "file"
    if "." in target:
        return "column"
    raise SystemExit(f"cible non reconnue : {target} (Table.colonne, /route ou chemin de fichier)")


def run(target, ws, cwd):
    files = Files(ws)
    kind = kind_of(target, cwd)
    result = Result(target, kind)
    if kind == "column":
        models = prisma.load(ws, files)
        column.analyze(ws, files, models, target, result)
    elif kind == "route":
        route.analyze(ws, files, target, result, files.keys_by_repo())
    else:
        filetarget.analyze(ws, files, target, result, files.keys_by_repo(), cwd)
    return result


def _by_file(items):
    """[(repo, path, [lines], reason)] keeping the first reason of each file."""
    files = {}
    for h in items:
        entry = files.setdefault((h.repo, h.path), [[], h.reason])
        entry[0].append(h.line)
    return [(repo, path, sorted(set(lines)), reason) for (repo, path), (lines, reason) in files.items()]


def _lines(nums, limit=6):
    shown = ",".join(map(str, nums[:limit]))
    return shown + (f",+{len(nums) - limit}" if len(nums) > limit else "")


def render(result, ws, elapsed, show_all, brief):
    hits = result.merged()
    multi = len(ws.repos) > 1
    groups = {g: _by_file([h for h in hits if h.group == g]) for g in GROUP_ORDER}
    name = (lambda repo, path: f"{repo}/{path}") if multi else (lambda repo, path: path)
    counts = (f"{len(groups[MODIFY])} à modifier, {len(groups[CHECK])} à vérifier, {len(groups[TESTS])} tests, "
              f"{len(groups[INDIRECT])} indirects, {len(groups[HOMONYM])} homonymes, "
              f"{len(groups[REFERENCE])} références (fichiers)")
    out = []
    if brief:
        for g, mark in ((MODIFY, "M"), (CHECK, "?")):
            for repo, path, nums, reason in groups[g]:
                out.append(f"{mark} {name(repo, path)}:{_lines(nums)} {reason}")
        out.append("# " + counts)
        return "\n".join(out)
    out.append(f"impact {result.target}  [{result.kind}]  {', '.join(r.name for r in ws.repos)}  ({elapsed:.1f} s)")
    out += [f"  note: {n}" for n in result.notes]
    for g in GROUP_ORDER:
        items = groups[g]
        if not items:
            continue
        out.append(f"\n{LABELS[g]} ({len(items)} fichier(s))")
        if g in FOLDED and not show_all:
            out.append("  --all pour lister")
            continue
        cells = [(f"{name(repo, path)}:{_lines(nums)}", reason) for repo, path, nums, reason in items]
        width = min(64, max(len(c) for c, _ in cells))
        out += [f"  {c:<{width}}  {r}" for c, r in cells]
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="impact", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("target", help="Table.colonne, /route ou chemin de fichier")
    ap.add_argument("--config", help="chemin d'un impact.toml (sinon recherché vers le haut, sinon dépôt git courant)")
    ap.add_argument("--all", action="store_true", help="lister aussi indirects, homonymes et références")
    ap.add_argument("--brief", action="store_true", help="sortie minimale (à modifier / à vérifier), pour une IA")
    ap.add_argument("--json", action="store_true", help="sortie JSON")
    args = ap.parse_args(argv)
    cwd = os.getcwd()
    try:
        ws = Workspace.load(cwd, args.config)
    except WorkspaceError as e:
        print(f"impact: {e}", file=sys.stderr)
        return 2
    start = time.monotonic()
    result = run(args.target, ws, cwd)
    elapsed = time.monotonic() - start
    if args.json:
        print(json.dumps({"target": result.target, "kind": result.kind, "notes": result.notes,
                          "repos": {r.name: r.path for r in ws.repos},
                          "hits": [h.__dict__ for h in result.merged()]}, ensure_ascii=False, indent=1))
    else:
        print(render(result, ws, elapsed, args.all, args.brief))
    return 0


if __name__ == "__main__":
    sys.exit(main())
