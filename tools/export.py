"""Build the public tree from trusted local sources. Only publish after all checks pass."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

TOOLS = Path(__file__).resolve().parent
HOME = Path.home()
PRIVATE = HOME / ".config/mstack-export/private.json"
SKILLS = ("meditate", "ruminate", "social-scraping", "people-research", "gamedev", "roblox-gamedev", "roblox-plugin-dev", "blender-3d", "design", "research", "coding", "marketing")
TEMPLATES = {"quota/README.md": "quota.md", "mistral-burn/RULES.md": "mistral.md",
             "quota/labels.json.example": "labels.json.example"}
# Generic patterns only. Personal literals (names, domains, usernames) live in the private substitutions file.
LEAK = re.compile(
    r"[\w.+-]+@[\w.-]+\.[a-z]{2,}|@gmail|ssh\s+-i|\.[k]ey|(?:\d{1,3}\.){3}\d{1,3}"
    r"|codex[_]2|dual.cod[e]x|/Use[r]s/|-----BEGIN .*PRIV[A]TE KEY-----", re.I)


def normalize(text, private):
    for key in sorted(private, key=len, reverse=True):
        text = text.replace(key, private[key])
    return text.replace("t3-pstack", "mstack")


def edit(name, text, changes):
    """Each edit fingerprints removed lines plus nearby context, without shipping private text."""
    lines = text.splitlines(True)
    edits, stale = [], []
    for row, before, size, after, digest, replacement in changes:
        width = before + size + after
        matches = [i + before for i in range(len(lines) - width + 1)
                   if hashlib.sha256("".join(lines[i:i + width]).encode()).hexdigest() == digest]
        if len(matches) != 1:
            stale.append(row)
        else:
            edits.append((matches[0], size, replacement))
    if stale:
        rows = ", ".join(str(row) for row in stale)
        raise ValueError(f"{name} near original line(s) {rows}: missing or ambiguous export anchor")
    for start, size, replacement in sorted(edits, reverse=True):
        lines[start:start + size] = [replacement]
    return "".join(lines)


ASSETS = (
    "meditate/references/audit-checklist.md",
    "gamedev/references/free-game-art.md",
    "gamedev/references/map-builder.md",
    "gamedev/references/polish-mode.md",
    "gamedev/references/roblox-prompt-architect.md",
    "roblox-gamedev/references/headless-studio.md",
    "roblox-gamedev/references/motion-animator.md",
    "roblox-gamedev/scripts/new-roblox-project.sh",
    "roblox-gamedev/templates/rojo-project/.gitignore",
    "roblox-gamedev/templates/rojo-project/.luaurc",
    "roblox-gamedev/templates/rojo-project/AGENTS.md",
    "roblox-gamedev/templates/rojo-project/CLAUDE.md",
    "roblox-gamedev/templates/rojo-project/README.md",
    "roblox-gamedev/templates/rojo-project/default.project.json",
    "roblox-gamedev/templates/rojo-project/rokit.toml",
    "roblox-gamedev/templates/rojo-project/scripts/check.sh",
    "roblox-gamedev/templates/rojo-project/selene.toml",
    "roblox-gamedev/templates/rojo-project/src/client/Main.client.luau",
    "roblox-gamedev/templates/rojo-project/src/server/Main.server.luau",
    "roblox-gamedev/templates/rojo-project/src/shared/Math.luau",
    "roblox-gamedev/templates/rojo-project/stylua.toml",
    "roblox-gamedev/templates/rojo-project/tests/control_fail.test.luau",
    "roblox-gamedev/templates/rojo-project/tests/pass.test.luau",
    "roblox-gamedev/templates/rojo-project/wally.toml",
    "roblox-plugin-dev/assets/SelectionReport.server.luau",
    "gamedev/references/roblox-visual-pass.md",
    "gamedev/references/first-10-minutes.md",
    "gamedev/references/random-rewards-check.md",
    "gamedev/references/3d-style-picker.md",
    "gamedev/references/blueprintbin.md",
    "blender-3d/render_slot.py",
    "blender-3d/render_slot_tests.py",
)
ROBLOX_FILES = ("check.sh", "rokit.toml", "smoke/default.project.json", "smoke/selene.toml",
                "smoke/engine.luau", "smoke/negative.luau", "smoke/test.luau", "smoke/src/add.luau")


def build(source, skills, private, roblox_root, only=None):
    files = {}
    # The manifest is an explicit allowlist. Never discover files in the source tree.
    manifest = json.loads((TOOLS / "edits.json").read_text())
    names = list(manifest) + [f"skills/{skill}/SKILL.md" for skill in SKILLS]
    names += ["skills/" + name for name in ASSETS]
    names += [str(Path("tools/roblox-toolchain") / name) for name in ROBLOX_FILES]
    names += list(TEMPLATES)
    if only is None:
        wanted = set(names)
    else:
        wanted = set()
        for value in only:
            matched = {name for name in names
                       if name == value or (value.endswith("/") and name.startswith(value))}
            if not matched:
                raise ValueError(f"--only {value} matches no allowlisted export file")
            wanted |= matched
    stale = []
    # Skill files are copied whole unless edits.json lists them under their public path.
    paths = {name: source / name for name in manifest}
    paths.update({f"skills/{skill}/SKILL.md": skills / skill / "SKILL.md" for skill in SKILLS})
    paths.update({"skills/" + name: skills / name for name in ASSETS})
    for name, path in paths.items():
        if name not in wanted:
            continue
        text = normalize(path.read_text(), private)
        if name == "AGENTS.global.md":
            text = re.sub(r"<!-- BEGIN [^\n]+-->\n## Temporary:.*?<!-- END [^\n]+-->\n?", "", text, flags=re.S)
            sonnet = "## Temporary: Sonnet 5.6 worker (2x Claude usage)"
            text = re.sub(r"^## Temporary:.*?(?=^## |\Z)",
                          lambda m: m[0] if m[0].partition("\n")[0] == sonnet else "",
                          text, flags=re.M | re.S)
            text = text.rstrip() + "\n"
        try:
            files[name] = edit(name, text, manifest.get(name, []))
        except ValueError as exc:
            if only is not None:
                raise
            stale.append(str(exc))
    # Only the portable smoke fixture. Never export games, vault notes, binaries or vendor packages.
    for name in ROBLOX_FILES:
        path = Path("tools/roblox-toolchain") / name
        if str(path) not in wanted:
            continue
        files[str(path)] = normalize((roblox_root / path).read_text(), private)
    for name, template in TEMPLATES.items():
        if name in wanted:
            files[name] = (TOOLS / "templates" / template).read_text()
    if stale:
        raise ValueError("stale export anchors in " + "; ".join(stale)
                         + ". Review tools/edits.json; use --only PATH to export selected files.")
    return files


def scan(files, private):
    failures = []
    for name, text in files.items():
        for n, line in enumerate(text.splitlines(), 1):
            if LEAK.search(line) or any(k.casefold() in line.casefold() for k in private):
                failures.append(f"{name}:{n}")
    if failures:
        raise ValueError("leak gate rejected " + ", ".join(failures))


def write(root, files):
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        if path.suffix == ".sh":
            path.chmod(0o755)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=HOME / ".config/t3-pstack")
    parser.add_argument("--skills", type=Path, default=HOME / ".agents/skills")
    parser.add_argument("--roblox-root", type=Path, default=TOOLS.parent)
    parser.add_argument("--out", type=Path, default=TOOLS.parent)
    parser.add_argument("--only", action="append",
                        help="exact public path or directory prefix ending in /; repeatable")
    args = parser.parse_args()
    out = args.out.resolve()
    private = json.loads(PRIVATE.read_text())
    if not isinstance(private, dict) or not private or not all(
            isinstance(k, str) and k and isinstance(v, str) for k, v in private.items()):
        raise ValueError("private.json must map nonempty literals to replacement strings")
    for src in (args.source.resolve(), args.skills.resolve(), PRIVATE.parent.resolve()):
        if out.is_relative_to(src) or src.is_relative_to(out):
            raise ValueError("output must be separate from all private sources")
    files = build(args.source, args.skills, private, args.roblox_root, args.only)
    for name in files:
        path = out / name
        if path.resolve() != path or not path.is_relative_to(out) or ".." in Path(name).parts:
            raise ValueError(f"unsafe export destination: {name}")
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        stage = Path(tmp)
        write(stage, files)
        scan({name: (stage / name).read_text() for name in files}, private)
        sandbox = stage / ".test"
        sandbox.mkdir()
        env = dict(os.environ, TMPDIR=str(sandbox), HOME=str(sandbox))
        for test in sorted(stage.rglob("*_tests.py")):
            result = subprocess.run([sys.executable, "-I", str(test)], cwd=stage,
                                    env=env, capture_output=True, text=True)
            if result.returncode:
                raise ValueError(f"{test.name} failed\n{result.stdout}\n{result.stderr}")
            last = (result.stdout.strip() or result.stderr.strip()).splitlines()[-1:]
            print(test.name, last[0] if last else "passed")
        for name in files:
            (out / name).parent.mkdir(parents=True, exist_ok=True)
            (stage / name).replace(out / name)
    print(f"Exported {len(files)} files")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as exc:
        sys.exit(f"Export failed: {exc}")
