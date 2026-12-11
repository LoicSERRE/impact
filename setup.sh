#!/usr/bin/env bash
# Installs impact's pinned helpers under vendor/ and links the command into ~/.local/bin.
# Re-runnable: each step is skipped when its result is already present.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENDOR="$ROOT/vendor"
CSG_VERSION="1.2.1"
CSG_ASSET="code-system-graph-x86_64-unknown-linux-gnu-v${CSG_VERSION}.tgz"
CSG_URL="https://github.com/dertin/code-system-graph/releases/download/v${CSG_VERSION}"

mkdir -p "$VENDOR"

if [[ ! -x "$ROOT/.venv/bin/python" ]]; then
  python3 -m venv "$ROOT/.venv"
fi
"$ROOT/.venv/bin/pip" install --quiet --upgrade "sqlglot>=30,<31" "pytest>=8"
"$ROOT/.venv/bin/pip" install --quiet --no-deps -e "$ROOT"

if [[ ! -x "$VENDOR/csgraph" ]]; then
  tmp="$(mktemp -d)"
  trap 'rm -rf "$tmp"' EXIT
  curl -sSL -o "$tmp/$CSG_ASSET" "$CSG_URL/$CSG_ASSET"
  curl -sSL -o "$tmp/SHA256SUMS" "$CSG_URL/SHA256SUMS"
  (cd "$tmp" && grep " ${CSG_ASSET}\$" SHA256SUMS | sha256sum -c --quiet -)
  tar -xzf "$tmp/$CSG_ASSET" -C "$tmp"
  install -m 0755 "$tmp/${CSG_ASSET%.tgz}/bin/csgraph" "$VENDOR/csgraph"
fi

if [[ ! -x "$VENDOR/depcruise/node_modules/.bin/depcruise" ]]; then
  mkdir -p "$VENDOR/depcruise"
  # TypeScript 7 is not supported by dependency-cruiser 18.
  (cd "$VENDOR/depcruise" && npm init -y >/dev/null && npm install --silent --no-fund --no-audit "dependency-cruiser@18" "typescript@<7")
fi

mkdir -p "$HOME/.local/bin"
ln -sfn "$ROOT/.venv/bin/impact" "$HOME/.local/bin/impact"
echo "impact installed: $(command -v impact || echo "$HOME/.local/bin/impact (add it to PATH)")"
