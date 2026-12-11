"""Impact of changing an HTTP route such as /api/alerts/check."""
import os
import re

from . import csg, gitutil
from .model import CHECK, MODIFY, REFERENCE, TESTS, Hit

HANDLER_RE = re.compile(r"(^|/)(src/)?app/(.+)/route\.[jt]sx?$")


def _next_route(path):
    """URL path served by a Next.js App Router file, or None."""
    m = HANDLER_RE.search(path)
    if not m:
        return None
    segs = [s for s in m.group(3).split("/") if not (s.startswith("(") and s.endswith(")")) and not s.startswith("@")]
    return "/" + "/".join(segs)


def _regex_forms(prefix):
    """Ways a route prefix shows up in matchers: plain, slash-escaped, starts-with."""
    return {prefix, prefix.replace("/", r"\/")}


def analyze(ws, files, route, result, state_keys):
    route = "/" + route.strip().lstrip("/").rstrip("/")
    try:
        db = csg.ensure_scanned(ws, state_keys)
        links = csg.route_links(db, route)
    except csg.CsgError as e:
        links = []
        result.notes.append(f"Code System Graph indisponible ({e}); recherche texte seule")
    by_path = {r.path: r.name for r in ws.repos}
    for role, method, repo_path, file, line, symbol in links:
        repo = by_path.get(repo_path, os.path.basename(repo_path))
        if role == "handler":
            result.add(Hit(repo, file, line, MODIFY, f"handler {method} {route}", "csgraph"))
        else:
            group = TESTS if gitutil.is_test(file) else MODIFY
            result.add(Hit(repo, file, line, group, f"appelle {method} {route} ({symbol})", "csgraph"))

    for repo in ws.repos:
        for path in files[repo.name]:
            if _next_route(path) == route:
                result.add(Hit(repo.name, path, 1, MODIFY, f"handler Next.js de {route}", "fs"))
        for path, line, text in gitutil.grep(repo.path, route):
            if gitutil.is_doc(path):
                group, why = REFERENCE, "documentation"
            elif gitutil.is_comment_line(text):
                group, why = REFERENCE, "commentaire"
            elif gitutil.is_test(path):
                group, why = TESTS, "test qui cite la route"
            else:
                group, why = MODIFY, "cite la route"
            result.add(Hit(repo.name, path, line, group, why, "text"))
        _prefix_rules(repo, route, result)
    if not any(h.reason.startswith("handler") for h in result.hits):
        result.notes.append(f"aucun handler trouvé pour {route} (route dynamique, autre framework, ou dépôt manquant ?)")


def _prefix_rules(repo, route, result):
    """Matchers on a parent prefix (auth exemptions, proxies, caches) that a move would escape."""
    segs = route.strip("/").split("/")
    for n in range(len(segs) - 1, 1, -1):
        prefix = "/" + "/".join(segs[:n])
        for form in _regex_forms(prefix):
            pattern = re.escape(form) + r"(?![\w-])(?!" + re.escape("/" + segs[n]) + r")"
            if form != prefix:
                pattern = re.escape(form) + r"(?![\w-])(?!" + re.escape("\\/" + segs[n]) + r")"
            for path, line, text in gitutil.grep(repo.path, pattern, fixed=False):
                if gitutil.is_doc(path):
                    continue
                if gitutil.is_comment_line(text):
                    group, why = REFERENCE, f"commentaire sur le préfixe {prefix}"
                elif gitutil.is_test(path):
                    group, why = TESTS, f"test d'une règle sur le préfixe {prefix}"
                else:
                    group, why = CHECK, f"règle sur le préfixe {prefix} (auth, proxy, cache ?)"
                result.add(Hit(repo.name, path, line, group, why, "prefix"))
