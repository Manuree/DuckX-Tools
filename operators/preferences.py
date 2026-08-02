"""Addon preferences (overlay settings used by tools like UV Control).

``AddonPreferences`` is one of the base classes ``core.auto_load``
auto-registers (see ``_ALLOWED_BASES``), so this file is a normal
plug-in feature file like any other under ``operators/`` — no manual
wiring needed anywhere else.

Ported from ``_old/preferences.py``.
"""

import bpy
from bpy.types import AddonPreferences
from bpy.props import BoolProperty, EnumProperty, IntProperty, FloatVectorProperty

from .func_core import draw_handler as dh

# operators/preferences.py's __package__ is "<addon_pkg>.operators";
# AddonPreferences.bl_idname must match the *root* addon package.
ADDON_ID = __package__.rsplit(".", 1)[0]

_KEYMAP_KEY_ITEMS = tuple((ch, ch, f"Key {ch}") for ch in "ABCDEFGHIJKLMNOPQRSTUVWXYZ")


def get_prefs():
    """Safe accessor for this addon's preferences from any other file."""
    addon = bpy.context.preferences.addons.get(ADDON_ID)
    return addon.preferences if addon else None


def _apply_frame_from_prefs():
    """Sync the overlay draw handler with the current preferences."""
    pr = get_prefs()
    if not pr:
        return
    if pr.overlay_frame_enable:
        dh.draw_handler_start(
            color=tuple(pr.overlay_frame_color),
            thickness=pr.overlay_frame_thickness,
            margin=pr.overlay_frame_margin,
        )
    else:
        dh.draw_handler_stop()


class DuckXPrefs(AddonPreferences):
    bl_idname = ADDON_ID

    # --- DuckXMenu keymap (edited from SETTING tab; applied via operators/keymap.py)
    keymap_enabled: BoolProperty(
        name="Keymap Enabled",
        default=False,
        description="Whether the DuckX Tools menu shortcut is active",
    )
    keymap_key: EnumProperty(
        name="Key",
        description="Keyboard key that opens the DuckX Tools menu",
        items=_KEYMAP_KEY_ITEMS,
        default="D",
    )
    keymap_ctrl: BoolProperty(
        name="Ctrl",
        description="Require Ctrl modifier",
        default=False,
    )
    keymap_alt: BoolProperty(
        name="Alt",
        description="Require Alt modifier",
        default=False,
    )
    keymap_shift: BoolProperty(
        name="Shift",
        description="Require Shift modifier",
        default=False,
    )

    overlay_custom_color: BoolProperty(
        name="Custom Color", default=False,
        description="Enable custom color for all overlay",
    )

    overlay_correct_face_att: BoolProperty(
        name="Correct Face Attributes",
        default=True,
        description="Show overlay for correcting face attributes",
    )
    overlay_uv_control: BoolProperty(
        name="UV Control",
        default=True,
        description="Show overlay for UV Control helper",
    )
    overlay_boundary_tools: BoolProperty(
        name="Boundary Tools",
        default=True,
        description="Show overlay for boundary tools",
    )

    overlay_frame_enable: BoolProperty(
        name="Show Green Frame",
        default=False,
        description="Draw a frame overlay in the 3D View",
        update=lambda self, ctx: _apply_frame_from_prefs()
    )

    overlay_frame_color: FloatVectorProperty(
        name="Frame Color",
        subtype="COLOR",
        size=4,
        min=0.0, max=1.0,
        default=(0.921577, 0.313989, 0.109462, 1),
        update=lambda self, ctx: _apply_frame_from_prefs()
    )
    overlay_frame_thickness: IntProperty(
        name="Thickness (px)",
        min=1, max=32,
        default=2,
        update=lambda self, ctx: _apply_frame_from_prefs()
    )
    overlay_frame_margin: IntProperty(
        name="Margin (px)",
        min=0, max=512,
        default=3,
        update=lambda self, ctx: _apply_frame_from_prefs()
    )

    def draw(self, context):
        layout = self.layout
        col = layout.column()

        col.label(text="Overlays", icon="OVERLAY")
        col.prop(self, "overlay_correct_face_att")
        col.prop(self, "overlay_uv_control")
        col.prop(self, "overlay_boundary_tools")

        col.separator()
        box = col.box()
        row = box.row(align=True)
        row.prop(self, "overlay_frame_enable", toggle=True)
        row = box.row(align=True)
        row.prop(self, "overlay_frame_color", text="")
        row.separator()
        row.prop(self, "overlay_custom_color")
        box.prop(self, "overlay_frame_thickness")
        box.prop(self, "overlay_frame_margin")


def register():
    # If the addon was already enabled when the file was opened, make
    # sure the draw handler matches the current preferences right away.
    _apply_frame_from_prefs()


def unregister():
    # Stop the overlay before the class goes away, to avoid a stale handler.
    dh.draw_handler_stop()
