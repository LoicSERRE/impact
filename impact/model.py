"""Result types shared by every analysis."""
from dataclasses import dataclass, field

MODIFY = "modify"        # will break or must change with the target
CHECK = "check"          # probably affected, a human must look
TESTS = "tests"          # test files that exercise the target
INDIRECT = "indirect"    # reached through other files only
HOMONYM = "homonym"      # same name, other owner (other table, other model)
REFERENCE = "reference"  # docs, comments, applied migrations: never edited

GROUP_ORDER = (MODIFY, CHECK, TESTS, INDIRECT, HOMONYM, REFERENCE)


@dataclass(frozen=True)
class Repo:
    name: str
    path: str  # absolute


@dataclass(frozen=True, order=True)
class Hit:
    repo: str
    path: str   # repository-relative
    line: int
    group: str = field(compare=False)
    reason: str = field(compare=False)
    source: str = field(compare=False)  # which analyzer produced it


@dataclass
class Result:
    target: str
    kind: str
    hits: list = field(default_factory=list)
    notes: list = field(default_factory=list)

    def add(self, hit):
        self.hits.append(hit)

    def merged(self):
        """One entry per (repo, path, line); the strongest group wins."""
        best = {}
        for h in self.hits:
            key = (h.repo, h.path, h.line)
            cur = best.get(key)
            if cur is None or GROUP_ORDER.index(h.group) < GROUP_ORDER.index(cur.group):
                best[key] = h
        return sorted(best.values())
