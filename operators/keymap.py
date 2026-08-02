"""DuckXMenu shortcut settings (SETTING tab).

Always binds ``OBJECT_MT_duckx_tools`` in both the 3D View and UV Editor.
While editing the key/modifiers, the UI always lists what already uses that
combination so the user can decide before applying.
"""

from bpy.app.handlers import persistent
import bpy
from bpy.types import Operator

from ..core import registry
from ..icons import icons
from . import preferences as prefs

MENU_NAME = "OBJECT_MT_duckx_tools"

# Keymaps where a conflicting PRESS binding actually matters for DuckX.
_FOCUS_KEYMAP_NAMES = frozenset({
    "3D View",
    "UV Editor",
    "Mesh",
    "Object Mode",
    "Object Non-modal",
    "Window",
    "Screen",
    "Image",
    "Image Generic",
    "Frames",
})

_FOCUS_SPACE_TYPES = frozenset({"VIEW_3D", "IMAGE_EDITOR"})


# ---------------------------------------------------------------------------
# Binding helpers
# ---------------------------------------------------------------------------

def _shortcut_label(pr) -> str:
    return _format_shortcut(
        pr.keymap_key, pr.keymap_ctrl, pr.keymap_alt, pr.keymap_shift
    )


def _format_shortcut(key, ctrl, alt, shift) -> str:
    parts = []
    if ctrl:
        parts.append("Ctrl")
    if alt:
        parts.append("Alt")
    if shift:
        parts.append("Shift")
    parts.append(key)
    return "+".join(parts)


def _find_applied_duckx_binding():
    """Return ``(key, ctrl, alt, shift)`` from the addon keyconfig, or None."""
    kc = _addon_keyconfig()
    if kc is None:
        return None
    for km in kc.keymaps:
        for kmi in km.keymap_items:
            if _is_duckx_menu_item(kmi) and kmi.active:
                return (kmi.type, bool(kmi.ctrl), bool(kmi.alt), bool(kmi.shift))
    return None


def _binding_matches(kmi, key, ctrl, alt, shift) -> bool:
    return (
        kmi.type == key
        and kmi.value == "PRESS"
        and bool(kmi.ctrl) == bool(ctrl)
        and bool(kmi.alt) == bool(alt)
        and bool(kmi.shift) == bool(shift)
    )


def _is_duckx_menu_item(kmi) -> bool:
    return (
        kmi.idname == "wm.call_menu"
        and getattr(kmi.properties, "name", None) == MENU_NAME
    )


def _keymap_is_relevant(km) -> bool:
    if km.name in _FOCUS_KEYMAP_NAMES:
        return True
    return km.space_type in _FOCUS_SPACE_TYPES


def _iter_keyconfigs():
    wm = bpy.context.window_manager
    seen = []
    for attr in ("default", "user", "addon", "active"):
        kc = getattr(wm.keyconfigs, attr, None)
        if kc is not None and kc not in seen:
            seen.append(kc)
            yield kc


def _keyconfig_icon(kc_name: str) -> str:
    """Map a keyconfig display name to a short Blender icon id."""
    name = (kc_name or "").lower()
    if "user" in name:
        return "USER"
    if "addon" in name:
        return "BLENDER"
    return "BLENDER"


def find_conflicts(key, ctrl, alt, shift):
    """Return bindings that use the given key combo in relevant keymaps.

    Each item is ``(keymap_name, keyconfig_name, action_label, is_ours)``.
    """
    result = []
    seen = set()
    for kc in _iter_keyconfigs():
        for km in kc.keymaps:
            if not _keymap_is_relevant(km):
                continue
            for kmi in km.keymap_items:
                if not kmi.active:
                    continue
                if not _binding_matches(kmi, key, ctrl, alt, shift):
                    continue
                ours = _is_duckx_menu_item(kmi)
                if kmi.idname == "wm.call_menu":
                    menu = getattr(kmi.properties, "name", "") or ""
                    action = f"Menu: {menu}" if menu else "wm.call_menu"
                elif kmi.idname == "wm.call_menu_pie":
                    menu = getattr(kmi.properties, "name", "") or ""
                    action = f"Pie: {menu}" if menu else "wm.call_menu_pie"
                else:
                    action = kmi.idname
                dedupe = (kc.name, km.name, kmi.idname, action, ours)
                if dedupe in seen:
                    continue
                seen.add(dedupe)
                result.append((km.name, kc.name, action, ours))
    return result


