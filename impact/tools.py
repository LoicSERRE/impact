"""Shared plumbing for the vendored command-line tools (paths, runs, rebuild stamps)."""
import json
import pathlib
import subprocess
import tempfile

VENDOR = pathlib.Path(__file__).resolve().parent.parent / "vendor"


class ToolError(RuntimeError):
    pass


def run(cmd, cwd=None, timeout=600, ok=(0,)):
    """Run a tool, return stdout; raise ToolError with the tail of its output on failure.

    Output goes to temporary files, not pipes: a Node tool that exits right after
    writing (GitNexus) loses everything past the 64 KiB pipe buffer.
    """
    with tempfile.TemporaryFile("w+", encoding="utf-8", errors="replace") as out, \
            tempfile.TemporaryFile("w+", encoding="utf-8", errors="replace") as err:
        try:
            code = subprocess.run([str(c) for c in cmd], cwd=cwd, stdout=out, stderr=err, timeout=timeout).returncode
        except FileNotFoundError as e:
            raise ToolError(f"{cmd[0]} missing: run setup.sh") from e
        except subprocess.TimeoutExpired as e:
            raise ToolError(f"{pathlib.Path(str(cmd[0])).name} timed out after {timeout} s") from e
        out.seek(0)
        err.seek(0)
        stdout, stderr = out.read(), err.read()
    if code not in ok:
        tail = (stderr or stdout).strip()[-600:]
        raise ToolError(f"{pathlib.Path(str(cmd[0])).name} failed ({code}): {tail}")
    return stdout


def first_json(text):
    """Parse the first JSON value in `text` (some tools print banners or log lines before it)."""
    starts = [i for i in (text.find("{"), text.find("[")) if i >= 0]
    if not starts:
        raise ToolError("no JSON in tool output")
    return json.JSONDecoder().raw_decode(text[min(starts):])[0]


def fresh(stamp_file, want):
    """True when `stamp_file` already records `want`; the caller rebuilds and calls mark() otherwise."""
    return stamp_file.is_file() and stamp_file.read_text() == want


def mark(stamp_file, want):
    stamp_file.parent.mkdir(parents=True, exist_ok=True)
    stamp_file.write_text(want)
