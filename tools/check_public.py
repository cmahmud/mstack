#!/usr/bin/env python3
"""Fail if committed files or commit metadata leak private literals or leak patterns."""
import json, os, re, subprocess, sys
from pathlib import Path
TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
from export import LEAK  # noqa: E402
EMAIL = re.compile(r"[\w.+-]+@[\w.-]+[.][A-Za-z]{2,}")
EXPORT = "tools/export.py"
ALLOWED = {"noreply@" + "anthropic.com"}

def git(*args):
    return subprocess.run(["git", *args], check=True, stdout=subprocess.PIPE).stdout

def load_private():
    path = Path(os.path.expanduser("~/.config/mstack-export/private.json"))
    try: data = json.loads(path.read_text())
    except FileNotFoundError: sys.exit(f"check_public: missing {path}; refusing to pass")
    except (OSError, ValueError) as exc: sys.exit(f"check_public: cannot read {path}: {exc}")
    if not isinstance(data, dict) or not data or not all(isinstance(k, str) and k for k in data):
        sys.exit(f"check_public: {path} is empty or not a nonempty literal map")
    return [k.casefold() for k in data]

def has_literal(text, literal_keys):
    return any(k in text.casefold() for k in literal_keys)

def leak_lines():
    """Line numbers of the LEAK definition statement in tools/export.py."""
    try:
        lines = (TOOLS / "export.py").read_text().splitlines()
    except OSError:
        return set()
    for i, line in enumerate(lines, 1):
        if line.startswith("LEAK = "):
            depth, out = 0, {i}
            for j in range(i, len(lines) + 1):
                depth += lines[j - 1].count("(") - lines[j - 1].count(")")
                out.add(j)
                if depth <= 0:
                    return out
    return set()

def bad_email(text):
    return any(not (e.endswith(".invalid") or e in ALLOWED)
               for e in (m.group(0).lower() for m in EMAIL.finditer(text)))

def check_files(commit, literals):
    errors, allowed = [], leak_lines()
    names = git("ls-tree", "-r", "-z", "--name-only", commit).decode("utf-8", "replace").split("\0")
    for name in filter(None, names):
        if has_literal(name, literals):
            errors.append(f"{name}:0")
        text = git("show", f"{commit}:{name}").decode("utf-8", errors="replace")
        for n, line in enumerate(text.splitlines(), 1):
            if has_literal(line, literals) or (
                    not (name == EXPORT and n in allowed) and LEAK.search(line)):
                errors.append(f"{name}:{n}")
    return errors

def check_commits(spec, literals):
    errors, fmt = [], "%x1e%H%x1f%an%x1f%ae%x1f%cn%x1f%ce%x1f%B"
    extra = ["--no-walk"] if len(spec) == 1 else []
    out = git("log", "--no-color", f"--format={fmt}", *extra, *spec).decode("utf-8", "replace")
    for rec in filter(None, out.split("\x1e")):
        parts = rec.split("\x1f")
        if len(parts) < 6: continue
        fields = (("author name", parts[1]), ("author email", parts[2]), ("committer name", parts[3]),
                  ("committer email", parts[4]), ("message", "\x1f".join(parts[5:])))
        for field, value in fields:
            if has_literal(value, literals) or bad_email(value):
                errors.append(f"commit {parts[0][:7]}: {field}")
    return errors

def main():
    args = sys.argv[1:]
    commit = args[0] if args else "HEAD"
    spec = [commit] if not args[1:] else [args[1], *args[2:]]
    literals = load_private()
    unique = list(dict.fromkeys(check_files(commit, literals) + check_commits(spec, literals)))
    if unique: print("\n".join(unique))
    sys.exit(1 if unique else 0)


if __name__ == "__main__":
    main()
