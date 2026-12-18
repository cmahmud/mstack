"""Copy the leaf-worker rules (~/.config/mstack/AGENTS.worker.md) into the marked block of ~/.vibe/AGENTS.md.

Vibe only ever runs as a leaf worker, so it gets the worker subset; orchestrators keep AGENTS.global.md.
Falls back to the full global file if AGENTS.worker.md is absent. Accepts either marker pair in ~/.vibe/AGENTS.md.
"""
import re
from pathlib import Path
H = Path.home()
worker = H / ".config/mstack/AGENTS.worker.md"
src_path = worker if worker.exists() else H / ".config/mstack/AGENTS.global.md"
src = src_path.read_text()
dst = H / ".vibe/AGENTS.md"
text = dst.read_text()
begin = f"<!-- BEGIN mstack {'worker' if src_path == worker else 'global'} (copy of ~/.config/mstack/{src_path.name}) -->\n"
end = f"<!-- END mstack {'worker' if src_path == worker else 'global'} -->\n"
pat = re.compile(r"<!-- BEGIN mstack (?:global|worker) \(copy of [^)]*\) -->\n.*?<!-- END mstack (?:global|worker) -->\n", re.S)
assert len(pat.findall(text)) == 1, "expected exactly one mstack block in ~/.vibe/AGENTS.md"
dst.write_text(pat.sub(lambda _: begin + src + end, text))
print("synced", src_path.name, "->", dst)
