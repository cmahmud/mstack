"""Adapt only the pinned upstream Playwright Interactive skill."""
import hashlib
import re
import sys
from pathlib import Path

path = Path(sys.argv[1])
s = path.read_text()
if hashlib.sha256(path.read_bytes()).hexdigest() != "f6c1155d923e6ae3ccc12abfef2266f119f8e9546df2ddeee1f5eb369845a0a1":
    if "mstack/playwright-interactive/bootstrap.cjs" not in s:
        print("Preserving custom Playwright Interactive skill", file=sys.stderr)
    sys.exit(0)

s = s[:s.index("## Preconditions")] + """## Preconditions

Use the persistent `node_repl` tool's `js` calls. Keep host permissions and sandbox settings intact.
Use `js_reset` only for recovery. Prefer the Playwright CLI skill when Node REPL is unavailable.
The installer supplies isolated Playwright and Chromium. Electron needs a local Electron project.
Run the bootstrap once and retain its handles. Close browsers after testing.

""" + s[s.index("## Core Workflow"):]
start = s.index("try {", s.index("## Bootstrap"))
s = s[:start] + """var makeRequire = (await import("node:module")).createRequire;
var pwRequire = makeRequire(nodeRepl.homeDir + "/.local/share/mstack/playwright-interactive/bootstrap.cjs");
({ chromium, _electron: electronLauncher } = pwRequire("playwright"));
nodeRepl.write("Playwright loaded");
""" + s[s.index("```", start):]
s = s.replace("js_repl_reset", "js_reset").replace("js_repl", "node_repl")
s = s.replace("codex.emitImage", "nodeRepl.emitImage")
s = re.sub(r'nodeRepl.emitImage\(\{\s*bytes(?:: (.*?))?,\s*mimeType: "image/jpeg",\s*detail: "original",\s*\}\)',
           lambda m: "nodeRepl.emitImage(" + (m[1] or "bytes") + ")", s)
s = re.sub(r"^- .*Cannot find module 'playwright'.*$", "- Missing Playwright dependency: rerun the mstack installer.", s, flags=re.M)
s = re.sub(r"^- Browser launch or network operations fail immediately:.*$", "- Check Chromium installation and host permissions before retrying.", s, flags=re.M)
s = s.replace("headless: false", "headless: true")
assert not any(x in s for x in ("js_repl", "danger-full-access", "codex.emitImage", "nodeRepl.emitImage({"))
path.write_text(s)
