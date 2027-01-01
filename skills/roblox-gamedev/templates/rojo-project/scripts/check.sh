#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

DEFS="${ROBLOX_DEFS:-}"
if [[ -z "$DEFS" && -f "$ROOT/roblox.d.luau" ]]; then
	DEFS="$ROOT/roblox.d.luau"
fi

if [[ -z "$DEFS" || ! -f "$DEFS" ]]; then
	echo "ERROR: roblox.d.luau not found. Set ROBLOX_DEFS or place roblox.d.luau in the project root." >&2
	exit 1
fi

SUMMARY=()

step() {
	local label="$1"
	shift
	echo "-> $label"
	if "$@"; then
		SUMMARY+=("PASS: $label")
	else
		SUMMARY+=("FAIL: $label")
		print_summary
		exit 1
	fi
}

print_summary() {
	echo ""
	echo "=== Check Summary ==="
	for line in "${SUMMARY[@]}"; do
		echo "  $line"
	done
}

mkdir -p build

step "rojo build" rojo build default.project.json -o build/place.rbxlx
step "rojo sourcemap" rojo sourcemap default.project.json -o sourcemap.json
step "stylua --check" stylua --syntax Luau --check src tests
step "selene" selene src
step "luau-lsp analyze" luau-lsp analyze --platform=roblox --definitions="$DEFS" --sourcemap=sourcemap.json src

echo "-> rbx-headless pass test"
if rbx-headless --empty --plain --jobs 2 --heap-mib 128 --timeout 15 "$ROOT/tests/pass.test.luau"; then
	SUMMARY+=("PASS: rbx-headless pass test")
else
	SUMMARY+=("FAIL: rbx-headless pass test")
	print_summary
	exit 1
fi

echo "-> rbx-headless negative control (expected failure)"
if rbx-headless --empty --plain --jobs 2 --heap-mib 128 --timeout 15 "$ROOT/tests/control_fail.test.luau" >"$TMP/control.out" 2>&1; then
	echo "ERROR: negative control unexpectedly passed!" >&2
	cat "$TMP/control.out" >&2
	SUMMARY+=("FAIL: rbx-headless negative control unexpectedly passed")
	print_summary
	exit 1
elif grep -qF "RBX_TEMPLATE_EXPECTED_CONTROL_FAILURE" "$TMP/control.out"; then
	echo "  (failed as expected)"
	SUMMARY+=("PASS: rbx-headless negative control failed as expected")
else
	echo "ERROR: negative control failed without the expected sentinel:" >&2
	cat "$TMP/control.out" >&2
	SUMMARY+=("FAIL: rbx-headless negative control wrong failure")
	print_summary
	exit 1
fi

LINT_PACK="$HOME/.agents/skill-packs/roblox-luau-lint"
LINT_SCRIPT="$LINT_PACK/scripts/luau_lint.py"
if [[ -f "$LINT_SCRIPT" ]]; then
	step "roblox-luau-lint" python3 -I "$LINT_SCRIPT" "$ROOT"
else
	echo "-> roblox-luau-lint (not installed at $LINT_SCRIPT; skipped)"
	SUMMARY+=("SKIP: roblox-luau-lint (not installed)")
fi

print_summary
