"""Object viewport color, wireframe toggle, and custom-prop cleanup.

Ported from ``_old/operators/objects_tools.py``.
"""

import bpy
from bpy.props import EnumProperty, FloatVectorProperty, StringProperty
from bpy.types import Operator, Menu

from ..core import registry
from ..icons import icons
from .func_core import utils_tools

props = {
    "obj_color": FloatVectorProperty(
        name="Color",
        subtype="COLOR",
        size=4,
        min=0.0,
        max=1.0,
        default=(0.0, 0.0, 0.0, 1.0),
    ),
}


class Duckx_OT_ObjectColors(Operator):
    bl_idname = "duckx_tools.object_colors"
    bl_label = "Object Colors"
    bl_options = {"REGISTER", "UNDO"}
    bl_description = "Object Colors in viewport"

    action: StringProperty(name="action")

    @classmethod
    def poll(cls, context):
        return bool(context.selected_objects)

    def execute(self, context):
        duckx_tools = context.scene.duckx_tools
        context.space_data.shading.color_type = "OBJECT"

        if self.action == "set":
            for obj in context.selected_objects:
                obj.color = duckx_tools.obj_color
        elif self.action == "select":
            active = context.active_object
            if active is None:
                return {"CANCELLED"}
            for obj in context.scene.objects:
                if utils_tools.compare_colors(obj.color, active.color):
                    obj.select_set(True)
                    context.view_layer.objects.active = obj
                else:
                    obj.select_set(False)
        elif self.action == "pick":
            active = context.active_object
            if active is None:
                return {"CANCELLED"}
            duckx_tools.obj_color = active.color
        return {"FINISHED"}


class Duckx_OT_ObjectWire(Operator):
    bl_idname = "duckx_tools.object_wire"
    bl_label = "Object Wireframe"
    bl_options = {"REGISTER", "UNDO"}
    bl_description = "Wireframe"

    action: EnumProperty(
        name="Property",
        items=(
            ("toggle", "Toggle", ""),
            ("select", "Select all", ""),
            ("showall", "Show all", ""),
            ("wire_texture", "Wire & Texture", "Toggle Textured display with wire overlay"),
        ),
    )

    @classmethod
    def poll(cls, context):
        # select / showall scan the scene and must stay clickable with empty selection.
        # toggle / wire_texture still need a selection; that is checked in execute().
        return context.mode in {"OBJECT", "EDIT_MESH"}

    def execute(self, context):
        if self.action == "toggle":
            selected = [obj for obj in context.selected_objects if obj.type == "MESH"]
            if not selected:
                self.report({"WARNING"}, "Select object(s) first")
                return {"CANCELLED"}
            for obj in selected:
                if obj.display_type != "WIRE":
                    obj.display_type = "WIRE"
                else:
                    obj.display_type = "TEXTURED"
        elif self.action == "select":
            for obj in context.scene.objects:
                if obj.display_type == "WIRE" and obj.type == "MESH":
                    obj.select_set(True)
                    context.view_layer.objects.active = obj
                else:
                    obj.select_set(False)
        elif self.action == "showall":
            for obj in context.scene.objects:
                if obj.display_type == "WIRE" and obj.type == "MESH":
                    obj.select_set(True)
                    obj.display_type = "TEXTURED"
                    context.view_layer.objects.active = obj
                else:
                    obj.select_set(False)
        elif self.action == "wire_texture":
            selected = [obj for obj in context.selected_objects if obj.type == "MESH"]
            if not selected:
                self.report({"WARNING"}, "Select object(s) first")
                return {"CANCELLED"}
            for obj in selected:
                if obj.show_wire and obj.display_type == "TEXTURED":
                    obj.show_wire = False
                else:
                    obj.display_type = "TEXTURED"
                    obj.show_wire = True
        return {"FINISHED"}


class Duckx_OT_DelCustomProp(Operator):
    bl_idname = "duckx_tools.del_custom_prop"
    bl_label = "Delete All Custom Properties"
    bl_options = {"REGISTER", "UNDO"}
    bl_description = "Delete all custom properties"

    @classmethod
    def poll(cls, context):
        return bool(context.selected_objects)

    def execute(self, context):
        obj = context.object
        if obj and obj.type == "MESH" and obj.keys():
            for prop_name in list(obj.keys()):
                del obj[prop_name]
        return {"FINISHED"}


def draw_section(self, context, layout, properties):
    active = context.active_object
    box = layout.box()
    row = box.row()
    row.label(text="Color")
    row = box.row()
    row.scale_x = 0.5
    if active:
        row.prop(context.object, "color", text="")
    row.operator(
        Duckx_OT_ObjectColors.bl_idname, text="", **icons("blender", "TRIA_RIGHT")
    ).action = "pick"
    row.prop(properties, "obj_color", text="")
    row.scale_x = 2
    row.operator(
        Duckx_OT_ObjectColors.bl_idname, text="", **icons("blender", "SHADERFX")
    ).action = "set"
    row = box.row()
    row.operator(
        Duckx_OT_ObjectColors.bl_idname, text="Select Similar Color"
    ).action = "select"

    box = layout.box()
    row = box.row()
    row.label(text="Wireframe")
    row = box.row()
    row.operator(Duckx_OT_ObjectWire.bl_idname, text="Show/Hide").action = "toggle"
    row.operator(Duckx_OT_ObjectWire.bl_idname, text="Select").action = "select"
    row = box.row()
    row.operator(
        Duckx_OT_ObjectWire.bl_idname, text="Wire & Texture"
    ).action = "wire_texture"

    box = layout.box()
    row = box.row()
    row.label(text="Properties")
    row = box.row()
    row.operator(
        Duckx_OT_DelCustomProp.bl_idname,
        text="Delete All Custom Properties",
        **icons("blender", "CON_TRANSFORM"),
    )


class DUCKX_MT_Wire(Menu):
    bl_idname = "DUCKX_MT_wire"
    bl_label = "Wire"

    def draw(self, context):
        layout = self.layout
        layout.operator_context = "INVOKE_REGION_WIN"
        layout.operator(Duckx_OT_ObjectWire.bl_idname, text="Show/Hide").action = "toggle"
        layout.operator(Duckx_OT_ObjectWire.bl_idname, text="Select").action = "select"
        layout.operator(
            Duckx_OT_ObjectWire.bl_idname, text="Wire & Texture"
        ).action = "wire_texture"


def _draw_menu_entries(self, context):
    if context.area.type == "IMAGE_EDITOR":
        return
    layout = self.layout
    show = context.mode == "EDIT_MESH" or context.mode == "OBJECT"
    if not show:
        return
    layout.menu(
        DUCKX_MT_Wire.bl_idname,
        text="Wire",
        icon="SHADING_WIRE",
    )



def register():
    registry.register_panel_section(
        "Object", draw_section, tab="MESH", expandable=True, order=40
    )
    registry.register_menu_section(
        "wire",
        "Wire",
        _draw_menu_entries,
        default_order=10,
        space="VIEW_3D",
    )


def unregister():
    registry.unregister_panel_section("Object")
    registry.unregister_menu_section("wire")
