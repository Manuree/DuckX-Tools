"""Flip selected mesh objects around Global Origin or 3D Cursor.

Axis flips follow the scene's current transform orientation (Local, Normal,
custom Face/Edge/Vertex, etc.), not always Global axes.
"""

import bpy
from bpy.props import BoolProperty, EnumProperty
from bpy.types import Operator

from ..core import registry
from ..icons import icons
from .func_core import utils_tools, uv_flip_tools

_AXIS_RESIZE = {
    "X": (-1, 1, 1),
    "Y": (1, -1, 1),
    "Z": (1, 1, -1),
}


def _current_orient_type(context):
    return context.scene.transform_orientation_slots[0].type


class Duckx_OT_FlipTools(Operator):
    bl_idname = "duckx_tools.flip_tools"
    bl_label = "Flip Tools"
    bl_description = (
        "Flip along the current transform orientation\n"
        "Pivot: Global Origin (default) or 3D Cursor [SHIFT]\n"
        "[CTRL] duplicate before flip"
    )
    bl_options = {"REGISTER", "UNDO"}

    action: EnumProperty(
        name="Action",
        items=(
            ("GLOBAL", "Global", "Flip around Global Origin (world center)"),
            ("CURSOR", "Cursor", "Flip around 3D Cursor"),
        ),
        default="GLOBAL",
    )
    axis: EnumProperty(
        name="Axis",
        items=(
            ("X", "X", "X axis of the current orientation"),
            ("Y", "Y", "Y axis of the current orientation"),
            ("Z", "Z", "Z axis of the current orientation"),
        ),
        default="X",
    )
    duplicate: BoolProperty(
        name="Duplicate",
        description="Duplicate the object before flipping",
        default=False,
    )
    uv_flip_x: BoolProperty(
        name="Flip UVs X",
        description="Flip UVs along the X axis",
        default=True,
    )
    uv_flip_y: BoolProperty(
        name="Flip UVs Y",
        description="Flip UVs along the Y axis",
        default=False,
    )

    @classmethod
    def poll(cls, context):
        obj = context.object
        return obj is not None and obj.type == "MESH"

    def invoke(self, context, event):
        self.duplicate = bool(event.ctrl)
        self.action = "CURSOR" if event.shift else "GLOBAL"
        return self.execute(context)

    def execute(self, context):
        settings = context.scene.tool_settings
        original_pivot = settings.transform_pivot_point
        resize = _AXIS_RESIZE[self.axis]
        orient = _current_orient_type(context)

        if self.duplicate:
            if context.mode == "EDIT_MESH":
                bpy.ops.mesh.duplicate_move()
            elif context.mode == "OBJECT":
                bpy.ops.object.duplicate_move()

        if self.action == "GLOBAL":
            original_cursor = utils_tools.store_cursor_position()
            bpy.ops.view3d.snap_cursor_to_center()
            settings.transform_pivot_point = "CURSOR"
            bpy.ops.transform.resize(value=resize, orient_type=orient)
            utils_tools.restore_cursor_position(original_cursor)
        else:
            settings.transform_pivot_point = "CURSOR"
            bpy.ops.transform.resize(value=resize, orient_type=orient)

        if context.mode == "EDIT_MESH":
            bpy.ops.mesh.normals_make_consistent(inside=False)

        settings.transform_pivot_point = original_pivot

        if context.mode == "OBJECT":
            bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
            bpy.ops.object.mode_set(mode="EDIT")
            bpy.ops.mesh.select_all(action="SELECT")
            bpy.ops.mesh.flip_normals()
            bpy.ops.object.mode_set(mode="OBJECT")

        if self.uv_flip_x:
            uv_flip_tools.flip_uv(True)
        if self.uv_flip_y:
            uv_flip_tools.flip_uv(False)

        self.report(
            {"INFO"},
            f"Flipped around {self.action.title()} on {orient} {self.axis}",
        )
        return {"FINISHED"}

    def draw(self, context):
        layout = self.layout
        row = layout.row(align=True)
        row.scale_y = 1.5
        row.prop(self, "action", expand=True)
        row = layout.row(align=True)
        row.prop(self, "axis", expand=True)
        row = layout.row(align=True)
        row.prop(self, "duplicate", expand=True)
        row = layout.row(align=True)
        row.prop(self, "uv_flip_x", expand=True)
        row.prop(self, "uv_flip_y", expand=False)


def draw_section(self, context, layout, props):
    row = layout.row(align=True)
    row.scale_y = 1.5
    row.scale_x = 5
    for axis, icon_name in (("X", "giz_X"), ("Y", "giz_Y"), ("Z", "giz_Z")):
        op = row.operator(
            Duckx_OT_FlipTools.bl_idname, text="", **icons("duckx", icon_name)
        )
        op.axis = axis


def register():
    registry.register_panel_section(
        "Flip", draw_section, tab="MESH", expandable=True, order=25
    )


def unregister():
    registry.unregister_panel_section("Flip")
