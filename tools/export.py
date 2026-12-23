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
SKILLS = ("people-research", "gamedev", "roblox-gamedev", "roblox-plugin-dev", "blender-3d", "design", "research", "coding", "marketing")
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
    edits = []
    for row, before, size, after, digest, replacement in changes:
        width = before + size + after
        matches = [i + before for i in range(len(lines) - width + 1)
                   if hashlib.sha256("".join(lines[i:i + width]).encode()).hexdigest() == digest]
        if len(matches) != 1:
            raise ValueError(f"{name} near original line {row}: missing or ambiguous export anchor")
        edits.append((matches[0], size, replacement))
    for start, size, replacement in reversed(edits):
        lines[start:start + size] = [replacement]
    return "".join(lines)


def build(source, skills, private, roblox_root):
    files = {}
    # The manifest is an explicit allowlist. Never discover files in the source tree.
    manifest = json.loads((TOOLS / "edits.json").read_text())
    for name, changes in manifest.items():
        text = normalize((source / name).read_text(), private)
        if name == "AGENTS.global.md":
            text = re.sub(r"<!-- BEGIN [^\n]+-->\n## Temporary:.*?<!-- END [^\n]+-->\n?", "", text, flags=re.S)
            text = text.rstrip() + "\n"
        if name == "AGENTS.global.md" and "## Temporary:" in text.replace(
                "## Temporary: Sonnet 5.6 worker (2x Claude usage)\n", "", 1):
            raise ValueError("unrecognized temporary section in coordinator rules")
        files[name] = edit(name, text, changes)
    for skill in SKILLS:
        name = f"{skill}/SKILL.md"
        files["skills/" + name] = normalize((skills / name).read_text(), private)
    example = "roblox-plugin-dev/assets/SelectionReport.server.luau"
    files["skills/" + example] = normalize((skills / example).read_text(), private)
    # Only the portable smoke fixture. Never export games, vault notes, binaries or vendor packages.
    for name in ("check.sh", "rokit.toml", "smoke/default.project.json", "smoke/selene.toml",
                 "smoke/engine.luau", "smoke/negative.luau", "smoke/test.luau", "smoke/src/add.luau"):
        path = Path("tools/roblox-toolchain") / name
        files[str(path)] = normalize((roblox_root / path).read_text(), private)
    for name, template in TEMPLATES.items():
        files[name] = (TOOLS / "templates" / template).read_text()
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=HOME / ".config/t3-pstack")
    parser.add_argument("--skills", type=Path, default=HOME / ".claude/skills")
    parser.add_argument("--roblox-root", type=Path, default=TOOLS.parent)
    parser.add_argument("--out", type=Path, default=TOOLS.parent)
    args = parser.parse_args()
    out = args.out.resolve()
    private = json.loads(PRIVATE.read_text())
    if not isinstance(private, dict) or not private or not all(
            isinstance(k, str) and k and isinstance(v, str) for k, v in private.items()):
        raise ValueError("private.json must map nonempty literals to replacement strings")
    for src in (args.source.resolve(), args.skills.resolve(), PRIVATE.parent.resolve()):
        if out.is_relative_to(src) or src.is_relative_to(out):
            raise ValueError("output must be separate from all private sources")
    files = build(args.source, args.skills, private, args.roblox_root)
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
            print(test.name, result.stdout.strip().splitlines()[-1])
        for name in files:
            (out / name).parent.mkdir(parents=True, exist_ok=True)
            (stage / name).replace(out / name)
    print(f"Exported {len(files)} files")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as exc:
        sys.exit(f"Export failed: {exc}")
