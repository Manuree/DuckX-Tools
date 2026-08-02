"""Custom transform orientation helpers for the MESH tab."""

import bpy
from bpy.props import EnumProperty
from bpy.types import Operator

from ..core import registry
from ..icons import icons

_CUSTOM_ORIENT_NAMES = ("Face", "Edge", "Vertex")

_PIVOT_MAP = {
    "bounding": "BOUNDING_BOX_CENTER",
    "cursor": "CURSOR",
    "individual": "INDIVIDUAL_ORIGINS",
    "median": "MEDIAN_POINT",
    "active": "ACTIVE_ELEMENT",
}


def _delete_custom_orientations(context):
    slot = context.scene.transform_orientation_slots[0]
    for name in _CUSTOM_ORIENT_NAMES:
        try:
            slot.type = name
            bpy.ops.transform.delete_orientation()
        except Exception:
            slot.type = "GLOBAL"


class Duckx_OT_OrientFromSelect(Operator):
    bl_idname = "duckx_tools.orienfromselect"
    bl_label = "Orient From Selection"
    bl_description = "Make Orientation from Selection"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        if context.mode == "EDIT_MESH":
            _delete_custom_orientations(context)
            bpy.ops.transform.create_orientation(use=True)
            bpy.ops.wm.tool_set_by_id(name="builtin.move")
            context.scene.tool_settings.transform_pivot_point = "INDIVIDUAL_ORIGINS"
        elif context.mode == "OBJECT":
            context.scene.transform_orientation_slots[0].type = "LOCAL"
        return {"FINISHED"}


class Duckx_OT_OrientGlobal(Operator):
    bl_idname = "duckx_tools.orienglobal"
    bl_label = "Global"
    bl_description = "Back to orientation Global and remove Face orientation"
    bl_options = {"REGISTER", "UNDO"}

    pivot: EnumProperty(
        name="Pivot",
        items=(
            ("current", "Current", ""),
            ("bounding", "Bounding", ""),
            ("cursor", "Cursor", ""),
            ("individual", "Individual", ""),
            ("median", "Median", ""),
            ("active", "Active", ""),
        ),
        default="current",
    )

    def draw(self, context):
        col = self.layout.column()
        col.label(text="Pivot:")
        col.prop(self, "pivot", expand=True)

    def execute(self, context):
        settings = context.scene.tool_settings
        pivot = _PIVOT_MAP.get(self.pivot, settings.transform_pivot_point)
        _delete_custom_orientations(context)
        context.scene.transform_orientation_slots[0].type = "GLOBAL"
        settings.transform_pivot_point = pivot
        return {"FINISHED"}


class Duckx_OT_OrientAndPivot(Operator):
    bl_idname = "duckx_tools.orien_and_pivot"
    bl_label = "Orient And Pivot"
    bl_description = "Snap pivot/orientation to the active element (Normal)"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return obj is not None and obj.type == "MESH" and context.mode == "EDIT_MESH"

    def execute(self, context):
        bpy.ops.view3d.snap_cursor_to_active()
        settings = context.scene.tool_settings
        settings.transform_pivot_point = "ACTIVE_ELEMENT"
        context.scene.transform_orientation_slots[0].type = "NORMAL"
        return {"FINISHED"}


def draw_section(self, context, layout, props):
    row = layout.row(align=True)
    row.operator(
        Duckx_OT_OrientGlobal.bl_idname,
        text="Global",
        **icons("blender", "ORIENTATION_GLOBAL"),
    )
    row.operator(
        Duckx_OT_OrientFromSelect.bl_idname,
        text="Select",
        **icons("blender", "EMPTY_ARROWS"),
    )
    row.operator(
        Duckx_OT_OrientAndPivot.bl_idname,
        text="Pivot",
        **icons("blender", "PIVOT_CURSOR"),
    )


def _draw_orient_global(self, context):
    if context.area.type == "IMAGE_EDITOR":
        return
    self.layout.operator(
        Duckx_OT_OrientGlobal.bl_idname,
        text="Orientation Global",
        icon="OBJECT_ORIGIN",
    )


def _draw_orient_select(self, context):
    if context.area.type == "IMAGE_EDITOR":
        return
    self.layout.operator(
        Duckx_OT_OrientFromSelect.bl_idname,
        text="Select",
        **icons("blender", "EMPTY_ARROWS"),
    )


def _draw_orient_pivot(self, context):
    if context.area.type == "IMAGE_EDITOR" or context.mode != "EDIT_MESH":
        return
    self.layout.operator(
        Duckx_OT_OrientAndPivot.bl_idname,
        text="Edge Pivot Align",
        icon="SNAP_MIDPOINT",
    )


_MENU_SECTIONS = (
    ("orient_global", "Orientation Global", _draw_orient_global, 20, "VIEW_3D"),
    ("orient_select", "Select", _draw_orient_select, 30, "VIEW_3D"),
    ("orient_pivot", "Edge Pivot Align", _draw_orient_pivot, 40, "VIEW_3D"),
)


def register():
    registry.register_panel_section("Orient Tools", draw_section, tab="MESH", order=0)
    for section_id, label, draw_fn, order, space in _MENU_SECTIONS:
        registry.register_menu_section(
            section_id, label, draw_fn, default_order=order, space=space
        )


def unregister():
    for section_id, *_ in _MENU_SECTIONS:
        registry.unregister_menu_section(section_id)
    registry.unregister_panel_section("Orient Tools")
