"""Machine-wide lease so only one agent renders in Blender at a time.

State is $RENDER_SLOT_FILE or ~/.local/state/mstack/render-slot.json.
Every read-modify-write holds an flock on a sibling .lock file; writes use
a temp file plus os.replace. Missing, corrupt or expired state is free.
"""
import argparse, fcntl, json, os, sys, time
from contextlib import contextmanager
from pathlib import Path

DEFAULT_FILE = Path.home() / ".local/state/mstack/render-slot.json"

def state_path():
	return Path(os.environ.get("RENDER_SLOT_FILE") or DEFAULT_FILE)

@contextmanager
def locked(path):
	path.parent.mkdir(parents=True, exist_ok=True)
	with open(path.with_name(path.name + ".lock"), "a+") as handle:
		fcntl.flock(handle, fcntl.LOCK_EX)
		try:
			yield
		finally:
			fcntl.flock(handle, fcntl.LOCK_UN)

def read_holder(path):
	try:
		data = json.loads(path.read_text())
		if isinstance(data, dict) and isinstance(data.get("id"), str) and isinstance(data.get("expires"), (int, float)):
			return data
	except (OSError, ValueError):
		pass
	return None

def acquire(wait, ttl):
	path = state_path()
	deadline = time.time() + wait
	while True:
		with locked(path):
			now = time.time()
			if not (holder := read_holder(path)) or holder["expires"] <= now:
				ident = os.urandom(4).hex()
				temp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
				temp.write_text(json.dumps({"id": ident, "expires": now + ttl}))
				os.replace(temp, path)
				print(ident)
				return 0
		remaining = deadline - time.time()
		if remaining <= 0:
			print("render slot is busy", file=sys.stderr)
			return 75
		time.sleep(min(2, remaining))

def release(ident):
	path = state_path()
	with locked(path):
		if (holder := read_holder(path)) and holder["id"] == ident:
			path.unlink(missing_ok=True)
			print("released render slot")
		else:
			print("render slot not held by that id; nothing released")
	return 0

def status():
	path = state_path()
	with locked(path):
		holder = read_holder(path)
	left = (holder["expires"] - time.time()) if holder else 0
	print(f"held, {int(left + 0.999)}s left" if left > 0 else "free")
	return 0

def main():
	parser = argparse.ArgumentParser(description="Single-renderer lease for Blender.")
	sub = parser.add_subparsers(dest="command", required=True)
	a = sub.add_parser("acquire"); a.add_argument("--wait", type=float, default=90); a.add_argument("--ttl", type=float, default=900)
	r = sub.add_parser("release"); r.add_argument("id")
	sub.add_parser("status")
	args = parser.parse_args()
	if args.command == "acquire":
		return acquire(args.wait, args.ttl)
	if args.command == "release":
		return release(args.id)
	return status()

if __name__ == "__main__":
	sys.exit(main())
