"""Mesh edit utilities, run-script helpers, and pie-menu entries.

Ported from ``_old/operators/utilities.py``.
"""

import bmesh
import bpy
from bpy.props import BoolProperty, EnumProperty, IntProperty, StringProperty
from bpy.types import Operator

from ..core import registry
from ..icons import icons
from . import preferences as prefs
from .func_core import draw_handler, run_script, utils_tools


def _overlay_color(pr, fallback):
    use_custom = bool(pr and getattr(pr, "overlay_custom_color", False))
    return tuple(pr.overlay_frame_color) if use_custom else fallback


class Duckx_OT_AddEmpty(Operator):
    bl_idname = "duckx_tools.add_empty"
    bl_label = "Add Empty"
    bl_description = "Add an Empty Object"
    bl_options = {"REGISTER", "UNDO"}

    prefix: StringProperty(name="Prefix", default="")
    name_type: EnumProperty(
        name="Type",
        items=(
            ("COLLECTION", "Collection", ""),
            ("OBJECT", "Object", ""),
        ),
    )

    def draw(self, context):
        layout = self.layout
        col = layout.column()
        col.label(text="Name from:")
        row = col.row(align=True)
        row.prop(self, "name_type", expand=True)
        col = layout.column()
        col.prop(self, "prefix")

    def execute(self, context):
        name = ""
        if self.name_type == "COLLECTION":
            active_collection = context.view_layer.active_layer_collection
            if active_collection:
                name = active_collection.name
        else:
            active_object = context.active_object
            if active_object:
                name = active_object.name

        bpy.ops.view3d.snap_cursor_to_selected()
        if context.mode == "EDIT_MESH":
            bpy.ops.duckx_tools.orienfromselect()
            bpy.ops.object.mode_set(mode="OBJECT")
        else:
            bpy.ops.duckx_tools.orienglobal()

        bpy.ops.object.empty_add(type="ARROWS")
        empty = context.active_object
        empty.name = self.prefix + name
        bpy.ops.transform.transform(mode="ALIGN")
        return {"FINISHED"}


class Duckx_OT_ScaleZero(Operator):
    bl_idname = "duckx_tools.scale_zero"
    bl_label = "Scale to Zero"
    bl_description = "Scale selected to zero"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        obj = context.object
        return (
            obj is not None
            and obj.type == "MESH"
            and context.mode == "EDIT_MESH"
        )

    def execute(self, context):
        settings = context.scene.tool_settings
        pivot = settings.transform_pivot_point
        orient_slot = context.scene.transform_orientation_slots[0]
        orient = orient_slot.type

        if context.area.type != "IMAGE_EDITOR":
            settings.transform_pivot_point = "BOUNDING_BOX_CENTER"
            settings.use_transform_correct_face_attributes = True
            bpy.ops.transform.resize(value=(0, 0, 0))
            bpy.ops.mesh.merge(type="CENTER")
        else:
            bpy.ops.transform.resize(value=(0, 0, 0))
            bpy.ops.uv.weld()

        settings.transform_pivot_point = pivot
        orient_slot.type = orient
        return {"FINISHED"}


class Duckx_OT_CoupleMergeVertex(Operator):
    bl_idname = "duckx_tools.couple_merge_vertex"
    bl_label = "Couple Merge Vertex"
    bl_options = {"REGISTER", "UNDO"}
    bl_description = "Multiple Couple Merge Vertex \nPlease Select Vertex > 21"

    @classmethod
    def poll(cls, context):
        obj = context.object
        return (
            obj is not None
            and obj.type == "MESH"
            and context.mode == "EDIT_MESH"
            and context.tool_settings.mesh_select_mode[0]
            and obj.data.total_vert_sel > 1
        )

    def execute(self, context):
        obj = context.active_object
        me = obj.data
        bm = bmesh.from_edit_mesh(me)
        vertex_list = [
            element
            for element in bm.select_history
            if isinstance(element, bmesh.types.BMVert)
        ]
        bpy.ops.mesh.select_all(action="DESELECT")
        orient_slot = context.scene.transform_orientation_slots[0]
        for i in range(len(vertex_list)):
            if i % 2 == 0:
                vertex_list[i].select = True
            else:
                new_loc = vertex_list[i].co - vertex_list[i - 1].co
                orient = orient_slot.type
                orient_slot.type = "LOCAL"
                bpy.ops.transform.translate(value=new_loc, orient_type="LOCAL")
                bpy.ops.mesh.select_all(action="DESELECT")
                orient_slot.type = orient
        for vertex in vertex_list:
            vertex.select = True
        bpy.ops.mesh.remove_doubles()
        bmesh.update_edit_mesh(me)
        return {"FINISHED"}


