# Roblox toolchain smoke test

Use Python 3.11+, Bash, shasum, Rokit and the exact versions in [rokit.toml](rokit.toml). Make the commands available on PATH or in this folder's bin directory. The checker uses an isolated HOME, so use standalone executables if your shims rely on a user cache.

From this directory fetch the matching upstream type definitions once. The checker verifies their SHA-256 before use.

```sh
curl -fsSL https://raw.githubusercontent.com/JohnnyMorganz/luau-lsp/0382dc76ca9b73df3c8e7c9cd85a8dd493cbd0ae/scripts/globalTypes.None.d.luau -o roblox.d.luau
bash check.sh
```

The fixture builds an isolated place, checks the Rojo sourcemap with Roblox types, and exercises valid and deliberately invalid inputs. Run real gameplay, input, replication and rendering checks separately in Studio. No personal vault or game files are needed.
