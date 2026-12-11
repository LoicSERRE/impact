"""Regression on the two reference cases measured on finalibaba-selfhosted.

Skipped unless the evaluation checkout exists (it lives outside this repo:
IMPACT_EVAL_DIR, default ~/Projets/recherches/eval).
"""
import csv
import os
import pathlib

import pytest

from impact.cli import run
from impact.model import CHECK, MODIFY, TESTS
from impact.workspace import Workspace

EVAL = pathlib.Path(os.environ.get("IMPACT_EVAL_DIR", pathlib.Path.home() / "Projets/recherches/eval"))
CLONE = EVAL / "finalibaba"
POLY = EVAL / "poly"
TRUTH = EVAL / "groundtruth"

pytestmark = pytest.mark.skipif(not (CLONE / ".git").exists(), reason="evaluation checkout absent")


def by_file(result):
    out = {}
    for h in result.merged():
        out.setdefault((h.repo, h.path), set()).add(h.group)
    return out


def test_account_syncid_finds_every_file_to_change():
    g = {path: groups for (_, path), groups in by_file(run("Account.syncId", Workspace.load(CLONE), str(CLONE))).items()}
    truth = list(csv.DictReader(open(TRUTH / "case_a_account_syncid.csv")))
    must = [r["file"] for r in truth if r["role"] == "must"]
    missed = [f for f in must if not g.get(f, set()) & {MODIFY, CHECK}]
    assert missed == []
    critical = [r["file"] for r in truth if r["critical"] == "1"]
    assert [f for f in critical if MODIFY not in g.get(f, set())] == []


def test_account_syncid_never_marks_a_homonym_file_as_must_change():
    g = {path: groups for (_, path), groups in by_file(run("Account.syncId", Workspace.load(CLONE), str(CLONE))).items()}
    homonyms = [r["file"] for r in csv.DictReader(open(TRUTH / "case_a_homonyms.csv"))]
    assert [f for f in homonyms if MODIFY in g.get(f, set())] == []


def test_alerts_check_critical_core():
    g = {path: groups for (_, path), groups in by_file(run("/api/alerts/check", Workspace.load(CLONE), str(CLONE))).items()}
    assert MODIFY in g["app/api/alerts/check/route.ts"]
    assert MODIFY in g["sync/main.py"]
    assert MODIFY in g["sync/sync_tr_realtime.py"]
    assert CHECK in g["proxy.ts"]
    assert TESTS in g["__tests__/proxy-matcher.test.ts"]


@pytest.mark.skipif(not (POLY / "impact.toml").exists(), reason="two-repo split absent")
def test_alerts_check_across_two_repositories():
    g = by_file(run("/api/alerts/check", Workspace.load(POLY / "app"), str(POLY / "app")))
    assert MODIFY in g[("app", "app/api/alerts/check/route.ts")]
    assert MODIFY in g[("sync", "main.py")]
    assert MODIFY in g[("sync", "sync_tr_realtime.py")]


def test_get_view_context_callers():
    r = run("getViewContext", Workspace.load(CLONE), str(CLONE))
    direct = {h.path for h in r.merged() if h.group == MODIFY}
    assert {"app/page.tsx", "app/accounts/page.tsx", "app/analytics/page.tsx", "lib/actions/palette.ts"} <= direct


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    from impact.archi import build_site
    out = tmp_path_factory.mktemp("finalibaba-site")
    notices = build_site(Workspace.load(CLONE), out, "en")
    return out, notices


def test_site_builds_without_notices(site):
    assert site[1] == []


def test_site_erd_has_every_table(site):
    text = (site[0] / "docs" / "database.md").read_text()
    er = text.split("```mermaid", 1)[1].split("```", 1)[0]
    assert er.count('["') == 34


def test_site_links_the_sync_service_to_alerts_check(site):
    text = (site[0] / "docs" / "system.md").read_text()
    row = next(line for line in text.splitlines() if "`/api/alerts/check`" in line)
    assert "`sync/main.py:232`" in row and "`app/api/alerts/check/route.ts" in row
    assert "n_sync -->|" in text and "n_app -->|" in text