class Duckx_OT_DuplicateAndSeparate(Operator):
    bl_idname = "duckx_tools.duplicate_and_separate"
    bl_label = "Duplicate and Separate"
    bl_options = {"REGISTER", "UNDO"}
    bl_description = "Duplicate selection and separate into a new object"

    @classmethod
    def poll(cls, context):
        obj = context.object
        if obj is None or obj.type != "MESH" or context.mode != "EDIT_MESH":
            return False
        data = obj.data
        return (
            data.total_vert_sel > 0
            or data.total_edge_sel > 0
            or data.total_face_sel > 0
        )

    def execute(self, context):
        bpy.ops.mesh.duplicate_move()
        bpy.ops.mesh.separate(type="SELECTED")
        bpy.ops.object.editmode_toggle()
        obj = context.object
        utils_tools.deselect_objects_by_name(obj.name)
        for selected in context.selected_objects:
            context.view_layer.objects.active = selected
        return {"FINISHED"}


class Duckx_OT_OriginFromSelection(Operator):
    bl_idname = "duckx_tools.origin_from_selection"
    bl_label = "Origin from Selection"
    bl_options = {"REGISTER", "UNDO"}
    bl_description = "Set Object Origin to Selection"

    orien: BoolProperty(name="Orient from Selection", default=False)

    @classmethod
    def poll(cls, context):
        obj = context.object
        return (
            obj is not None
            and obj.type == "MESH"
            and context.mode == "EDIT_MESH"
        )

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self)

    def draw(self, context):
        self.layout.prop(self, "orien")

    def execute(self, context):
        settings = context.scene.tool_settings
        if self.orien:
            bpy.ops.duckx_tools.orienfromselect()
            settings.use_transform_data_origin = True
        bpy.ops.view3d.snap_cursor_to_selected()
        bpy.ops.object.editmode_toggle()
        bpy.ops.transform.transform(mode="ALIGN")
        settings.use_transform_data_origin = False
        bpy.ops.object.origin_set(type="ORIGIN_CURSOR", center="MEDIAN")
        context.scene.transform_orientation_slots[0].type = "LOCAL"
        return {"FINISHED"}


class Duckx_OT_BoundaryTools(Operator):
    bl_idname = "duckx_tools.boundary_tools"
    bl_label = "Boundary Tools"
    bl_options = {"REGISTER", "UNDO"}
    bl_description = (
        "Select Boundary Vertices - Press 1: Select, 2: Mark Sharp, "
        "3: Clear Sharp, ESC: Cancel"
    )

    action: EnumProperty(
        name="Action",
        items=(
            ("SELECT", "Select", "Select Boundary Vertices"),
            ("MARK_SHARP", "Mark Sharp", "Mark Boundary Vertices as Sharp"),
            ("CLEAR_SHARP", "Clear Sharp", "Clear Sharp Mark from Boundary Vertices"),
        ),
        default="SELECT",
    )

    @classmethod
    def poll(cls, context):
        obj = context.object
        return (
            obj is not None
            and obj.type == "MESH"
            and context.mode == "EDIT_MESH"
        )

    def modal(self, context, event):
        context.area.header_text_set(
            "Boundary Tools - Press [1]: Select, [2]: Mark Sharp, "
            "[3]: Clear Sharp, ESC: Cancel"
        )
        pr = prefs.get_prefs()
        if pr and pr.overlay_boundary_tools:
            draw_handler.draw_handler_start(
                color=_overlay_color(pr, (0, 1, 1, 1)),
                thickness=pr.overlay_frame_thickness,
                margin=pr.overlay_frame_margin,
            )

        if event.type in {"LEFTMOUSE", "RIGHTMOUSE", "ESC"}:
            context.area.header_text_set(None)
            draw_handler.draw_handler_stop()
            return {"CANCELLED"}

        if event.value == "PRESS" and event.type in {"ONE", "TWO", "THREE"}:
            self.action = {
                "ONE": "SELECT",
                "TWO": "MARK_SHARP",
                "THREE": "CLEAR_SHARP",
            }[event.type]
            self.execute_action(context)
            context.area.header_text_set(None)
            draw_handler.draw_handler_stop()
            return {"FINISHED"}

        return {"PASS_THROUGH"}

    def execute_action(self, context):
        if not (context.object and context.object.type == "MESH"):
            self.report({"WARNING"}, "No mesh object selected")
            draw_handler.draw_handler_stop()
            return
        if context.mode != "EDIT_MESH":
            self.report({"WARNING"}, "Must be in Edit Mode")
            draw_handler.draw_handler_stop()
            return

        if self.action == "SELECT":
            bpy.ops.mesh.region_to_loop()
            self.report({"INFO"}, "Boundary vertices selected")
        elif self.action == "MARK_SHARP":
            bpy.ops.mesh.region_to_loop()
            bpy.ops.mesh.mark_sharp()
            self.report({"INFO"}, "Boundary edges marked sharp")
        elif self.action == "CLEAR_SHARP":
            bpy.ops.mesh.region_to_loop()
            bpy.ops.mesh.mark_sharp(clear=True)
            self.report({"INFO"}, "Sharp marks cleared from boundary edges")
        draw_handler.draw_handler_stop()

    def invoke(self, context, event):
        draw_handler.draw_handler_clear_all()
        context.window_manager.modal_handler_add(self)
        return {"RUNNING_MODAL"}

    def execute(self, context):
        draw_handler.draw_handler_stop()
        draw_handler.draw_handler_clear_all()
        self.execute_action(context)
        return {"FINISHED"}

    def draw(self, context):
        row = self.layout.row(align=True)
        row.prop(self, "action", expand=True)


