"""Distance and edge-length operators (DuckXMenu Measure submenu)."""

import bpy
from bpy.props import FloatProperty, StringProperty
from bpy.types import Menu, Operator

from ..core import registry
from .func_core import metric_tools, utils_tools


class Duckx_OT_CopyValue(Operator):
    bl_idname = "duckx_tools.copy_value"
    bl_label = "Copy Value"
    bl_description = "Copy value to clipboard"
    bl_options = {"INTERNAL"}

    value: StringProperty(options={"SKIP_SAVE", "HIDDEN"})

    def execute(self, context):
        if not self.value:
            return {"CANCELLED"}
        if utils_tools.clipboard(self.value):
            self.report({"INFO"}, f"Copied: {self.value}")
            return {"FINISHED"}
        self.report({"WARNING"}, "Failed to copy to clipboard")
        return {"CANCELLED"}


def _draw_value_row(layout, label: str, value: str):
    row = layout.row(align=True)
    row.label(text=f"{label}: {value}")
    btn = row.row(align=True)
    btn.alignment = "RIGHT"
    btn.ui_units_x = 1.5
    op = btn.operator(
        Duckx_OT_CopyValue.bl_idname,
        text="",
        icon="COPYDOWN",
        emboss=False,
    )
    op.value = value


class Duckx_OT_DistanceCalculator(Operator):
    bl_idname = "duckx_tools.distance_calculator"
    bl_label = "Distance"
    bl_description = (
        "Measure distance between 2 objects (Object Mode) or "
        "2 vertices / edges / faces (Edit Mode)"
    )
    bl_options = {"REGISTER"}

    divisor: FloatProperty(
        name="Divide by",
        description="Divide measured distance by this value",
        default=1.0,
        min=0.0001,
        soft_min=1.0,
        soft_max=100.0,
        step=100,
        precision=3,
    )

    # Cached measure result for draw(); set in invoke().
    _distance: float = 0.0
    _unit_short: str = "m"

    @classmethod
    def poll(cls, context):
        if context.mode == "OBJECT":
            return len(context.selected_objects) == 2
        if context.mode == "EDIT_MESH":
            obj = context.active_object
            return obj is not None and obj.type == "MESH"
        return False

    def invoke(self, context, event):
        dist, short, err = metric_tools.distance_measure(context)
        if err:
            self.report({"WARNING"}, err)
            return {"CANCELLED"}
        Duckx_OT_DistanceCalculator._distance = dist
        Duckx_OT_DistanceCalculator._unit_short = short
        self.report({"INFO"}, f"Distance: {dist:.4f} {short}")
        return context.window_manager.invoke_popup(self, width=220)

    def execute(self, context):
        return self.invoke(context, None)

    def draw(self, context):
        layout = self.layout
        layout.label(text="Distance", icon="CON_DISTLIMIT")

        dist = Duckx_OT_DistanceCalculator._distance
        short = Duckx_OT_DistanceCalculator._unit_short
        dist_text = f"{dist:.4f} {short}"

        col = layout.column(align=True)
        _draw_value_row(col, "Distance", dist_text)

        layout.separator()
        layout.prop(self, "divisor")

        div = self.divisor if self.divisor != 0.0 else 1.0
        divided = dist / div
        divided_text = f"{divided:.4f} {short}"
        _draw_value_row(layout, "Result", divided_text)


class Duckx_OT_EdgeLength(Operator):
    bl_idname = "duckx_tools.edge_length"
    bl_label = "Edge Length"
    bl_description = "Measure selected edge length(s) in the scene unit"
    bl_options = {"REGISTER"}

    # Cached (label, value) rows for draw(); set in invoke().
    _rows: list[tuple[str, str]] = []

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return obj is not None and obj.type == "MESH" and context.mode == "EDIT_MESH"

    def invoke(self, context, event):
        rows, err = metric_tools.edge_length(context)
        if err:
            self.report({"WARNING"}, err)
            return {"CANCELLED"}
        Duckx_OT_EdgeLength._rows = rows
        self.report(
            {"INFO"},
            " | ".join(f"{label}: {value}" for label, value in rows),
        )
        # popup_menu cannot reliably lay out label + icon button; use invoke_popup.
        return context.window_manager.invoke_popup(self, width=200)

    def execute(self, context):
        return self.invoke(context, None)

    def draw(self, context):
        layout = self.layout
        layout.label(text="Edge Length", icon="CON_DISTLIMIT")
        col = layout.column(align=True)
        for label, value in Duckx_OT_EdgeLength._rows:
            _draw_value_row(col, label, value)


class DUCKX_MT_measure(Menu):
    bl_idname = "DUCKX_MT_measure"
    bl_label = "Measure"

    def draw(self, context):
        layout = self.layout
        layout.operator_context = "INVOKE_REGION_WIN"
        layout.operator(
            Duckx_OT_EdgeLength.bl_idname,
            text="Edge Length",
            icon="FIXED_SIZE",
        )
        layout.operator(
            Duckx_OT_DistanceCalculator.bl_idname,
            text="Distance",
            icon="CON_DISTLIMIT",
        )


def _draw_menu_entries(self, context):
    if context.area.type == "IMAGE_EDITOR":
        return
    layout = self.layout
    show = context.mode == "EDIT_MESH" or (
        context.mode == "OBJECT" and len(context.selected_objects) == 2
    )
    if not show:
        return
    layout.menu(
        DUCKX_MT_measure.bl_idname,
        text="Measure",
        icon="CON_DISTLIMIT",
    )


def register():
    registry.register_menu_section(
        "measure",
        "Measure",
        _draw_menu_entries,
        default_order=10,  # submenu; Edge Length / Distance live inside
        space="VIEW_3D",
    )


def unregister():
    registry.unregister_menu_section("measure")
