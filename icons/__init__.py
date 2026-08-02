"""Central icon registry for DuckX Tools.

Every sub-folder inside ``icons/`` (e.g. ``icons/duckx/``) is loaded as its
own custom icon set on :func:`register`. Icons are then looked up through the
single :func:`icons` function, which works for both custom image icons and
built-in Blender icons:

    icons("duckx", "duckx_icon.png")   -> {"icon_value": <id>}
    icons("blender", "CONSOLE")        -> {"icon": "CONSOLE"}

The returned dict is meant to be spread directly into any layout call that
accepts ``icon``/``icon_value``, e.g.::

    layout.label(text="Hello", **icons("duckx", "duckx_icon.png"))
    layout.operator("wm.open_mainfile", **icons("blender", "FILE_FOLDER"))

If the category or icon name does not exist (missing file, typo, icon set
not loaded, ...) the function never raises. It falls back to
``icons("blender", "CONSOLE")`` and prints a warning, so a bad icon name
never breaks the UI.
"""

import os
import bpy
import bpy.utils.previews as previews

_ICONS_DIR = os.path.dirname(os.path.abspath(__file__))
_IMAGE_EXTENSIONS = (".png", ".jpg", ".jpeg")

_FALLBACK_CATEGORY = "blender"
_FALLBACK_NAME = "CONSOLE"
_FALLBACK = {"icon": _FALLBACK_NAME}

# Kept on the module so a script-reload does not orphan the loaded textures.
_preview_collections = globals().get("_preview_collections", {})
_blender_icon_names = None


def _get_blender_icon_names():
    """Lazily build the set of every valid built-in Blender icon identifier."""
    global _blender_icon_names
    if _blender_icon_names is None:
        _blender_icon_names = set(
            bpy.types.UILayout.bl_rna.functions["prop"].parameters["icon"].enum_items.keys()
        )
    return _blender_icon_names


def _normalize_name(name: str) -> str:
    """Allow both 'duckx_icon' and 'duckx_icon.png' to resolve to the same key."""
    root, ext = os.path.splitext(name)
    return root if ext.lower() in _IMAGE_EXTENSIONS else name


def icons(category: str, name: str) -> dict:
    """Resolve an icon and return kwargs ready to spread into a layout call.

    Args:
        category: "blender" for a built-in icon, otherwise the name of a
            custom icon set (a sub-folder under ``icons/``, e.g. "duckx").
        name: The icon identifier (e.g. "CONSOLE") or file name
            (e.g. "duckx_icon.png", extension optional).

    Returns:
        ``{"icon": "SOME_ICON"}`` or ``{"icon_value": <id>}``.
        Falls back to ``{"icon": "CONSOLE"}`` on any error, so a missing
        icon set, a missing file, or a typo never raises mid-draw.
    """
    try:
        if category == _FALLBACK_CATEGORY:
            if name in _get_blender_icon_names():
                return {"icon": name}
            print(f"DuckX Tools: blender icon '{name}' not found, using fallback icon")
            return dict(_FALLBACK)

        pcoll = _preview_collections.get(category)
        if pcoll is None:
            print(f"DuckX Tools: icon set '{category}' not found, using fallback icon")
            return dict(_FALLBACK)

        key = _normalize_name(name)
        preview = pcoll.get(key)
        if preview is None or preview.icon_id == 0:
            print(f"DuckX Tools: icon '{category}/{name}' not found, using fallback icon")
            return dict(_FALLBACK)

        return {"icon_value": preview.icon_id}

    except Exception as e:
        print(f"DuckX Tools: icons('{category}', '{name}') failed ({e}), using fallback icon")
        return dict(_FALLBACK)


def register():
    unregister()

    for entry in os.scandir(_ICONS_DIR):
        if not entry.is_dir() or entry.name.startswith((".", "_")):
            continue

        pcoll = previews.new()
        try:
            for file in os.scandir(entry.path):
                if file.is_file() and file.name.lower().endswith(_IMAGE_EXTENSIONS):
                    pcoll.load(os.path.splitext(file.name)[0], file.path, "IMAGE")
            _preview_collections[entry.name] = pcoll
        except Exception as e:
            previews.remove(pcoll)
            print(f"DuckX Tools: failed to load icon set '{entry.name}': {e}")


def unregister():
    for pcoll in _preview_collections.values():
        try:
            previews.remove(pcoll)
        except Exception:
            pass
    _preview_collections.clear()
