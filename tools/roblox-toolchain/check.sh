#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
export PATH="$PWD/bin:$PATH"
export HOME="$PWD/.home"
rokit list
python3 - <<'PY'
import subprocess, tomllib
for tool, spec in tomllib.load(open("rokit.toml","rb"))["tools"].items():
    actual=subprocess.check_output([tool,"--version"],text=True).strip().split()[-1]
    if actual!=spec.split("@")[-1]: raise SystemExit(f"{tool}: expected {spec}, found {actual}")
PY
cd smoke
tmp=$(mktemp -d)
trap 'rm -f "$tmp/smoke.rbxlx" "$tmp/control" "$tmp/map.json" "$tmp/bad.luau" "$tmp/type-error"; rmdir "$tmp"' EXIT
stylua --syntax Luau --check src test.luau negative.luau engine.luau
selene src
luau-lsp analyze --platform=standard src
# JohnnyMorganz/luau-lsp 1.70.1, scripts/globalTypes.None.d.luau (0382dc76ca9b73df3c8e7c9cd85a8dd493cbd0ae)
echo '9ad75109b8dc9197f6d1726208bfa0b12de47c3a43672a4fa43227f0cec609ee  ../roblox.d.luau' | shasum -a 256 -c -
rojo sourcemap default.project.json -o "$tmp/map.json"
check_engine() {
    luau-lsp analyze --platform=roblox --definitions=../roblox.d.luau --sourcemap="$tmp/map.json" "$1"
}
check_engine engine.luau
sed 's/add(2, 3)/add("wrong", 3)/' engine.luau > "$tmp/bad.luau"
if check_engine "$tmp/bad.luau" >"$tmp/type-error" 2>&1; then exit 1; fi
grep -q "TypeError: Expected this to be 'number', but got 'string'" "$tmp/type-error"
rojo build -o "$tmp/smoke.rbxlx"
grep -q ModuleScript "$tmp/smoke.rbxlx"
lune run test.luau
if lune run negative.luau >"$tmp/control" 2>&1; then exit 1; fi
grep -q 'assertion failed' "$tmp/control"
echo 'PASS: pinned versions, format, lint, pure and Roblox types, build and both Lune controls'
