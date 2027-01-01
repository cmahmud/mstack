#!/usr/bin/env bash
set -euo pipefail

if [[ $# -lt 1 || $# -gt 2 ]]; then
	echo "Usage: $(basename "$0") <target-dir> [project-name]" >&2
	exit 2
fi

TARGET_DIR="$1"
TEMPLATE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../templates/rojo-project" && pwd)"

if [[ ! -d "$TEMPLATE_DIR" ]]; then
	echo "ERROR: template directory not found: $TEMPLATE_DIR" >&2
	exit 1
fi

if [[ -e "$TARGET_DIR" ]]; then
	if [[ ! -d "$TARGET_DIR" ]]; then
		echo "ERROR: target exists and is not a directory: $TARGET_DIR" >&2
		exit 1
	fi
	if [[ -n "$(ls -A "$TARGET_DIR")" ]]; then
		echo "ERROR: target directory is not empty: $TARGET_DIR" >&2
		exit 1
	fi
else
	mkdir -p "$TARGET_DIR"
fi

TARGET_DIR="$(cd "$TARGET_DIR" && pwd)"
PROJECT_NAME="${2:-$(basename "$TARGET_DIR")}"

# Sanitize slug for wally.toml (lowercase alphanumeric and hyphens).
PROJECT_SLUG="$(printf '%s' "$PROJECT_NAME" | tr '[:upper:]' '[:lower:]' | sed -E 's/[^a-z0-9]+/-/g; s/^-+//; s/-+$//')"
if [[ -z "$PROJECT_SLUG" ]]; then
	PROJECT_SLUG="roblox-project"
fi

cp -R "$TEMPLATE_DIR"/. "$TARGET_DIR"/

if [[ ! -f "$TARGET_DIR/roblox.d.luau" ]]; then
	cp "$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/defs/roblox.d.luau" "$TARGET_DIR/roblox.d.luau"
fi

export PROJECT_NAME PROJECT_SLUG TARGET_DIR
python3 - <<'PY'
import os
from pathlib import Path

root = Path(os.environ["TARGET_DIR"])
name = os.environ["PROJECT_NAME"]
slug = os.environ["PROJECT_SLUG"]

for path in root.rglob("*"):
    if not path.is_file():
        continue
    if ".git" in path.parts:
        continue
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        continue
    updated = text.replace("__PROJECT_NAME__", name).replace("__PROJECT_SLUG__", slug)
    if updated != text:
        path.write_text(updated, encoding="utf-8")
PY

chmod +x "$TARGET_DIR/scripts/check.sh"

git -C "$TARGET_DIR" init -q
git -C "$TARGET_DIR" add -A
git -C "$TARGET_DIR" commit -q -m "Initial scaffold for $PROJECT_NAME"

echo "Scaffolded '$PROJECT_NAME' ($PROJECT_SLUG) at $TARGET_DIR"
bash "$TARGET_DIR/scripts/check.sh"
