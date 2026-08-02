"""Convex hull / box-from-mesh / mesh-to-box tools.

Ported from ``_old/operators/shape_tools.py``.

Note: ``Duckx_OT_ConvexTools`` still calls ``duckx_tools.merge_by_size``,
which is not ported yet (``_old/operators/merge_tools.py``).
"""

import bpy
from bpy.props import BoolProperty, FloatProperty
from bpy.types import Operator

from ..core import registry
from ..icons import icons
from .func_core import utils_tools


def _active_collection_name(context):
    lc = context.view_layer.active_layer_collection
    if lc is None:
        return "Collection"
    return lc.collection.name


class Duckx_OT_ConvexTools(Operator):
    bl_idname = "duckx_tools.convex_tools"
    bl_label = "Convex X"
    bl_options = {"REGISTER", "UNDO"}
    bl_description = "Make Convex from Object"

    wire: BoolProperty(name="Wire", default=True)
    decimate: FloatProperty(
        name="Decimate Ratio", min=0, max=1, default=0.15, step=0.1, precision=4
    )
    face: FloatProperty(
        name="Face Ratio", min=0, max=1, default=1, step=0.001, precision=4
    )
    edge: FloatProperty(
        name="Edge Ratio", min=0, max=1, default=1, step=0.001, precision=4
    )

    @classmethod
    def poll(cls, context):
        obj = context.object
        return (
            obj is not None
            and obj.type == "MESH"
            and context.active_object is not None
            and len(context.selected_objects) > 0
        )

    def execute(self, context):
        obj = context.object
        obj.show_wire = bool(self.wire)

        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.mesh.convex_hull()
        bpy.ops.object.modifier_add(type="DECIMATE")
        bpy.ops.mesh.convex_hull()
        bpy.ops.duckx_tools.merge_by_size(action="face", size=1 - self.face)
        bpy.ops.mesh.convex_hull()
        bpy.ops.duckx_tools.merge_by_size(action="edge", size=1 - self.edge)
        obj.modifiers["Decimate"].ratio = self.decimate
        bpy.ops.mesh.quads_convert_to_tris(quad_method="BEAUTY", ngon_method="BEAUTY")
        bpy.ops.mesh.convex_hull()
        obj.modifiers["Decimate"].use_collapse_triangulate = True
        bpy.ops.object.mode_set(mode="OBJECT")
        bpy.ops.object.convert(target="MESH")
        context.object.name = "UCX_" + _active_collection_name(context)
        return {"FINISHED"}


class Duckx_OT_BoxFromMesh(Operator):
    bl_idname = "duckx_tools.box_from_mesh"
    bl_label = "Box From Mesh"
    bl_options = {"REGISTER", "UNDO"}
    bl_description = "Create Box from Mesh"

    @classmethod
    def poll(cls, context):
        obj = context.object
        return (
            obj is not None
            and obj.type == "MESH"
            and context.active_object is not None
            and len(context.selected_objects) > 0
        )

    def execute(self, context):
        obj = context.active_object
        if obj and obj.type == "MESH" and context.mode == "EDIT_MESH":
            name = context.object.name
            bpy.ops.mesh.duplicate_move(MESH_OT_duplicate={"mode": 1})
            bpy.ops.mesh.separate(type="SELECTED")
            bpy.ops.object.mode_set(mode="OBJECT")
            utils_tools.deselect_object_by_name(name)
            selected = context.selected_objects
            context.view_layer.objects.active = selected[0]
            bpy.ops.object.mode_set(mode="EDIT")
            bpy.ops.mesh.separate(type="LOOSE")
            bpy.ops.object.mode_set(mode="OBJECT")
        elif obj and obj.type == "MESH" and context.mode == "OBJECT":
            bpy.ops.object.duplicate_move(
                OBJECT_OT_duplicate={"linked": False, "mode": "TRANSLATION"}
            )

        objs = utils_tools.objects_to_list()
        for obj_name in objs:
            utils_tools.select_object_by_name(obj_name)
            utils_tools.select_face_by_size("L")
            bpy.ops.duckx_tools.orienfromselect()
            bpy.ops.object.mode_set(mode="OBJECT")
            bpy.ops.object.origin_set(type="ORIGIN_GEOMETRY", center="BOUNDS")
            context.scene.tool_settings.use_transform_data_origin = True
            bpy.ops.transform.transform(mode="ALIGN", orient_type="Face")
            bpy.ops.object.origin_set(type="ORIGIN_GEOMETRY", center="BOUNDS")
            context.scene.tool_settings.use_transform_data_origin = False

            bpy.ops.view3d.snap_cursor_to_selected()
            src = context.object
            lo = src.location.copy()
            ro = src.rotation_euler.copy()
            di = src.dimensions.copy()
            bpy.ops.mesh.primitive_cube_add()
            box = context.object
            box.location = lo
            box.rotation_euler = ro
            box.dimensions = di
            bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
            box.name = "UBX_" + _active_collection_name(context)
            bpy.ops.object.select_all(action="DESELECT")
            utils_tools.select_object_by_name(obj_name)
            bpy.ops.object.delete(use_global=False)
            bpy.ops.duckx_tools.orienglobal()
        return {"FINISHED"}


