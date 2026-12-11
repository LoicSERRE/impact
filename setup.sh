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

# codebase-memory-mcp: binary only. Never run its `install` subcommand, which edits editor configs.
CBM_VERSION="0.13.0"
CBM_ASSET="codebase-memory-mcp-linux-amd64.tar.gz"
CBM_URL="https://github.com/DeusData/codebase-memory-mcp/releases/download/v${CBM_VERSION}"
if [[ ! -x "$VENDOR/cbm/codebase-memory-mcp" ]]; then
  tmp_cbm="$(mktemp -d)"
  curl -sSL -o "$tmp_cbm/$CBM_ASSET" "$CBM_URL/$CBM_ASSET"
  curl -sSL -o "$tmp_cbm/checksums.txt" "$CBM_URL/checksums.txt"
  (cd "$tmp_cbm" && grep " ${CBM_ASSET}\$" checksums.txt | sha256sum -c --quiet -)
  mkdir -p "$VENDOR/cbm"
  tar -xzf "$tmp_cbm/$CBM_ASSET" -C "$VENDOR/cbm"
  rm -rf "$tmp_cbm"
fi

# Archify (Apache-2.0): only its deterministic parts are used (code-analysis, render).
ARCHIFY_VERSION="3.3.5"
ARCHIFY_SHA256="9bd02384334090925b39bd08475b08853969c123bd8d120e85eefcc11c903277"
if [[ ! -f "$VENDOR/archify/bin/archify.mjs" ]]; then
  tmp_arch="$(mktemp -d)"
  curl -sSL -o "$tmp_arch/archify.zip" "https://github.com/tt-a1i/archify/releases/download/v${ARCHIFY_VERSION}/archify.zip"
  echo "$ARCHIFY_SHA256  $tmp_arch/archify.zip" | sha256sum -c --quiet -
  python3 -m zipfile -e "$tmp_arch/archify.zip" "$tmp_arch/x"
  rm -rf "$VENDOR/archify"
  mv "$tmp_arch/x/archify" "$VENDOR/archify"
  rm -rf "$tmp_arch"
fi

# GitNexus (PolyForm Noncommercial): index only, never `setup`, which edits editor configs.
GITNEXUS_VERSION="1.6.12"
if [[ ! -x "$VENDOR/gitnexus/node_modules/.bin/gitnexus" ]]; then
  mkdir -p "$VENDOR/gitnexus"
  (cd "$VENDOR/gitnexus" && npm init -y >/dev/null && npm install --silent --no-fund --no-audit "gitnexus@${GITNEXUS_VERSION}")
fi

mkdir -p "$HOME/.local/bin"
ln -sfn "$ROOT/.venv/bin/impact" "$HOME/.local/bin/impact"
echo "impact installed: $(command -v impact || echo "$HOME/.local/bin/impact (add it to PATH)")"
