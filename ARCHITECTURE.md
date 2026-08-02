# DuckX Tools — Plug-and-Play, Modular, Clean, Optimize and Simple to plug Architecture

This document describes the addon's architecture after being redesigned into a
**plug-and-play system**: drop/remove feature files inside `operators/` and
**no other file ever needs to be edited** (`main.py`, `properties.py`,
`__init__.py` stay untouched).

## Overview

```
DuckX-Tools/
  __init__.py            # bl_info only, delegates register()/unregister() to main.py
  main.py                # orchestrator: calls auto_load + hosts the main sidebar panel/menu
  properties.py           # root PropertyGroup (tabs_menu) + merges props contributed by plug-ins
  icons/                  # icon system (already auto-loads every subfolder, unrelated to this system)
  core/
    __init__.py
    auto_load.py          # engine that scans/imports/registers classes automatically (the core of the system)
    registry.py            # plug-in point for injecting UI into the main panel (add_panel / add_expand_panel style)
  operators/               # PLUG-AND-PLAY FOLDER — drop a .py file here and you're done
    __init__.py
    example_hello.py       # example file: operator + prop + panel section
    func_core/              # (convention) shared helper functions reused across feature files
```

## How It Works (load flow)

```mermaid
sequenceDiagram
    participant Blender
    participant Init as __init__.py
    participant Main as main.py
    participant Auto as core/auto_load.py
    participant Ops as operators/*.py
    participant Props as properties.py
    participant Reg as core/registry.py

    Blender->>Init: import addon
    Init->>Main: from . import main
    Main->>Auto: auto_load.init()
    Auto->>Ops: pkgutil.walk_packages + import every file
    Ops-->>Auto: discovered classes + discovered props dicts

    Blender->>Init: register()
    Init->>Main: main.register()
    Main->>Auto: auto_load.register_classes()
    Auto->>Auto: sort classes by dependency, then register_class one by one
    Main->>Props: properties.register()
    Props->>Auto: get_contributed_props()
    Props->>Props: merge into Duckx_Properties, then register the class
    Main->>Main: register the shell (MainPanel, DuckXMenu, ExpandPanel operator)
    Main->>Auto: auto_load.register_modules()
    Auto->>Ops: call module.register() (if defined), e.g. panel/menu sections
```

## What Each Core File Does

### `core/auto_load.py` — the discovery/registration engine

- `init()` — recursively walks the `operators/` package (including
  sub-packages) with `pkgutil.walk_packages` and imports every file it finds.
- Collects every class in each file that subclasses one of:
  `Operator`, `Panel`, `Menu`, `UIList`, `PropertyGroup`, `AddonPreferences`,
  `Header`, `GizmoGroup`, `Gizmo` (only classes actually *defined* in that
  file, not ones merely imported into it).
- **Orders registration to be dependency-safe**: if a `PropertyGroup` is
  referenced by another class via `PointerProperty(type=X)` /
  `CollectionProperty(type=X)`, it is always registered first (topological
  sort derived from `__annotations__`).
- Collects each file's `props = {...}` dict, if declared (see "Adding a
  property" below).
- `register_classes()` / `unregister_classes()` — register/unregister every
  discovered class in dependency order.
- `register_modules()` / `unregister_modules()` — call each file's
  `register()` / `unregister()` (if defined).

`main.py` calls these in two phases: **classes first**, then (after
`properties` + shell) **module callbacks**. That way a plug-in's
`props = {"tabs": CollectionProperty(type=Duckx_Tab)}` can reference a
`PropertyGroup` defined in the same file — those classes are already
registered when `Duckx_Properties` is built. Order matters for the
callbacks too: they run only after every class (and the shell) exists,
so a file can safely do `Scene.my_group = PointerProperty(type=MyGroup)`
or `registry.register_menu_section(...)`.

### `core/registry.py` — plug-in point for the main sidebar + DuckXMenu

Blender has no built-in mechanism for letting arbitrary files inject content
into a single custom `Panel.draw()` / `Menu.draw()`. This module provides
a small registry for exactly that (ported from the idea in `_old/ui.py`):

```python
registry.register_panel_section(label, draw_func, tab="MESH", expandable=False, order=0, always=False)
registry.unregister_panel_section(label)
```

