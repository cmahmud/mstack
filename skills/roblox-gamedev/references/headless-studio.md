# Headless Studio (Early Access)

Source: Roblox staff post https://devforum.roblox.com/t/5038555 (copied 2026-12-22). It is an early preview: re-read the post if a command fails or the build is newer.

## Our rules (these win over the official text below)
1. **Access gate:** use only after the owner is accepted, has joined under Early Access Programs, and Studio is on build `0.752.400` (revision `7521754`) or later. Otherwise use normal Studio MCP. Never switch Studio channels to get around this.
2. **Copies only:** there is no undo and `close_place` saves the file. Copy the `.rbxl` first, open the copy by full path, and confirm the original's hash is unchanged at the end.
3. **Team Create or live places** (`-placeId`): only with explicit owner approval for that place. Edits save to the server.
4. **One agent per place,** one place per process. Pass `studio_id` in every call.
5. **Finish cleanly:** stop recording, stop playtest, `save_place`, `close_place`. Never kill a process that has unsaved edits.
6. **Not a full test:** the screen is fixed at 1920x1080 with no device emulator, so check phone layouts, touch and purchase prompts in normal Studio.
7. **Approvals still apply:** no publishing, uploads or write calls through `open_cloud_invoke` without the owner's OK. Do not call `submit_feedback` without approval; it sends data to Roblox.

## Official instructions

Headless Studio is Roblox Studio running without a window. You launch it from a terminal with `--headless` and drive
it through Studio's MCP server (`StudioMCP`). One headless Studio process works on one place.

Requires Studio from the `ZHeadlessDaemon` channel, build `0.752.400` (revision `7521754`) or later, on Mac or Windows.

## Before you start

- The user must be signed in to Roblox Studio on this machine. If they are not, ask them to open Studio normally and
 sign in. You cannot sign in for them.
- Studio and `StudioMCP` must run on the same machine under the same user.

## Paths

| | Studio | MCP server |
|---|---|---|
| Mac | `/Applications/RobloxStudio.app/Contents/MacOS/RobloxStudio` | `/Applications/RobloxStudio.app/Contents/MacOS/StudioMCP` |
| Windows | `%LOCALAPPDATA%\Roblox\Versions\<version>\RobloxStudioBeta.exe` | `StudioMCP.exe` in the same folder |

On Windows the version folder changes with every update. Find the newest one:

```powershell
$STUDIO = (Get-ChildItem "$env:LOCALAPPDATA\Roblox\Versions\*\RobloxStudioBeta.exe" |
 Sort-Object LastWriteTime -Descending | Select-Object -First 1).FullName
$STUDIO_MCP = Join-Path (Split-Path $STUDIO) 'StudioMCP.exe'
```

## Connect the MCP server

Add a stdio MCP server whose command is the `StudioMCP` path with the argument `--stdio`.

```json
{
 "mcpServers": {
   "roblox-studio": {
     "command": "/Applications/RobloxStudio.app/Contents/MacOS/StudioMCP",
     "args": ["--stdio"]
   }
 }
}
```

Claude Code: `claude mcp add roblox-studio -- /Applications/RobloxStudio.app/Contents/MacOS/StudioMCP --stdio`

## Launch

Launch in the background and send the output to a file. Pass exactly these arguments and nothing else.

**Local place file.** Work on a copy: closing the session saves the file. Use a full path and check the file exists
(a missing file opens an empty place without an error).

```bash
STUDIO="/Applications/RobloxStudio.app/Contents/MacOS/RobloxStudio"
"$STUDIO" -localPlaceFile /full/path/MyGame.rbxl --headless > /full/path/studio-log.txt 2>&1 &
```

```powershell
Start-Process $STUDIO -ArgumentList '-localPlaceFile', 'C:\full\path\MyGame.rbxl', '--headless' `
 -RedirectStandardOutput C:\full\path\studio-log.txt -RedirectStandardError C:\full\path\studio-err.txt
