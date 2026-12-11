#!/usr/bin/env bash
# Cuts a release: checks code and docs, bumps the version, tags, pushes and publishes the GitHub release.
# Publishing the release redeploys the documentation site (.github/workflows/docs.yml).
# Usage: scripts/release.sh 0.2.0
set -euo pipefail

version="${1:?usage: scripts/release.sh X.Y.Z}"
[[ "$version" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || { echo "version must be X.Y.Z, got: $version" >&2; exit 1; }
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

[[ "$(git branch --show-current)" == "main" ]] || { echo "release from main only" >&2; exit 1; }
[[ -z "$(git status --porcelain)" ]] || { echo "working tree not clean" >&2; exit 1; }
git fetch --quiet origin main
[[ "$(git rev-parse HEAD)" == "$(git rev-parse origin/main)" ]] || { echo "main is not in sync with origin/main" >&2; exit 1; }
git rev-parse -q --verify "refs/tags/v$version" >/dev/null && { echo "tag v$version already exists" >&2; exit 1; }

echo "== tests (code and docs drift)"
.venv/bin/python -m pytest -q
echo "== documentation build"
NO_MKDOCS_2_WARNING=1 .venv/bin/mkdocs build --strict --quiet --site-dir "$(mktemp -d)"
echo "== diagrams"
scripts/check-diagrams.sh

sed -i -E "s/^version = \"[^\"]+\"/version = \"$version\"/" pyproject.toml
git add pyproject.toml
git commit --quiet -m "chore(release): v$version"
git tag -a "v$version" -m "v$version"
git push --quiet origin main "v$version"
gh release create "v$version" --title "v$version" --generate-notes
echo "released v$version; the docs workflow now redeploys the site"
