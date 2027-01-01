#!/usr/bin/env python3
"""Hide grouped skills behind router skills."""
import argparse
import os
import re
import sys
import tempfile

GROUPS = {
    "gamedev": ["roblox-dev-skill", "roblox-gamedev", "roblox-gameplay", "roblox-plugin-dev", "roblox-thumbnails", "intelfy-vfx", "roblox-animations", "blender-3d", "game-studio"],
    "design": ["apple-design", "better-microcopy", "emil-design-eng", "gemini-frontend-design", "impeccable", "ui-research"],
    "research": ["social-scraping", "last30days", "rustscrapling", "people-research", "obsidian-vault"],
    "coding": ["cli-creator", "domain-modeling", "jupyter-notebook", "meditate", "playwright", "playwright-interactive", "ruminate", "security-best-practices", "security-ownership-map", "security-threat-model", "swiftui-pro", "swift-testing-pro"],
    "marketing": [],
}
FLAG = "disable-model-invocation"


def is_flag(line):
    return re.match(r"^" + FLAG + r"\s*:", line) is not None


def fm_info(text):
    i = text.find("\n")
    nl = "\r\n" if i > 0 and text[i - 1] == "\r" else "\n"
    lines = text.splitlines(keepends=True)
    bounds = None
    if lines and lines[0].rstrip("\r\n") == "---":
        for j in range(1, len(lines)):
            if lines[j].rstrip("\r\n") == "---":
                bounds = (1, j)
                break
    vals = [lines[k].split(":", 1)[1].split("#", 1)[0].strip() for k in range(*bounds) if is_flag(lines[k])] if bounds else []
    return lines, nl, bounds, vals


def skill_text(text, hide):
    lines, nl, bounds, _ = fm_info(text)
    if bounds is None:
        raise ValueError("SKILL.md has no frontmatter")
    hits = [i for i in range(*bounds) if is_flag(lines[i])]
    if hide:
        if hits:
            lines[hits[0]] = FLAG + ": true" + nl
        else:
            lines.insert(bounds[1], FLAG + ": true" + nl)
    for i in reversed(hits[1:] if hide else hits):
        del lines[i]
    return "".join(lines)


def policy_info(lines):
    for s, line in enumerate(lines):
        if re.match(r"^policy\s*:\s*(#.*)?$", line.rstrip("\r\n")):
            e = s + 1
            while e < len(lines) and (not lines[e].strip() or lines[e][0] in " \t"):
                e += 1
            pref = next((lines[i][:len(lines[i]) - len(lines[i].lstrip(" \t"))] for i in range(s + 1, e) if lines[i].strip() and not lines[i].strip().startswith("#")), "  ")
            i = next((i for i in range(s + 1, e) if lines[i].startswith(pref) and lines[i][len(pref):len(pref) + 1] not in ("", " ", "\t") and re.match(r"allow_implicit_invocation\s*:", lines[i][len(pref):])), None)
            return s, e, i, pref
    return None, None, None, "  "


def yaml_text(text, value):
    if text is None:
        return "policy:\n  allow_implicit_invocation: %s\n" % value
    lines, nl, _, _ = fm_info(text)
    s, e, i, pref = policy_info(lines)
    if s is None:
        return text + ("" if not text or text.endswith(("\n", "\r")) else nl) + "policy:%s  allow_implicit_invocation: %s%s" % (nl, value, nl)
    if i is not None:
        lines[i] = "%sallow_implicit_invocation: %s%s" % (pref, value, lines[i][len(lines[i].rstrip("\r\n")):])
    else:
        if e and not lines[e - 1].endswith(("\n", "\r")):
            lines[e - 1] += nl
        lines.insert(e, "%sallow_implicit_invocation: %s%s" % (pref, value, nl))
    return "".join(lines)


def read_file(root, path, missing_ok=False):
    real_root = os.path.realpath(root)
    try:
        inside = os.path.commonpath([real_root, os.path.realpath(path)]) == real_root
    except ValueError:
        inside = False
    if not inside:
        raise ValueError("refusing to follow symlink out of root: %s" % path)
    if not os.path.exists(path):
        if missing_ok:
            return None, None
        raise FileNotFoundError(path)
    st = os.stat(path)
    with open(path, "r", encoding="utf-8", newline="") as f:
        return f.read(), st.st_mode & 0o7777