class Duckx_OT_MeshToBox(Operator):
    bl_idname = "duckx_tools.mesh_to_box_operator"
    bl_label = "Mesh to Box"
    bl_options = {"REGISTER", "UNDO"}
    bl_description = "Convert Mesh To Box"

    box_offset: FloatProperty(
        name="Box Offset", min=0, max=1, default=0.0001, step=0.0001, precision=4
    )
    remove_doubles: FloatProperty(
        name="Remove Doubles", min=0, max=1, default=0.0002, step=0.0001, precision=4
    )
    fill_hole: BoolProperty(name="Fill Hole", default=True)

    @classmethod
    def poll(cls, context):
        return (
            context.mode == "EDIT_MESH"
            and context.active_object is not None
            and len(context.selected_objects) > 0
        )

    def execute(self, context):
        pivot = context.scene.tool_settings.transform_pivot_point
        orient = context.scene.transform_orientation_slots[0].type

        main_object = context.active_object
        bpy.ops.mesh.separate(type="SELECTED")
        utils_tools.deselect_object_by_name(main_object.name)
        selected = context.selected_objects
        utils_tools.select_object_by_name(selected[0].name)
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.object.mode_set(mode="OBJECT")
        sub_object = context.active_object

        utils_tools.select_face_by_size("L")
        bpy.ops.duckx_tools.orienfromselect()
        bpy.ops.object.mode_set(mode="OBJECT")
        bpy.ops.object.origin_set(type="ORIGIN_GEOMETRY", center="BOUNDS")
        context.scene.tool_settings.use_transform_data_origin = True
        bpy.ops.transform.transform(mode="ALIGN", orient_type="Face")
        bpy.ops.object.origin_set(type="ORIGIN_GEOMETRY", center="BOUNDS")
        context.scene.tool_settings.use_transform_data_origin = False
        bpy.ops.view3d.snap_cursor_to_selected()

        src = context.object
        lo = src.location.copy()
        ro = src.rotation_euler.copy()
        di = src.dimensions.copy()
        bpy.ops.mesh.primitive_cube_add()
        box = context.object
        box.location = lo
        box.rotation_euler = ro
        box.dimensions = di
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        box.name = "UBX_" + _active_collection_name(context)
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.transform.shrink_fatten(
            value=self.box_offset, use_even_offset=True, mirror=True
        )
        bpy.ops.object.mode_set(mode="OBJECT")

        bpy.ops.object.select_all(action="DESELECT")
        utils_tools.select_object_by_name(sub_object.name)
        bpy.ops.object.modifier_add(type="BOOLEAN")
        context.object.modifiers["Boolean"].object = box
        context.object.modifiers["Boolean"].operation = "INTERSECT"
        if self.fill_hole:
            context.object.modifiers["Boolean"].use_self = True

        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.mesh.edge_split(type="EDGE")
        context.scene.tool_settings.transform_pivot_point = "INDIVIDUAL_ORIGINS"
        context.scene.transform_orientation_slots[0].type = "NORMAL"
        context.scene.tool_settings.use_transform_correct_face_attributes = True
        bpy.ops.transform.resize(value=(20, 20, 20))
        bpy.ops.object.mode_set(mode="OBJECT")
        bpy.ops.object.convert(target="MESH")
        bpy.ops.object.select_all(action="DESELECT")
        utils_tools.select_object_by_name(box.name)
        bpy.ops.object.delete(use_global=False)
        utils_tools.select_object_by_name(sub_object.name)
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.mesh.remove_doubles(threshold=self.remove_doubles)
        bpy.ops.object.mode_set(mode="OBJECT")
        utils_tools.select_object_by_name(main_object.name)
        bpy.ops.object.join()
        bpy.ops.object.mode_set(mode="EDIT")

        context.scene.tool_settings.transform_pivot_point = pivot
        context.scene.transform_orientation_slots[0].type = orient
        return {"FINISHED"}


def draw_section(self, context, layout, properties):
    row = layout.row(align=True)
    row.scale_y = 1.5
    row.scale_x = 5
    row.operator(
        Duckx_OT_ConvexTools.bl_idname, text="", **icons("blender", "MESH_ICOSPHERE")
    )
    row.operator(
        Duckx_OT_BoxFromMesh.bl_idname, text="", **icons("blender", "MESH_CUBE")
    )
    row.operator(Duckx_OT_MeshToBox.bl_idname, text="Mesh to box")


def register():
    registry.register_panel_section(
        "Shape", draw_section, tab="MESH", expandable=True, order=35
    )


def unregister():
    registry.unregister_panel_section("Shape")
