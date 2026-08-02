"""Align selected vertices to the active vertex along an axis."""

import bmesh
import bpy
from bpy.props import BoolProperty, EnumProperty
from bpy.types import Operator

from ..core import registry
from ..icons import icons

# resize value for "collapse onto this axis" vs "ignore this axis"
_AXIS_RESIZE = {
    "x": ((0, 1, 1), (1, 0, 0)),
    "y": ((1, 0, 1), (0, 1, 0)),
    "z": ((1, 1, 0), (0, 0, 1)),
}
_TWO_VERT_PASSES = {
    "x": ((1, 0, 1), (1, 1, 0)),
    "y": ((0, 1, 1), (1, 1, 0)),
    "z": ((0, 1, 1), (1, 0, 1)),
}


class Duckx_OT_AlignToActive(Operator):
    bl_idname = "duckx_tools.align_to_active"
    bl_label = "Align To Active"
    bl_description = (
        "Align selection to the active vertex along an axis\n"
        "SHIFT CLICK: ignore axis (collapse the other two)\n"
        "ALT CLICK: collapse two vertices without this axis"
    )
    bl_options = {"REGISTER", "UNDO"}

    axis: EnumProperty(
        name="Axis",
        items=(("x", "X", ""), ("y", "Y", ""), ("z", "Z", "")),
        default="x",
    )
    flip: BoolProperty(name="Flip Axis", default=False)
    ignore_axis: BoolProperty(name="Ignore Axis", default=False, options={"SKIP_SAVE", "HIDDEN"})
    two_vertex: BoolProperty(name="Two Vertex", default=False, options={"SKIP_SAVE", "HIDDEN"})

    @classmethod
    def poll(cls, context):
        obj = context.object
        return obj is not None and obj.type == "MESH" and context.mode == "EDIT_MESH"

    def invoke(self, context, event):
        self.flip = False
        self.ignore_axis = bool(event.shift)
        self.two_vertex = bool(event.alt)
        return self.execute(context)

    def execute(self, context):
        settings = context.scene.tool_settings
        slot = context.scene.transform_orientation_slots[0]
        prev_pivot = settings.transform_pivot_point
        prev_orient = slot.type

        obj = context.active_object
        me = obj.data
        bm = bmesh.from_edit_mesh(me)
        vertex_list = [
            elem for elem in bm.select_history if isinstance(elem, bmesh.types.BMVert)
        ]

        settings.transform_pivot_point = "ACTIVE_ELEMENT"

        align_value, ignore_value = _AXIS_RESIZE[self.axis]
        bpy.ops.transform.resize(value=ignore_value if self.ignore_axis else align_value)

        if self.two_vertex and len(vertex_list) >= 2:
            a, b = _TWO_VERT_PASSES[self.axis]
            if self.flip:
                a, b = b, a
            try:
                bpy.ops.transform.resize(value=a)
                bpy.ops.mesh.select_all(action="DESELECT")
                vertex_list[1].select = True
                bm.select_history.clear()
                bm.select_history.add(vertex_list[0])
                vertex_list[0].select = True
                bpy.ops.transform.resize(value=b)
                bpy.ops.mesh.merge(type="CENTER")
            except Exception:
                pass

        bmesh.update_edit_mesh(me)
        settings.transform_pivot_point = prev_pivot
        slot.type = prev_orient
        return {"FINISHED"}


def draw_section(self, context, layout, props):
    col = layout.column(align=True)
    col.label(text="Align To Active")
    row = col.row(align=True)
    row.alignment = "CENTER"
    row.scale_y = 1.5
    row.scale_x = 5
    for axis, icon_name in (("x", "giz_X"), ("y", "giz_Y"), ("z", "giz_Z")):
        op = row.operator(Duckx_OT_AlignToActive.bl_idname, text="", **icons("duckx", icon_name))
        op.axis = axis


def register():
    registry.register_panel_section(
        "Align", draw_section, tab="MESH", expandable=True, order=20
    )


def unregister():
    registry.unregister_panel_section("Align")