class Duckx_OT_InvertInLooseParts(Operator):
    bl_idname = "duckx_tools.invert_in_loose_parts"
    bl_label = "Invert In Loose Parts"
    bl_options = {"REGISTER", "UNDO"}
    bl_description = "Invert selection In Loose Parts"

    @classmethod
    def poll(cls, context):
        obj = context.object
        return (
            obj is not None
            and obj.type == "MESH"
            and context.mode == "EDIT_MESH"
        )

    def execute(self, context):
        obj = context.edit_object
        me = obj.data
        bm = bmesh.from_edit_mesh(me)

        bm.verts.ensure_lookup_table()
        bm.edges.ensure_lookup_table()
        bm.faces.ensure_lookup_table()

        select_mode = context.tool_settings.mesh_select_mode[:]

        if select_mode[0]:
            elements = bm.verts
        elif select_mode[1]:
            elements = bm.edges
        else:
            elements = bm.faces

        original_selection = [el for el in elements if el.select]

        bpy.ops.mesh.select_all(action="SELECT")
        all_selected_elements = [el for el in elements if el.select]

        bpy.ops.mesh.select_all(action="DESELECT")
        for element in original_selection:
            element.select = True

        bpy.ops.mesh.select_linked(delimit={"NORMAL"})
        bpy.ops.mesh.hide(unselected=True)

        bpy.ops.mesh.select_all(action="DESELECT")
        for element in original_selection:
            if not element.hide:
                element.select = True

        bpy.ops.mesh.select_all(action="INVERT")

        inverted_selection = [
            el for el in elements if el.select and not el.hide
        ]

        bpy.ops.mesh.reveal()
        bpy.ops.mesh.select_all(action="SELECT")
        for element in all_selected_elements:
            element.select = True

        bpy.ops.mesh.hide(unselected=True)

        bpy.ops.mesh.select_all(action="DESELECT")
        for element in inverted_selection:
            if not element.hide:
                element.select = True

        bmesh.update_edit_mesh(me)
        return {"FINISHED"}


class Duckx_OT_RemoveLoopRing(Operator):
    bl_idname = "duckx_tools.remove_loop_ring"
    bl_label = "Remove Loop Ring"
    bl_options = {"REGISTER", "UNDO"}
    bl_description = "Grow selection, then select loop/ring (optionally dissolve)"

    action: EnumProperty(
        name="Property",
        items=(
            ("loop", "Loop", ""),
            ("ring", "Ring", ""),
            ("loop_ring", "Loop Ring", ""),
        ),
    )
    loop: IntProperty(name="Loop", default=100, min=0)
    delete: BoolProperty(name="Delete", default=False)

    def execute(self, context):
        for _ in range(self.loop):
            bpy.ops.mesh.select_next_item()

        if self.action == "loop":
            bpy.ops.mesh.loop_multi_select(ring=False)
        elif self.action == "ring":
            bpy.ops.mesh.loop_multi_select(ring=True)
        elif self.action == "loop_ring":
            bpy.ops.mesh.loop_multi_select(ring=False)
            bpy.ops.mesh.loop_multi_select(ring=True)

        if self.delete:
            mode = context.tool_settings.mesh_select_mode[:]
            if mode[0]:
                bpy.ops.mesh.dissolve_verts()
            elif mode[1]:
                bpy.ops.mesh.dissolve_edges()
            elif mode[2]:
                bpy.ops.mesh.dissolve_faces()

        return {"FINISHED"}