```

**Team Create place.** Pass the place id. The signed-in account must have edit access. Changes are saved by the Team
Create server.

```bash
"$STUDIO" -placeId 1234567890 --headless > /full/path/studio-log.txt 2>&1 &
```

**No place.** Launch with `--headless` alone to pick a place after launch.

```bash
"$STUDIO" --headless > /full/path/studio-log.txt 2>&1 &
```

- This Studio is listed with `headless: true` and the state `Place is not open`. Pass its `id` to `list_place` and
 `open_place`.
- `list_place` lists local files and the places the signed-in account can edit. `open_place` opens one by
 `file_path` or `place_id`. Templates cannot be opened.
- `open_place` returns a new `studio_id`. Use that one for every other tool.
- One place at a time: call `close_place` on the open place before opening another.
- `close_place` closes the place, not this Studio. When you are done, stop the process yourself.

## Work in the session

1. Call `list_roblox_studios` until your Studio appears with `headless: true` and `mode: Edit`. It appears once the
  place has opened; a large place takes longer, so keep calling. Identify it by `file` (local file) or `placeId`
  (Team Create). Use its `id` as `studio_id` in every other call. An entry whose mode is `Unavailable` has no place
  open.
2. Read and edit with `execute_luau` (`datamodel_type: "Edit"`), `script_read`, `script_grep`, `multi_edit`,
  `search_game_tree` and `inspect_instance`. The generation tools (`generate_mesh`, `generate_texture`, `generate_procedural_model`, `generate_animation` and the others) should work as they do in
  desktop Studio.
3. Call Open Cloud APIs with `open_cloud_invoke`. It follows the permissions configured for the experience; check
  them with `get_permissions`. The place must be on Roblox, not a local file.
4. Save with `save_place`. It answers `Saved`, or `NotNeeded` when nothing changed.
5. Playtest with `start_stop_play` (`is_start: true`). During a playtest:
  - `execute_luau` with `datamodel_type: "Server"` or `"Client"` runs code in the running game.
  - `user_mouse_input` and `user_keyboard_input` with `datamodel_type: "Client"` send clicks and keys.
  - `screen_capture` returns a 1920 x 1080 picture.
  - `video_capture` with `is_start: true`, then `is_start: false`, returns the path of an mp4.
6. Stop the playtest with `start_stop_play` (`is_start: false`). Changes made inside the playtest are discarded.
7. Finish with `save_place`, then `close_place`. The Studio process then exits by itself.

## Rules

- One place per Studio process. For a second place, launch a second headless Studio.
- Always finish with `close_place`. Do not kill the process: unsaved edits are lost.
- There is no undo: `ChangeHistoryService` is disabled. Keep a copy of the original file and save often.
- Make edits in Edit mode. `save_place` during a playtest saves the Edit place, not the running game.
- If the game opens on a menu or does not spawn a character, the playtest waits there. Take a screenshot, then click
 through with `user_mouse_input`.
- Stop a recording before taking a screenshot and before stopping the playtest.
- Copy a finished mp4 somewhere else straight away. Recordings are temporary.

## Limits

| Limit | What to do |
|---|---|
| The screen is always 1920 x 1080; the device emulator is not available | Design tests for that size |
| A recording stops at 30 seconds (`status: partial`) | Keep each recording under 30 seconds |
| Video can only be recorded during a playtest | Start the playtest first |
| A change that only sets attributes is not saved (`save_place` answers `NotNeeded`) | Change something else in the same session, then save |
| Purchase prompts cannot be clicked by an agent | Call your receipt handler directly |
| `HttpService:GetSecret` and `StudioTestService` are not available | Test that code in desktop Studio |
| Reopening a Team Create place within a few seconds of closing it can load the previous version | Wait 30 seconds before reopening |

## Troubleshooting

| What you see | Fix |
|---|---|
| Studio exits at launch with "no user is signed in" | Ask the user to open Studio normally and sign in, then launch again |
| Your Studio is not in `list_roblox_studios` | The place may still be opening: call it again. If it never appears, check the process is running and read the log |
| The place is empty | The file path was wrong. Fix it and launch again |
| `couldn't open place ... open in another Studio` | Close the other Studio, or use a different copy of the file |
| A tool call never answers | The Studio process ended. Launch again |
| A Client call hangs during a playtest | The game is on a menu or has no character. Screenshot, then click through |
