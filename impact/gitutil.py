"""Thin wrappers over git: tracked files, text search, a change-sensitive state key."""
import hashlib
import os
import re
import subprocess

CODE_EXT = {".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".py", ".sh", ".sql", ".prisma",
            ".yml", ".yaml", ".toml", ".json"}
DOC_EXT = {".md", ".mdx", ".rst", ".txt"}
TEST_RE = re.compile(r"(^|/)(__tests__|tests?)/|\.(test|spec)\.[cm]?[jt]sx?$|(^|/)test_[^/]*\.py$|_test\.py$")


def run(args, cwd):
    return subprocess.run(args, cwd=cwd, capture_output=True, text=True, check=False)


def tracked_files(repo_path):
    out = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                         cwd=repo_path, capture_output=True, check=True).stdout
    return [p for p in out.decode().split("\0") if p]


def state_key(repo_path):
    """Changes whenever HEAD moves or any tracked/untracked file changes."""
    head = run(["git", "rev-parse", "HEAD"], repo_path).stdout.strip()
    status = subprocess.run(["git", "status", "--porcelain=v1", "-z", "--untracked-files=all"],
                            cwd=repo_path, capture_output=True, check=True).stdout
    h = hashlib.sha1(head.encode() + status)
    for entry in status.decode().split("\0"):
        path = entry[3:] if len(entry) > 3 else ""
        full = os.path.join(repo_path, path)
        if path and os.path.isfile(full):
            st = os.stat(full)
            h.update(f"{path}:{st.st_mtime_ns}:{st.st_size}".encode())
    return h.hexdigest()


def grep(repo_path, pattern, fixed=True, word=False, ignore_case=False):
    """[(path, line, text)] over tracked and untracked (non-ignored) files."""
    args = ["git", "grep", "-n", "-I", "--untracked", "--no-color"]
    if fixed:
        args.append("-F")
    else:
        args.append("-P")
    if word:
        args.append("-w")
    if ignore_case:
        args.append("-i")
    args += ["-e", pattern]
    res = run(args, repo_path)
    hits = []
    for line in res.stdout.splitlines():
        path, _, rest = line.partition(":")
        num, _, text = rest.partition(":")
        if num.isdigit():
            hits.append((path, int(num), text))
    return hits


def ext(path):
    return os.path.splitext(path)[1].lower()


def is_doc(path):
    return ext(path) in DOC_EXT


def is_test(path):
    return bool(TEST_RE.search(path))


COMMENT_RE = re.compile(r"^\s*(//|#|\*|/\*|--|<!--)")


def is_comment_line(text):
    return bool(COMMENT_RE.match(text))