- `draw_func(self, context, layout, props)` is called while drawing the main
  panel, if the currently selected tab matches `tab`.
- `expandable=True` wraps the section in a collapsible box (collapsed by
  default), using the shared `DUCKX_OT_ExpandPanel` operator.
- `always=True` draws the section **above the tab strip, on every tab**
  (`tab` is ignored in that case) instead of under one specific tab. Use
  this sparingly — it's meant for things that must stay visible no matter
  which tab is selected (e.g. the UV Map Manager in `operators/uv.py`).
  `main.py` draws these via `registry.iter_always_sections()` before the
  tab-strip row; everything else goes through `registry.iter_sections(tab)`
  as before.

DuckXMenu contributions use the same module:

- `register_menu_section(id, label, draw_fn, default_order=0)` —
  one reorderable DuckXMenu entry (usually a single operator or
  submenu). Draw order is **custom index** (from `menu_order.json`)
  then **uncustomized** ids sorted by `default_order`. Settings UI:
  `operators/menu_order.py`.
- `register_menu_footer(draw_fn)` — always last (Console).

Any other kind of UI injection **does not need a custom registry**, since
Blender already provides a mechanism for it:

| Goal | How |
|---|---|
| A standalone Panel/Menu/UIList | Just define the class in `operators/xxx.py` with its own `bl_idname` — `auto_load` registers it automatically |
| Add an entry to an existing Blender menu (e.g. a right-click context menu) | Call `bpy.types.SOME_MT_menu.append(fn)` in the file's own `register()`, and `.remove(fn)` in `unregister()` |
| DuckXMenu reorderable block | `registry.register_menu_section(id, label, draw_fn, default_order=...)` in `register()` — drawn by `DuckXMenu` in custom-index then default order; user order is edited in SETTING → Menu Order and saved to `menu_order.json` |
| DuckXMenu item that must stay at the **bottom** | `registry.register_menu_footer(draw_fn)` in the feature's `register()` — always drawn after reorderable sections (e.g. Console) |
| Keymap / handler / timer | Implement it in the file's own `register()` / `unregister()` — `auto_load` guarantees every class is already registered by then |

### `properties.py`

Holds the root `Duckx_Properties(PropertyGroup)`, which currently only has
`tabs_menu` (7 tabs: MESH / UV / INS / UTIL / VIEW / FILE_RENDER / SETTING).
Before registering the class, it always calls `auto_load.get_contributed_props()`
and merges the result into `__annotations__`. This is the mechanism that lets
a plug-in add a field to `context.scene.duckx_tools` without ever touching
this file.

### `main.py`

The actual center of the addon:

1. Calls `auto_load.init()` as soon as the module is imported (even before
   `register()` runs), so that `properties.py` has props to merge and
   `auto_load` already has its class list ready.
2. Defines the fixed shell UI (not a plug-in): `VIEW3D_PT_Duckx_MainPanel`
   (the main panel with the logo header, a loop over
   `registry.iter_always_sections()` drawn above the tab strip, the tab
   strip itself, and a loop over `registry.iter_sections(tab)` for the
   currently selected tab) and `DuckXMenu` (draws
   `registry.iter_menu_sections()` then `iter_menu_footers()`).
3. `register()` / `unregister()` orchestrate the order:
   `icons` → `auto_load.register_classes` → `properties` → shell →
   `auto_load.register_modules` (unregister reverses that: modules first,
   then shell, then `properties`, then classes). Classes before
   `properties` lets contributed `CollectionProperty(type=...)` point at
   PropertyGroups defined under `operators/`. Shell before module
   callbacks lets features register menu/panel sections safely.

### `__init__.py`

Reduced to just `bl_info` plus delegation to `main.register()` /
`main.unregister()`. This is the entry point Blender actually calls
(Blender requires `register`/`unregister` to live in the root package's
`__init__.py`), but all the real logic lives in `main.py`.

## How to Add a New Feature (without editing anything else)

Create a new `.py` file under `operators/` (sub-folders are fine too, e.g.
`operators/uv/foo.py`) and include whatever you need:

| Goal | What to do in your own file |
|---|---|
| **Operator** | Just define a class subclassing `bpy.types.Operator` |
| **Standalone Panel/Menu/UIList** | Define the class normally with its own `bl_idname` |
| **New property on `context.scene.duckx_tools`** | Declare a module-level dict `props = {"name": BoolProperty(...), ...}` |
| **A UI section in a tab of the main panel (🦆)** | Call `registry.register_panel_section(...)` in your `register()`, and `unregister_panel_section(...)` in `unregister()`. Pass `always=True` instead of `tab=...` if it should show on every tab (above the tab strip) |
| **Your own PropertyGroup (more complex than a single prop)** | Define the `PropertyGroup` class in your file, then either (a) contribute it onto `duckx_tools` via `props = {"tabs": CollectionProperty(type=MyTab), ...}` — works because `auto_load.register_classes()` runs before `properties.register()` — or (b) attach a separate PointerProperty yourself in `register()`, e.g. `bpy.types.Scene.my_group = PointerProperty(type=MyGroup)` |
| **Addon preferences** | Define a class subclassing `AddonPreferences` with `bl_idname = __package__.rsplit(".", 1)[0]` (since your file lives in `operators.<name>`, but `bl_idname` must match the *root* addon package) — `auto_load` registers it like any other class. See `operators/preferences.py` |
| **Keymap / handler / timer / adding to an existing Blender menu** | Write it in your file's own `register()` / `unregister()` as usual |

Full example (the actual file lives at `operators/example_hello.py`):

```python
import bpy
from bpy.props import BoolProperty
from ..core import registry

class DUCKX_OT_hello_world(bpy.types.Operator):
    bl_idname = "duckx_tools.hello_world"
    bl_label = "Say Hello"

    def execute(self, context):
        self.report({'INFO'}, "Hello from a plug-in operator!")
        return {'FINISHED'}

# Automatically added to context.scene.duckx_tools
props = {
    "hello_enabled": BoolProperty(name="Enable Hello", default=True),
}

def draw_section(self, context, layout, props):
    layout.prop(props, "hello_enabled")
    if props.hello_enabled:
        layout.operator(DUCKX_OT_hello_world.bl_idname, icon='FUND')

def register():
    registry.register_panel_section("Hello Example", draw_section, tab="MESH")

def unregister():
    registry.unregister_panel_section("Hello Example")
```

**Removing a feature:** just delete the file and reload the addon — every
operator/panel/prop/section it added disappears cleanly.

## Sharing Reusable Helper Functions — `operators/func_core/`

Not every file under `operators/` needs to define a Blender class. Plain
Python modules (just functions, no `Operator`/`Panel`/etc.) are also
imported by `auto_load.init()` as it walks the package, but since they
define no registrable classes, nothing gets registered from them — they are
simply loaded once and become normal importable modules for other feature
files to share code from. This makes a `func_core/` sub-package a safe,
zero-config place for logic that's reused by more than one feature.

`_old/operators/func_core/` already contains a good breakdown of what tends
to be reusable, and is a useful reference when porting a tool over:

| File (in `_old/`) | Contains | Ported? |
|---|---|---|
| `utils_tools.py` | Selection helpers, 3D cursor save/restore, misc UI helpers (`message_box`, `refresh_panel`, `clipboard`, ...) | Yes -> `operators/func_core/utils_tools.py` (index select unified; dead imports dropped; `refresh_panel` / clipboard cleaned) |
| `collection_tools.py` | Collection lookup/selection/visibility helpers | Yes -> `operators/func_core/collection_tools.py` |
| `json_tools.py` | `read_json` / `write_json` for addon-local settings files | Yes -> `operators/func_core/json_tools.py` |
| `metric_tools.py` | Distance/measurement calculations | Yes -> `operators/func_core/metric_tools.py` (unit conversion table; `edge_length`/`distance_calculator` take/use context correctly) |
| `uv_tools.py` | UV island math (move/rotate islands, raw UV selections) | Yes -> `operators/func_core/uv_tools.py` |
| `uv_rotation_tools.py` | UV flipping (`flip_uv`) -- despite the old filename, no rotation logic lives here | Yes -> `operators/func_core/uv_flip_tools.py` (renamed for clarity; used by `operators/flip.py`) |
| `uv_texel_tools.py` | Texel density compute/scale | Yes -> `operators/func_core/uv_texel_tools.py` (ported as-is; no caller yet) |
| `draw_handler.py` | GPU viewport overlay draw-handler management | Yes -> `operators/func_core/draw_handler.py` (shader now built lazily on first draw, not at import time, so headless/background mode doesn't break) |
| `run_script.py` | Running Text Editor datablocks as scripts | Yes -> `operators/func_core/run_script.py` |

When porting one of these over, put it at `operators/func_core/<name>.py`
and import it explicitly from the feature file(s) that need it:

```python
# operators/my_tool.py
from .func_core import utils_tools

class DUCKX_OT_my_tool(bpy.types.Operator):
    ...
    def execute(self, context):
        utils_tools.select_object_by_name("Cube")
        ...
```

Note one difference from `_old/operators/func_core/__init__.py`: the old
version dynamically imported every file in the folder and flattened *all*
of their functions into the `func_core` namespace via `globals()[name] =
obj` + `from .func_core import *`. That trick is no longer needed — the new
`auto_load` already imports every file for you, so a plain, empty (or
explicitly re-exporting) `func_core/__init__.py` is enough. Prefer explicit
imports (`from .func_core import utils_tools`, then `utils_tools.foo()`)
over wildcard imports, so it stays obvious which file a helper came from.

## Rules `auto_load` Relies On

- A file is only scanned automatically if it lives under `operators/` (or a
  sub-package of it).
- Classes merely imported from elsewhere (e.g. `from bpy.types import
  Operator`) are never picked up — only classes actually *defined* in that
  file (`cls.__module__ == module.__name__`).
- The contributed-props dict must be named exactly `props` at module level
  to be merged into `Duckx_Properties`.
- If two plug-ins declare a prop with the same name, a warning is printed to
  the console and the later one silently overrides the earlier one.
- Nested `PropertyGroup`s referenced via `PointerProperty` /
  `CollectionProperty` are registered in dependency order. On Blender 4+/5
  those annotations are `_PropertyDeferred` objects; `auto_load` reads
  `.keywords["type"]` (legacy `(kind, kwargs)` tuples still work too).
- `core/` is not a plug-in folder — anything defined there (e.g.
  `DUCKX_OT_ExpandPanel`) must be registered explicitly in `main.py`, since
  it's part of the fixed "shell", not something expected to change often.

## Ported Feature Files (incremental)

| Feature | File | Notes |
|---|---|---|
| UV tools | `operators/uv.py` + prefs | UV Map Manager (`always`), Invert Seam, UV Control; pie: UV Control (3D) / ±90° (Image Editor) |
| Preferences | `operators/preferences.py` | Overlay colors etc. |
| UI toolkit demo | `operators/example_hello.py` | Disposable demo |
| Orientation | `operators/orientation.py` | MESH tab + pie (Global / Select / Edge Pivot Align) |
| Align | `operators/align.py` | MESH expandable |
| Flip | `operators/flip.py` | MESH expandable; uses `uv_flip_tools` + `orienglobal` |
| Transfer | `operators/transfer.py` | MESH tab |
| Metric | `operators/metric.py` | DuckXMenu Measure submenu (Edge Length / Distance) |
| Menu order | `operators/menu_order.py` | SETTING → Menu Order; persists to `menu_order.json` |
| Mesh selection | `operators/mesh_selection.py` | MESH expandable; owns `select_type` / `select_index_number` |
| Groups | `operators/group.py` | Own sidebar panel; `tabs` / `tab_index` on `scene.duckx_tools` |
| Settings | `operators/settings.py` | SETTING tab (Object Management, Panel Setting, Overlay, branding); owns `uvmaps` / `custom_props` / `filter_props` / `groups_panel` / `decals_panel`; custom-props always section |
| Keymap | `operators/keymap.py` + prefs | SETTING tab; DuckXMenu shortcut always on 3D View + UV Editor; conflict list always visible; stored in `DuckXPrefs` |
| Utilities | `operators/utilities.py` | Correct Face (`always`, above tabs) + MESH (Add Empty / Edit Helpers / Boundary) + UTIL (Run Script / Console expandable); pie entries for Scale Zero, Boundary, Delete Loose, Remove Loop Ring, Couple Merge, Console. Overlay prefs use `overlay_boundary_tools` / `overlay_correct_face_att` |

Still in `_old/` (not yet ported): objects, shape, export, merge, decals.