def _draw_conflict_row(layout, km_name, kc_name, action, ours=False):
    row = layout.row(align=True)
    row.label(text="", **icons("blender", _keyconfig_icon(kc_name)))
    suffix = " (DuckX)" if ours else ""
    row.label(text=f"{km_name}: {action}{suffix}")


def _addon_keyconfig():
    return bpy.context.window_manager.keyconfigs.addon


def _remove_duckx_menu_bindings(kc=None) -> int:
    kc = kc or _addon_keyconfig()
    if kc is None:
        return 0
    removed = 0
    for km in kc.keymaps:
        for kmi in list(km.keymap_items):
            if _is_duckx_menu_item(kmi):
                km.keymap_items.remove(kmi)
                removed += 1
    return removed


def _ensure_keymap_item(km, key, ctrl, alt, shift):
    for kmi in km.keymap_items:
        if (
            _is_duckx_menu_item(kmi)
            and _binding_matches(kmi, key, ctrl, alt, shift)
        ):
            return kmi
    kmi = km.keymap_items.new(
        "wm.call_menu",
        key,
        "PRESS",
        ctrl=ctrl,
        alt=alt,
        shift=shift,
    )
    kmi.properties.name = MENU_NAME
    return kmi


def apply_keymap_from_prefs(pr=None) -> bool:
    """Write addon keymap items for 3D View + UV Editor from preferences."""
    pr = pr or prefs.get_prefs()
    if pr is None:
        return False
    kc = _addon_keyconfig()
    if kc is None:
        return False

    # Drop previous DuckX menu bindings first so key changes never leave orphans.
    _remove_duckx_menu_bindings(kc)

    key = pr.keymap_key
    ctrl = pr.keymap_ctrl
    alt = pr.keymap_alt
    shift = pr.keymap_shift

    km_3d = kc.keymaps.new(name="3D View", space_type="VIEW_3D", region_type="WINDOW")
    _ensure_keymap_item(km_3d, key, ctrl, alt, shift)

    km_uv = kc.keymaps.new(name="UV Editor", space_type="EMPTY", region_type="WINDOW")
    _ensure_keymap_item(km_uv, key, ctrl, alt, shift)

    pr.keymap_enabled = True
    return True


def remove_keymap() -> int:
    """Remove DuckX menu bindings and mark the shortcut inactive."""
    removed = _remove_duckx_menu_bindings()
    pr = prefs.get_prefs()
    if pr is not None:
        pr.keymap_enabled = False
    return removed


def ensure_keymap_if_enabled():
    """Restore bindings when prefs say the shortcut should be active."""
    pr = prefs.get_prefs()
    if pr is None or not pr.keymap_enabled:
        return
    apply_keymap_from_prefs(pr)


@persistent
def _duckx_ensure_keymap(_):
    try:
        ensure_keymap_if_enabled()
    except Exception as exc:
        print(f"[DuckX Tools] ensure keymap skipped: {exc}")


# ---------------------------------------------------------------------------
# Operators
# ---------------------------------------------------------------------------

class DUCKX_OT_KeymapApply(Operator):
    bl_idname = "duckx_tools.keymap_apply"
    bl_label = "Apply Keymap"
    bl_description = (
        "Bind the DuckX Tools menu to this shortcut in both "
        "the 3D View and UV Editor"
    )

    def execute(self, context):
        pr = prefs.get_prefs()
        if pr is None:
            self.report({"ERROR"}, "Addon preferences unavailable.")
            return {"CANCELLED"}
        if not apply_keymap_from_prefs(pr):
            self.report({"ERROR"}, "No addon keyconfig available.")
            return {"CANCELLED"}
        try:
            bpy.ops.wm.save_userpref()
        except Exception:
            pass
        self.report(
            {"INFO"},
            f"DuckX menu bound to {_shortcut_label(pr)} (3D View + UV Editor).",
        )
        return {"FINISHED"}


