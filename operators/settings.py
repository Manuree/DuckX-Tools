"""SETTING tab UI and related scene toggles.

Ported from the SETTING branch of ``_old/ui.py`` + the Panel Setting /
Overlay expands in ``_old/properties.py``. Keymap lives in
``operators/keymap.py`` (own SETTING section + AddonPreferences).
"""

from bpy.props import BoolProperty, StringProperty

from ..core import registry
from ..icons import icons
from . import preferences as prefs


# ---------------------------------------------------------------------------
# Scene props (merged into context.scene.duckx_tools)
# ---------------------------------------------------------------------------

props = {
    "uvmaps": BoolProperty(name="UV Maps", default=True),
    "custom_props": BoolProperty(name="Custom Properties", default=False),
    "filter_props": StringProperty(name="Filter Properties", default=""),
    "groups_panel": BoolProperty(name="Groups Panel", default=True),
    "decals_panel": BoolProperty(name="Decals Panel", default=False),
}


# ---------------------------------------------------------------------------
# Always-visible: custom properties on the active object
# ---------------------------------------------------------------------------

def draw_custom_props(self, context, layout, properties):
    if not properties.custom_props:
        return
    active = context.active_object
    if active is None:
        return

    keys = [k for k in active.keys() if not k.startswith("_")]
    if not keys:
        return

    box = layout.box()
    col = box.column()
    row = col.row()
    row.scale_y = 0.7
    row.label(text="Custom Properties:")

    filter_text = properties.filter_props or ""
    for key in keys:
        if filter_text and key not in filter_text:
            continue
        row = col.row()
        row.scale_y = 0.7
        row.active = False
        row.label(text=f"{key} : {active[key]}")


# ---------------------------------------------------------------------------
# SETTING tab sections
# ---------------------------------------------------------------------------

def draw_object_management(self, context, layout, properties):
    box = layout.box()
    col = box.column(heading="Object Management:", align=True)
    col.prop(properties, "uvmaps")
    col.prop(properties, "custom_props")
    col.prop(properties, "filter_props", text="Filter")


def draw_panel_setting(self, context, layout, properties):
    row = layout.row(align=True)
    row.prop(properties, "groups_panel")
    row.prop(properties, "decals_panel")


def draw_overlay(self, context, layout, properties):
    pr = prefs.get_prefs()
    if pr is None:
        layout.label(text="Preferences unavailable", **icons("blender", "ERROR"))
        return
    col = layout.column(align=True)
    col.prop(pr, "overlay_correct_face_att")
    col.prop(pr, "overlay_uv_control")
    col.prop(pr, "overlay_boundary_tools")


def draw_branding(self, context, layout, properties):
    icon_kw = icons("duckx", "duckx_symbol_type_frame_bg")
    icon_value = icon_kw.get("icon_value")
    if icon_value:
        layout.row().template_icon(icon_value=icon_value, scale=5)


def register():
    registry.register_panel_section(
        "Custom Properties", draw_custom_props, always=True, order=-20
    )
    registry.register_panel_section(
        "Object Management", draw_object_management, tab="SETTING", order=0
    )
    registry.register_panel_section(
        "Panel Setting", draw_panel_setting, tab="SETTING", expandable=True, order=10
    )
    registry.register_panel_section(
        "Overlay", draw_overlay, tab="SETTING", expandable=True, order=20
    )
    registry.register_panel_section(
        "Branding", draw_branding, tab="SETTING", order=100
    )


def unregister():
    registry.unregister_panel_section("Custom Properties")
    registry.unregister_panel_section("Object Management")
    registry.unregister_panel_section("Panel Setting")
    registry.unregister_panel_section("Overlay")
    registry.unregister_panel_section("Branding")
