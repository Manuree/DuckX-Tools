# AGENTS.md — Project Map for DuckX Tools

This file is the entry point for understanding this repo. It doesn't
duplicate details — it points to where they live.

## What this is

A Blender add-on (`DuckX Tools`) built as a **plug-and-play system**:
features are dropped into `operators/` as independent files and are
discovered/registered automatically. No central file has to be edited to
add or remove a feature.

**Read [ARCHITECTURE.md](ARCHITECTURE.md) first** for the full design
(load flow, what each core file does, how to add a new feature, the rules
`auto_load` relies on). This file only maps the repo; that file explains it.

## Where things live

| Area | File(s) | Notes |
|---|---|---|
| Add-on entry point | [`__init__.py`](__init__.py) | `bl_info` + delegates to `main.py`. Don't add logic here. |
| Orchestrator / main sidebar panel | [`main.py`](main.py) | The actual "center" of the add-on. See `ARCHITECTURE.md`. |
| Auto-discovery/registration engine | [`core/auto_load.py`](core/auto_load.py) | Scans `operators/`, registers classes in dependency order. |
| Panel/menu plug-in point | [`core/registry.py`](core/registry.py) | Sidebar sections + DuckXMenu sections/footers. Menu order: SETTING → Menu Order → `menu_order.json`. |
| Root scene properties | [`properties.py`](properties.py) | `tabs_menu` + merges `props` dicts contributed by `operators/*.py`. |
| **Feature files (plug-and-play)** | [`operators/`](operators/) | **Add new tools here.** One file = one feature (operator/panel/prop/...). See `operators/example_hello.py` for the pattern. |
| Icon system | [`icons/`](icons/) | Auto-loads every sub-folder under `icons/` as a named icon set (e.g. `icons/duckx/`). Use `icons(category, name)` in UI code. |
| Legacy reference only | [`_old/`](_old/) | Previous (pre-plug-and-play) implementation of every tool. **Not loaded by the add-on.** Use it as a reference when porting a tool into `operators/`, then it can eventually be deleted. |

## Dev workflow

Editor-agnostic — Windows: [`dev.ps1`](dev.ps1); Linux / Cloud Agents: [`dev.sh`](dev.sh):

| Task | How |
|---|---|
| Run Blender with the add-on linked | `.\dev.ps1` / `./dev.sh` → launches Blender with [`dev_run.py`](dev_run.py) |
| Headless check (enable only, exit) | `.\dev.ps1 check` / `./dev.sh check` |
| Hot-reload the add-on in a running Blender | `.\dev.ps1 reload` / `./dev.sh reload` → touches [`.reload_trigger`](.reload_trigger); `dev_run.py`'s watcher does a full module purge + re-enable |
| Blender executable path | Set env `DUCKX_BLENDER` (optional; `dev.ps1` has a Windows default; cloud install sets it) |
| Environment / dependencies | [`pyproject.toml`](pyproject.toml) + `uv.lock` (managed with `uv`); `.venv` has `fake-bpy-module` stubs for editor type-checking only, not a runtime dependency |

## Cursor Cloud specific instructions

Cloud agents run on Ubuntu VMs (not Windows). Setup is defined in
[`.cursor/environment.json`](.cursor/environment.json) +
[`.cursor/install.sh`](.cursor/install.sh), which installs Blender 5.2 and
puts `blender` on `PATH` (`DUCKX_BLENDER` also set).

| Task | Command |
|---|---|
| Headless enable-check (primary verification) | `bash ./dev.sh check` |
| Hot-reload flag (if Blender already running) | `bash ./dev.sh reload` |

Prefer `./dev.sh` over `.\dev.ps1` in cloud sessions. After changing operators
or core registration code, run `bash ./dev.sh check` and fix enable failures
before finishing. Do not assume a GPU or interactive Blender UI is available —
verify via headless enable + targeted Python/`bpy` scripts when needed.

Non-obvious gotchas:

- `download.blender.org` returns HTTP 403 for the Cloud Agent VM IP ranges,
  so `.cursor/install.sh` tries public mirrors (OCF / Clarkson) as a fallback.
  If Blender ever fails to download, add/adjust a mirror in the `BLENDER_URLS`
  list there rather than assuming the network is down (general egress works).
- Several DuckX tools (e.g. the Measure operators / `func_core.metric_tools`)
  copy their result to the clipboard via `xclip`, which forks a daemon that
  keeps the inherited stdout fd open. If you pipe a headless
  `blender --background --python ...` run through another command
  (`| grep`, `| tee`, ...) it will appear to hang forever waiting for EOF.
  Redirect Blender's output to a file instead (e.g.
  `blender --background --python x.py </dev/null > out.log 2>&1`) and grep the
  file afterward.

## Conventions

- Every registrable module (class-containing file) exposes `register()` /
  `unregister()` if it needs anything beyond class registration itself —
  see `ARCHITECTURE.md` → "How to Add a New Feature".
- Prefix custom identifiers with `duckx_tools` (operator `bl_idname`s) or
  `Duckx`/`DUCKX` (class names) to stay consistent with the existing code.
- When porting a tool from `_old/`, move it into `operators/` and adapt it
  to the plug-in contract (module-level `props` dict instead of manual
  `PropertyGroup` wiring where possible, `registry.register_panel_section`
  instead of the old `add_panel`/`add_expand_panel` calls) rather than
  copying it verbatim.
