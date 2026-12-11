"""Impact of changing a file: who imports it, directly or through others."""
import os

from . import deps, gitutil, route as route_mod
from .model import CHECK, INDIRECT, TESTS, Hit


def analyze(ws, files, target, result, state_keys, cwd):
    repo, rel = _locate(ws, target, cwd)
    if repo is None:
        result.notes.append(f"fichier introuvable dans l'espace de travail : {target}")
        return
    graph = deps.repo_graph(repo, files[repo.name], ws.cache_dir, files.key(repo.name))
    if rel not in graph:
        result.notes.append(f"{rel} n'est pas analysé (ni JS/TS ni Python)")
    for path, depth in sorted(deps.dependents(graph, rel).items(), key=lambda x: (x[1], x[0])):
        group = TESTS if gitutil.is_test(path) else CHECK if depth == 1 else INDIRECT
        result.add(Hit(repo.name, path, 1, group,
                       "importe directement" if depth == 1 else f"importe via {depth - 1} fichier(s)", "deps"))
    served = route_mod._next_route(rel)
    if served:
        result.notes.append(f"{rel} sert la route {served} : appelants HTTP ajoutés")
        route_mod.analyze(ws, files, served, result, state_keys)


def _locate(ws, target, cwd):
    absolute = os.path.abspath(os.path.join(cwd, target))
    for repo in ws.repos:
        if absolute.startswith(repo.path.rstrip("/") + "/"):
            return repo, os.path.relpath(absolute, repo.path)
    for repo in ws.repos:  # repo-relative path given from elsewhere
        if os.path.isfile(os.path.join(repo.path, target)):
            return repo, target
    return None, None
