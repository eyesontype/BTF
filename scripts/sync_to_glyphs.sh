#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SRC="$REPO_ROOT/glyphs-scripts/InterleaveSplit.py"
DST_DIR="$HOME/Library/Application Support/Glyphs 3/Scripts"
DST="$DST_DIR/InterleaveSplit.py"

if [[ ! -f "$SRC" ]]; then
  echo "Source not found: $SRC" >&2
  exit 1
fi

mkdir -p "$DST_DIR"
cp "$SRC" "$DST"
echo "Synced to Glyphs: $DST"
