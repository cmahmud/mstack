#!/bin/bash
# Use Codex's bundled installer and keep existing installations intact.
set -eu
home=${CODEX_HOME:-"$HOME/.codex"}
installer="$home/skills/.system/skill-installer/scripts/install-skill-from-github.py"
dest=${AGENTS_SKILLS_DIR:-"$HOME/.agents/skills"}
install_group() {
  local repo=$1 ref=$2 path name
  shift 2
  local paths=()
  for path in "$@"; do
    name=${path##*/}
    if [[ ! -f "$dest/$name/SKILL.md" ]]; then paths+=("$path"); fi
  done
  if (( ${#paths[@]} )); then
    python3 "$installer" --repo "$repo" --ref "$ref" --dest "$dest" --path "${paths[@]}"
  fi
}
install_group openai/skills 49f948faa9258a0c61caceaf225e179651397431 \
  skills/.curated/{playwright,security-best-practices,security-threat-model,jupyter-notebook,define-goal,cli-creator,playwright-interactive,security-ownership-map}
install_group openai/plugins 9eb71b6f05d57134d5f7ec35875f9e6bf0338eb4 \
  plugins/game-studio/skills/game-studio

chmod +x "$dest/playwright/scripts/playwright_cli.sh"
# These two skills resolve helpers relative to CODEX_HOME.
for name in playwright jupyter-notebook; do
  link="$home/skills/$name"
  if [[ ! -e "$link" && ! -L "$link" ]]; then ln -s "$dest/$name" "$link"; fi
done

# Plugins include resources beyond SKILL.md. Use the active Codex marketplace.
for plugin in plugin-eval github; do
  codex plugin add "$plugin@openai-curated"
done

runtime="$HOME/.local/share/mstack/playwright-interactive"
npm install --prefix "$runtime" --ignore-scripts --no-audit --no-fund --save-exact playwright@1.64.1
PLAYWRIGHT_SKIP_BROWSER_GC=1 "$runtime/node_modules/.bin/playwright" install chromium --only-shell
python3 "$(dirname "$0")/adapt-playwright.py" "$dest/playwright-interactive/SKILL.md"

# Install the pinned Plugin Eval CLI (zero npm deps, Node >=20) outside Codex cache.
eval_commit=9eb71b6f05d57134d5f7ec35875f9e6bf0338eb4
eval_dir="$HOME/.local/share/mstack/plugin-eval"
if [[ ! -f "$eval_dir/.mstack-commit" || "$(cat "$eval_dir/.mstack-commit" 2>/dev/null)" != "$eval_commit" ]]; then
  eval_tmp=$(mktemp -d)
  curl -fsSL "https://github.com/openai/plugins/archive/$eval_commit.tar.gz" -o "$eval_tmp/plugins.tar.gz"
  tar -xzf "$eval_tmp/plugins.tar.gz" -C "$eval_tmp" "plugins-$eval_commit/plugins/plugin-eval"
  mkdir -p "$(dirname "$eval_dir")"
  rm -rf "$eval_dir.new"
  cp -R "$eval_tmp/plugins-$eval_commit/plugins/plugin-eval" "$eval_dir.new"
  printf '%s\n' "$eval_commit" > "$eval_dir.new/.mstack-commit"
  rm -rf "$eval_dir"
  mv "$eval_dir.new" "$eval_dir"
  rm -rf "$eval_tmp"
fi
chmod +x "$eval_dir/scripts/plugin-eval.js"
mkdir -p "$HOME/.local/bin"
ln -sfn "$eval_dir/scripts/plugin-eval.js" "$HOME/.local/bin/plugin-eval"
