"""Copy location / rotation / scale / dimensions from the active object."""

import bpy
from bpy.props import BoolProperty
from bpy.types import Operator

from ..core import registry
from ..icons import icons

_AXES = ("x", "y", "z")
_AXIS_ICONS = {"x": "giz_X", "y": "giz_Y", "z": "giz_Z"}


class Duckx_OT_TransferFromActive(Operator):
    bl_idname = "duckx_tools.transfer_from_active"
    bl_label = "Transfer From Active"
    bl_description = "Transfer transform channels from the active object to the other selected ones"
    bl_options = {"REGISTER", "UNDO"}

    location_x: BoolProperty(name="X", default=False)
    location_y: BoolProperty(name="Y", default=False)
    location_z: BoolProperty(name="Z", default=False)
    rotation_x: BoolProperty(name="X", default=False)
    rotation_y: BoolProperty(name="Y", default=False)
    rotation_z: BoolProperty(name="Z", default=False)
    scale_x: BoolProperty(name="X", default=False)
    scale_y: BoolProperty(name="Y", default=False)
    scale_z: BoolProperty(name="Z", default=False)
    dimensions_x: BoolProperty(name="X", default=False)
    dimensions_y: BoolProperty(name="Y", default=False)
    dimensions_z: BoolProperty(name="Z", default=False)

    @classmethod
    def poll(cls, context):
        return (
            context.mode == "OBJECT"
            and context.active_object is not None
            and len(context.selected_objects) > 1
        )

    def invoke(self, context, event):
        for prefix in ("location", "rotation", "scale", "dimensions"):
            for axis in _AXES:
                setattr(self, f"{prefix}_{axis}", False)
        bpy.ops.wm.tool_set_by_id(name="builtin.move")
        return context.window_manager.invoke_props_dialog(self)

    def _any(self, prefix):
        return any(getattr(self, f"{prefix}_{axis}") for axis in _AXES)

    def _draw_axis_row(self, layout, prefix):
        row = layout.row(align=True)
        row.scale_y = 1.5
        for axis in _AXES:
            row.prop(
                self,
                f"{prefix}_{axis}",
                **icons("duckx", _AXIS_ICONS[axis]),
            )

    def draw(self, context):
        layout = self.layout
        layout.label(text="Copy Location:")
        self._draw_axis_row(layout, "location")
        layout.label(text="Copy Rotation:")
        self._draw_axis_row(layout, "rotation")

        if self._any("dimensions"):
            row = layout.row(align=True)
            row.scale_y = 1.5
            row.label(
                text="(Scale disabled while Dimensions are selected)",
                **icons("blender", "ERROR"),
            )
        else:
            layout.label(text="Copy Scale:")
            self._draw_axis_row(layout, "scale")

        if self._any("scale"):
            row = layout.row(align=True)
            row.scale_y = 1.5
            row.label(
                text="(Dimensions disabled while Scale are selected)",
                **icons("blender", "ERROR"),
            )
        else:
            layout.label(text="Copy Dimensions:")
            self._draw_axis_row(layout, "dimensions")

    def execute(self, context):
        active = context.active_object
        if active is None:
            self.report({"ERROR"}, "No active object found.")
            return {"CANCELLED"}

        for obj in context.selected_objects:
            if obj == active:
                continue

            loc = obj.location.copy()
            for axis in _AXES:
                if getattr(self, f"location_{axis}"):
                    setattr(loc, axis, getattr(active.location, axis))
            obj.location = loc

            rot = obj.rotation_euler.copy()
            for axis in _AXES:
                if getattr(self, f"rotation_{axis}"):
                    setattr(rot, axis, getattr(active.rotation_euler, axis))
            obj.rotation_euler = rot

            if self._any("scale"):
                sca = obj.scale.copy()
                for axis in _AXES:
                    if getattr(self, f"scale_{axis}"):
                        setattr(sca, axis, getattr(active.scale, axis))
                obj.scale = sca
            elif self._any("dimensions"):
                dims = obj.dimensions.copy()
                for axis in _AXES:
                    if getattr(self, f"dimensions_{axis}"):
                        setattr(dims, axis, getattr(active.dimensions, axis))
                obj.dimensions = dims

        self.report({"INFO"}, "Transform copied from active object.")
        return {"FINISHED"}


def draw_section(self, context, layout, props):
    layout.operator(
        Duckx_OT_TransferFromActive.bl_idname,
        text="Transfer From Active",
        **icons("blender", "EYEDROPPER"),
    )


def register():
    registry.register_panel_section(
        "Transfer From Active", draw_section, tab="MESH", order=10
    )


def unregister():
    registry.unregister_panel_section("Transfer From Active")
