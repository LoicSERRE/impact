#!/usr/bin/env bash
# Usage: scripts/check-diagrams.sh [docs-dir]  (default: this repo's docs/)
# Renders every Mermaid block of a docs folder with mermaid-cli (Docker) and fails on the first syntax error.
# MkDocs does not parse Mermaid: a broken diagram would only show up as an error box on the site.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
IMAGE="ghcr.io/mermaid-js/mermaid-cli/mermaid-cli:11.12.0@sha256:bad64c9d9ad917c8dfbe9d9e9c162b96f6615ff019b37058638d16eb27ce7783"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

DOCS="${1:-$ROOT/docs}"
python3 - "$DOCS" "$work" <<'PY'
import pathlib, re, sys
docs, out = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
n = 0
for f in sorted(docs.rglob("*.md")):
    for i, block in enumerate(re.findall(r"```mermaid\n(.*?)```", f.read_text(), re.S)):
        name = str(f.relative_to(docs)).replace("/", "__")[:-3]
        (out / f"{name}--{i}.mmd").write_text(block)
        n += 1
if n == 0:
    sys.exit("no Mermaid block found under docs/")
print(f"{n} diagrams")
PY

docker run --rm -u "$(id -u):$(id -g)" -v "$work":/data --entrypoint sh "$IMAGE" -c '
  failed=0
  for f in /data/*.mmd; do
    if ! /home/mermaidcli/node_modules/.bin/mmdc -q -p /puppeteer-config.json -i "$f" -o "${f%.mmd}.svg" > "${f%.mmd}.log" 2>&1; then
      echo "FAILED $(basename "$f" .mmd | sed "s/__/\//g; s/--/.md, diagram /")"
      grep -m3 -iE "error|expecting" "${f%.mmd}.log" | sed "s/^/  /"
      failed=1
    fi
  done
  exit $failed'
echo "all diagrams render"
