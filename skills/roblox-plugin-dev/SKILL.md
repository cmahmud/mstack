---
name: roblox-plugin-dev
description: Build, debug, reload and test Roblox Studio editor plugins, toolbar tools and dock widgets. Use for Studio authoring tools, not player HUDs or runtime gameplay.
disable-model-invocation: true
---

# Roblox Studio plugin development

Start from the project's plugin source and build method. For a new read-only tool, copy [Selection Report](assets/SelectionReport.server.luau) into a dedicated plugin project and change its identifiers. It reports current selection roots to Output. Never sync editor scripts into a game's runtime tree.

## Build and test locally

1. Define one editor action, the intended selection, the expected output and any mutations. Use an isolated unpublished place with a single Studio operator. Keep source in version control. Do not load downloaded plugins to inspect them.
2. Check the connected Studio instance and its actual MCP tools. Look for plugin guidance via `list_roblox_skills` and `get_roblox_skill` when advertised. Use only available operations. For manual testing, create a temporary Script in the isolated place, paste the source and use Save as Local Plugin. Remove the temporary script before Play. Confirm before overwriting an existing installation.
3. For built-ins use `list_plugin_actions`, match the label and pass the four returned IDs to `open_plugin`. For local tools use the toolbar or the authorized local widget's Enabled property. For a visible widget use `list_plugin_guis` then `capture_plugin_gui`. For toolbar-only tools verify Output or the resulting selection instead.
4. Exercise empty, single, multiple and unsupported selections. Default to in-session hot reload for trusted local plugins. Check Studio Settings → Studio → Directories → Reload plugins on file changed. Only enable it with owner approval. Build outside the watched folder, then replace only the owned test copy. Verify a distinct temporary label or Output marker, restore the original build and repeat without closing the place. Check for unload and rerun in the Studio log. Expect one response per click, no duplicate connections, no retained preview objects and no Output errors. If reload is unavailable, record the limitation and retest after reopening the isolated session. Report build, mock and live Studio evidence separately.
5. Record version, source, permissions, expected result, actual evidence, limitations and rollback in the project's plugin library. Restore the prior installation or remove only your test copy. Publishing, uploads and unrelated installation changes need explicit approval.

## Tools that edit a place

Preview the affected instances and validate selection before editing. Use ChangeHistoryService:TryBeginRecording and abort if it returns nil. On success finish with Commit. On error restore partial edits and finish with Cancel. Verify Undo and Redo on a disposable copy. Release event connections, widgets and transient previews on unload. No HTTP, script injection, external data or permanent changes unless needed and authorized.
