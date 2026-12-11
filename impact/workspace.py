"""Which repositories one `impact` call looks at.

An `impact.toml` found in the current directory or a parent lists the
repositories of a project; without one, the current git repository is used
alone, so a single-repo project needs no configuration:

    [repos]
    app = "app"            # path relative to impact.toml
    sync = "../sync-svc"
"""
import hashlib
import os
import pathlib
import subprocess
import tomllib

from . import gitutil
from .model import Repo

CONFIG_NAME = "impact.toml"


class WorkspaceError(Exception):
    pass


def _git_toplevel(start):
    try:
        out = subprocess.run(["git", "-C", str(start), "rev-parse", "--show-toplevel"],
                             capture_output=True, text=True, check=True)
    except subprocess.CalledProcessError as e:
        raise WorkspaceError(f"{start} is not inside a git repository and no {CONFIG_NAME} was found") from e
    return pathlib.Path(out.stdout.strip())


def find_config(start):
    for d in [start, *start.parents]:
        candidate = d / CONFIG_NAME
        if candidate.is_file():
            return candidate
    return None


class Workspace:
    def __init__(self, root, repos):
        self.root = pathlib.Path(root)
        self.repos = repos
        key = "\n".join(f"{r.name}={r.path}" for r in repos)
        self.id = hashlib.sha1(key.encode()).hexdigest()[:16]
        self.cache_dir = pathlib.Path(os.environ.get("XDG_CACHE_HOME", pathlib.Path.home() / ".cache")) / "impact" / self.id
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def repo(self, name):
        return next(r for r in self.repos if r.name == name)

    @classmethod
    def load(cls, start=None, config=None):
        start = pathlib.Path(start or os.getcwd()).resolve()
        cfg = pathlib.Path(config).resolve() if config else find_config(start)
        if cfg is None:
            top = _git_toplevel(start)
            return cls(top, [Repo(top.name, str(top))])
        data = tomllib.loads(cfg.read_text())
        entries = data.get("repos")
        if not isinstance(entries, dict) or not entries:
            raise WorkspaceError(f"{cfg}: a non-empty [repos] table is required")
        repos = []
        for name, rel in entries.items():
            path = (cfg.parent / rel).resolve()
            if not (path / ".git").exists():
                raise WorkspaceError(f"{cfg}: repo '{name}' -> {path} is not a git checkout")
            repos.append(Repo(name, str(path)))
        return cls(cfg.parent, repos)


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