class DUCKX_OT_KeymapRemove(Operator):
    bl_idname = "duckx_tools.keymap_remove"
    bl_label = "Remove Keymap"
    bl_description = "Remove the DuckX Tools menu shortcut from the addon keyconfig"

    def execute(self, context):
        if _addon_keyconfig() is None:
            self.report({"ERROR"}, "No addon keyconfig available.")
            return {"CANCELLED"}
        removed = remove_keymap()
        try:
            bpy.ops.wm.save_userpref()
        except Exception:
            pass
        self.report({"INFO"}, f"Removed {removed} DuckX keymap item(s).")
        return {"FINISHED"}


# ---------------------------------------------------------------------------
# UI (SETTING tab)
# ---------------------------------------------------------------------------

def _applied_keymap_label() -> str:
    """Shortcut actually bound in the addon keyconfig (not the draft props)."""
    binding = _find_applied_duckx_binding()
    if binding is None:
        return "Off"
    key, ctrl, alt, shift = binding
    return _format_shortcut(key, ctrl, alt, shift)


def _header_info(context) -> str:
    """Collapsed-header hint: the shortcut currently applied for DuckX."""
    return _applied_keymap_label()


def draw_keymap(self, context, layout, properties):
    pr = prefs.get_prefs()
    if pr is None:
        layout.label(text="Preferences unavailable", **icons("blender", "ERROR"))
        return

    # Live binding from addon keyconfig (unchanged until Apply / Remove).
    current = layout.row()
    applied = _find_applied_duckx_binding()
    if applied is not None:
        current.label(
            text=f"Current: {_format_shortcut(*applied)}",
            **icons("blender", "CHECKMARK"),
        )
    else:
        current.label(
            text="Current: Off",
            **icons("blender", "RADIOBUT_OFF"),
        )

    row = layout.row(align=True)
    row.scale_x = 1.5
    row.scale_y = 1.5
    row.prop(pr, "keymap_key", text="")
    row.prop(pr, "keymap_shift", text="", **icons("duckx", "keymap_shift"))
    row.prop(pr, "keymap_ctrl", text="", **icons("duckx", "keymap_ctrl"))
    row.prop(pr, "keymap_alt", text="", **icons("duckx", "keymap_alt"))

    row = layout.row(align=True)
    row.alignment = "CENTER"
    row.label(text="3D View + UV Editor (always)")

    conflicts = find_conflicts(
        pr.keymap_key, pr.keymap_ctrl, pr.keymap_alt, pr.keymap_shift
    )
    others = [c for c in conflicts if not c[3]]
    ours = [c for c in conflicts if c[3]]

    conflict_box = layout.box()
    header = conflict_box.row()
    if others:
        header.label(
            text=f"Currently using this shortcut ({len(others)})",
            **icons("blender", "ERROR"),
        )
    else:
        header.label(
            text="Free in focused keymaps",
            **icons("blender", "CHECKMARK"),
        )

    for km_name, kc_name, action, _ in others:
        _draw_conflict_row(conflict_box, km_name, kc_name, action)
    for km_name, kc_name, action, _ in ours:
        _draw_conflict_row(conflict_box, km_name, kc_name, action, ours=True)

    row = layout.row(align=True)
    row.scale_y = 1.5
    row.operator(DUCKX_OT_KeymapApply.bl_idname, text="Apply", **icons("blender", "ADD"))
    row.operator(
        DUCKX_OT_KeymapRemove.bl_idname, text="Remove", **icons("blender", "REMOVE")
    )


def register():
    registry.register_panel_section(
        "Keymap",
        draw_keymap,
        tab="SETTING",
        expandable=True,
        order=30,
        header_info=_header_info,
    )
    if _duckx_ensure_keymap not in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.append(_duckx_ensure_keymap)
    ensure_keymap_if_enabled()


def unregister():
    if _duckx_ensure_keymap in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(_duckx_ensure_keymap)
    # Drop ghost shortcuts when the addon is disabled.
    _remove_duckx_menu_bindings()
    registry.unregister_panel_section("Keymap")