class Duckx_OT_CorrectFace(Operator):
    bl_idname = "duckx_tools.correct_face_attributes"
    bl_label = "Correct face attributes"
    bl_description = "Toggle Correct Face Attributes (+ optional overlay)"

    def execute(self, context):
        settings = context.scene.tool_settings
        draw_handler.draw_handler_clear_all()
        if settings.use_transform_correct_face_attributes:
            settings.use_transform_correct_face_attributes = False
            draw_handler.draw_handler_stop()
        else:
            settings.use_transform_correct_face_attributes = True
            pr = prefs.get_prefs()
            if pr and pr.overlay_correct_face_att:
                draw_handler.draw_handler_start(
                    color=_overlay_color(pr, (203 / 255, 111 / 255, 255 / 255, 1)),
                    thickness=pr.overlay_frame_thickness,
                    margin=pr.overlay_frame_margin,
                )
        return {"FINISHED"}


class Duckx_OT_DeleteLooseParts(Operator):
    bl_idname = "duckx_tools.delete_loose_parts"
    bl_label = "Delete Loose Parts"
    bl_description = "Grow linked selection and delete faces"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        for _ in range(3):
            bpy.ops.mesh.select_linked(delimit={"NORMAL"})
            bpy.ops.mesh.select_more()
        bpy.ops.mesh.delete(type="FACE")
        return {"FINISHED"}


class Duckx_OT_RunScript(Operator):
    bl_idname = "duckx_tools.run_script"
    bl_label = "Run Script"
    bl_options = {"REGISTER", "UNDO"}

    file_name: StringProperty(name="File")

    def execute(self, context):
        try:
            run_script.run_text_block_by_exec(self.file_name)
        except Exception as exc:
            self.report({"ERROR"}, f"{exc}")
            return {"CANCELLED"}
        return {"FINISHED"}


class Duckx_OT_ConsoleCommand(Operator):
    bl_idname = "duckx_tools.console_command"
    bl_label = "Console Command"
    bl_options = {"REGISTER", "UNDO"}
    bl_description = "Type Command"

    cc: StringProperty(name="Command")

    def execute(self, context):
        if self.cc != "test":
            self.report({"INFO"}, "Wrong Command")
        return {"FINISHED"}

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self)


def draw_correct_face(self, context, layout, props):
    """Always-visible toggle above the tab strip (matches old main panel)."""
    settings = context.scene.tool_settings
    row = layout.row(align=True)
    row.scale_y = 1.5
    active = settings.use_transform_correct_face_attributes
    row.operator(
        Duckx_OT_CorrectFace.bl_idname,
        text="Correct Face",
        icon="UV",
        depress=active,
    )
    if active:
        row.prop(
            settings,
            "use_transform_correct_keep_connected",
            text="",
            icon="LINKED",
        )


def draw_add_empty(self, context, layout, props):
    layout.operator(
        Duckx_OT_AddEmpty.bl_idname,
        text="Add Empty",
        **icons("blender", "EMPTY_ARROWS"),
    )


def draw_edit_helpers(self, context, layout, props):
    row = layout.row(align=True)
    col = row.column(align=True)
    col.operator(
        Duckx_OT_ScaleZero.bl_idname,
        text="Scale 0",
        **icons("blender", "DOT"),
    )
    col.operator(Duckx_OT_CoupleMergeVertex.bl_idname, text="Couple Merge Vertex")
    col = row.column(align=True)
    col.operator(
        Duckx_OT_DuplicateAndSeparate.bl_idname,
        text="Dup & Sep",
        **icons("blender", "DUPLICATE"),
    )
    col.operator(Duckx_OT_OriginFromSelection.bl_idname, text="Origin From Select")


def draw_boundary(self, context, layout, props):
    row = layout.row(align=True)
    col = row.column(align=True)
    op = col.operator(
        Duckx_OT_BoundaryTools.bl_idname,
        text="Boundary Tools",
        **icons("blender", "MESH_PLANE"),
    )
    op.action = "SELECT"
    col.operator(
        Duckx_OT_InvertInLooseParts.bl_idname,
        text="Invert In Loose Parts",
        **icons("blender", "MOD_EXPLODE"),
    )


def draw_run_script(self, context, layout, props):
    box = layout.box()
    row = box.row()
    row.label(text="Scripts")
    col = box.column(align=True)
    for text in bpy.data.texts:
        col.operator(
            Duckx_OT_RunScript.bl_idname, text=text.name
        ).file_name = text.name


def draw_console(self, context, layout, props):
    layout.operator(
        Duckx_OT_ConsoleCommand.bl_idname,
        text="Run Command",
        **icons("blender", "CONSOLE"),
    )