def atomic_write(path, text, mode):
    parent = os.path.dirname(path)
    os.makedirs(parent, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".skill-groups-", dir=parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        os.chmod(tmp, mode if mode is not None else 0o644)
        os.replace(tmp, path)
    except BaseException:
        if os.path.lexists(tmp):
            os.unlink(tmp)
        raise


def read_flags(root, base):
    vals, yaml = [], False
    try:
        text, _ = read_file(root, os.path.join(base, "SKILL.md"))
        vals = fm_info(text)[3]
    except (OSError, ValueError):
        text = None
    try:
        y, _ = read_file(root, os.path.join(base, "agents", "openai.yaml"), True)
        if y is not None:
            lines, _, _, _ = fm_info(y)
            _, _, i, _ = policy_info(lines)
            yaml = i is not None and lines[i].split(":", 1)[1].split("#", 1)[0].strip().lower() == "false"
    except (OSError, ValueError):
        pass
    return text, vals, yaml


def missing_members(root):
    return sorted({name for members in GROUPS.values() for name in members if not os.path.isdir(os.path.join(root, name))})


def plan_skill(root, name, hide):
    base = os.path.join(root, name)
    spath = os.path.join(base, "SKILL.md")
    text, mode = read_file(root, spath)
    try:
        new = skill_text(text, hide)
    except ValueError as e:
        raise ValueError("%s: %s" % (name, e)) from e
    writes = [(spath, new, mode)] if new != text else []
    ypath = os.path.join(base, "agents", "openai.yaml")
    ytext, ymode = read_file(root, ypath, True)
    if hide or ytext is not None:
        newy = yaml_text(ytext, "false" if hide else "true")
        if newy != ytext:
            writes.append((ypath, newy, ymode))
    return writes


def plan_links(root, links):
    todo, errors = [], []
    for router in GROUPS:
        target = os.path.join(root, router)
        link = os.path.join(links, router)
        if not os.path.isdir(target):
            errors.append("router %s: missing folder %s" % (router, target))
        elif not os.path.lexists(link):
            todo.append((link, target))
        elif not (os.path.islink(link) and os.path.realpath(link) == os.path.realpath(target)):
            errors.append("link is not %s: %s" % (target, link))
    return todo, errors


def check(root, links):
    problems, counts = [], {}
    for members in GROUPS.values():
        for name in members:
            counts[name] = counts.get(name, 0) + 1
    problems += ["%s: grouped in %d groups" % (n, c) for n, c in counts.items() if c > 1]
    missing = missing_members(root)
    if missing:
        print("not installed: %s" % ", ".join(missing))
    for name in counts:
        if name in missing:
            continue
        _, vals, yaml = read_flags(root, os.path.join(root, name))
        if vals != ["true"] or not yaml:
            problems.append("%s: not hidden (SKILL.md=%s, openai.yaml=%s)" % (name, vals == ["true"], yaml))
    for router, members in GROUPS.items():
        rpath = os.path.join(root, router)
        text, vals, yaml = read_flags(root, rpath)
        link = os.path.join(links, router)
        if text is None:
            problems.append("router %s: missing/unreadable SKILL.md" % router)
        else:
            if "true" in vals or yaml:
                problems.append("router %s: hidden" % router)
            problems += ["router %s: SKILL.md does not mention %s" % (router, m) for m in members if m not in text]
        if not os.path.lexists(link):
            problems.append("router %s: missing link %s" % (router, link))
        elif not (os.path.islink(link) and os.path.realpath(link) == os.path.realpath(rpath)):
            problems.append("router %s: wrong link %s" % (router, link))
    if problems:
        print("\n".join(problems), file=sys.stderr)
        return 1
    print("OK: %d routers visible and linked, %d grouped skills hidden" % (len(GROUPS), len(counts) - len(missing)))
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", default="~/.agents/skills")
    p.add_argument("--claude-links", default="~/.claude/skills")
    m = p.add_mutually_exclusive_group(required=True)
    m.add_argument("--apply", action="store_true")
    m.add_argument("--show", nargs="+", metavar="NAME")
    m.add_argument("--check", action="store_true")
    a = p.parse_args(argv)
    root = os.path.abspath(os.path.expanduser(a.root))
    links = os.path.abspath(os.path.expanduser(a.claude_links))
    if a.check:
        return check(root, links)
    writes, todo = [], []
    try:
        if a.apply:
            missing = set(missing_members(root))
            for name in dict.fromkeys(n for ms in GROUPS.values() for n in ms):
                if name in missing:
                    continue
                writes += plan_skill(root, name, True)
            todo, errors = plan_links(root, links)
            if errors:
                raise ValueError("; ".join(errors))
        else:
            for name in dict.fromkeys(a.show):
                if not re.fullmatch(r"[A-Za-z0-9._-]+", name) or name in (".", ".."):
                    raise ValueError("invalid skill name: %s" % name)
                writes += plan_skill(root, name, False)
        for path, text, mode in writes:
            atomic_write(path, text, mode)
        for link, target in todo:
            os.makedirs(os.path.dirname(link), exist_ok=True)
            os.symlink(target, link)
    except (OSError, ValueError) as e:
        print("error: %s" % e, file=sys.stderr)
        return 1
    if a.apply:
        missing = missing_members(root)
        if missing:
            print("not installed: %s" % ", ".join(missing))
        print("applied: wrote %d files, created %d links" % (len(writes), len(todo)))
    else:
        print("shown: wrote %d files" % len(writes))
    return 0


if __name__ == "__main__":
    sys.exit(main())
