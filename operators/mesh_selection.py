"""Select a mesh element by index (MESH tab)."""

import bpy
from bpy.props import EnumProperty, IntProperty
from bpy.types import Operator

from ..core import registry
from .func_core import utils_tools

_SELECT_MODE = {
    "vertex": "VERT",
    "edge": "EDGE",
    "face": "FACE",
}


class Duckx_OT_SelectFromIndex(Operator):
    bl_idname = "duckx_tools.select_from_index"
    bl_label = "Select From Index"
    bl_description = "Select a vertex, edge, or face by its index"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return obj is not None and obj.type == "MESH"

    def execute(self, context):
        props = context.scene.duckx_tools
        obj = context.active_object
        element_type = props.select_type
        index = props.select_index_number

        if context.mode != "EDIT_MESH":
            bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_mode(type=_SELECT_MODE[element_type])
        bpy.ops.wm.tool_set_by_id(name="builtin.move")

        ok = utils_tools.select_mesh_element_by_index(obj, element_type, index)
        if not ok:
            self.report({"WARNING"}, f"{element_type} index {index} out of range")
            return {"CANCELLED"}
        return {"FINISHED"}


props = {
    "select_type": EnumProperty(
        name="Select Type",
        items=(
            ("vertex", "Vertex", ""),
            ("edge", "Edge", ""),
            ("face", "Face", ""),
        ),
        default="vertex",
    ),
    "select_index_number": IntProperty(name="Index", default=0, min=0),
}


def draw_section(self, context, layout, properties):
    col = layout.column(align=True)
    col.label(text="Index")
    row = col.row(align=True)
    row.prop(properties, "select_type", expand=True)
    col.prop(properties, "select_index_number")
    row = layout.row(align=True)
    row.scale_y = 1.5
    row.operator(Duckx_OT_SelectFromIndex.bl_idname, text="Select")


def register():
    registry.register_panel_section(
        "Selection", draw_section, tab="MESH", expandable=True, order=30
    )


def unregister():
    registry.unregister_panel_section("Selection")