def _draw_correct_face_menu(self, context):
    if context.area.type == "IMAGE_EDITOR":
        return
    settings = context.scene.tool_settings
    icon = (
        "CHECKBOX_HLT"
        if settings.use_transform_correct_face_attributes
        else "CHECKBOX_DEHLT"
    )
    self.layout.operator(
        Duckx_OT_CorrectFace.bl_idname,
        text="Correct Face",
        icon=icon,
    )


def _draw_scale_zero_menu(self, context):
    layout = self.layout
    if context.area.type == "IMAGE_EDITOR":
        layout.operator(
            Duckx_OT_ScaleZero.bl_idname,
            text="A Scale Zero",
            icon="DECORATE",
        )
        return
    if context.mode != "EDIT_MESH":
        return
    layout.operator(
        Duckx_OT_ScaleZero.bl_idname,
        text="A Scale 0",
        icon="DECORATE",
    )


def _draw_boundary_sharp_menu(self, context):
    if context.area.type == "IMAGE_EDITOR" or context.mode != "EDIT_MESH":
        return
    self.layout.operator(
        Duckx_OT_BoundaryTools.bl_idname,
        text="Boundary Sharp",
        icon="MATPLANE",
    )


def _draw_delete_loose_menu(self, context):
    if context.area.type == "IMAGE_EDITOR" or context.mode != "EDIT_MESH":
        return
    self.layout.operator(
        Duckx_OT_DeleteLooseParts.bl_idname,
        text="Delete Loose Part",
        icon="PANEL_CLOSE",
    )


def _draw_remove_ring_loop_menu(self, context):
    if context.area.type == "IMAGE_EDITOR" or context.mode != "EDIT_MESH":
        return
    self.layout.operator_menu_enum(
        Duckx_OT_RemoveLoopRing.bl_idname,
        property="action",
        text="Remove Ring Loop",
        icon="PANEL_CLOSE",
    )


def _draw_couple_merge_menu(self, context):
    if context.area.type == "IMAGE_EDITOR" or context.mode != "EDIT_MESH":
        return
    layout = self.layout
    layout.operator(
        Duckx_OT_CoupleMergeVertex.bl_idname,
        text="Couple Merge Vertex",
        **icons("blender", "AUTOMERGE_ON"),
    )


def _draw_menu_footer(self, context):
    """Always drawn last in DuckXMenu (via registry menu footer)."""
    layout = self.layout
    layout.separator()
    layout.operator(
        Duckx_OT_ConsoleCommand.bl_idname,
        text="Console",
        icon="CONSOLE",
    )


_PANEL_SECTIONS = (
    ("Correct Face", draw_correct_face, None, False, -5, True),
    ("Add Empty", draw_add_empty, "MESH", False, 5, False),
    ("Edit Helpers", draw_edit_helpers, "MESH", False, 15, False),
    ("Boundary", draw_boundary, "MESH", False, 18, False),
    ("Run Script", draw_run_script, "UTIL", True, 0, False),
    ("Console", draw_console, "UTIL", True, 10, False),
)

# (id, label, draw_fn, default_order, space hint for Settings)
_MENU_SECTIONS = (
    ("correct_face", "Correct Face", _draw_correct_face_menu, 50, "VIEW_3D"),
    ("scale_zero", "A Scale 0 / Zero", _draw_scale_zero_menu, 60, None),
    ("boundary_sharp", "Boundary Sharp", _draw_boundary_sharp_menu, 70, "VIEW_3D"),
    ("delete_loose", "Delete Loose Part", _draw_delete_loose_menu, 80, "VIEW_3D"),
    ("remove_ring_loop", "Remove Ring Loop", _draw_remove_ring_loop_menu, 90, "VIEW_3D"),
    ("couple_merge", "Couple Merge Vertex", _draw_couple_merge_menu, 100, "VIEW_3D"),
)


def register():
    for label, draw_fn, tab, expandable, order, always in _PANEL_SECTIONS:
        registry.register_panel_section(
            label,
            draw_fn,
            tab=tab or "MESH",
            expandable=expandable,
            order=order,
            always=always,
        )
    for section_id, label, draw_fn, order, space in _MENU_SECTIONS:
        registry.register_menu_section(
            section_id, label, draw_fn, default_order=order, space=space
        )
    registry.register_menu_footer(_draw_menu_footer)


def unregister():
    registry.unregister_menu_footer(_draw_menu_footer)
    for section_id, *_ in _MENU_SECTIONS:
        registry.unregister_menu_section(section_id)
    for label, *_ in _PANEL_SECTIONS:
        registry.unregister_panel_section(label)
