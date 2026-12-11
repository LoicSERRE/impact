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
