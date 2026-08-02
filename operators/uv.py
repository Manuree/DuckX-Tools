import bpy
import bmesh
from bpy.types import (Context, Event, Operator)
from bpy.props import (EnumProperty, PointerProperty, StringProperty, FloatVectorProperty, FloatProperty, IntProperty, BoolProperty)
from bpy_extras import view3d_utils

from . import preferences as prefs
from .func_core import uv_tools, draw_handler
from ..icons import icons
import math
import random
import time

from ..core import registry


class Duckx_OT_UVMapManager(Operator):
    bl_idname = "duckx_tools.uv_map_manager"
    bl_label = "UV Map"
    bl_description = "CLICK for Active UVMaps \nSHIFT CLICK for rename \nCTRL CLICK for New \nALT CLICK for remove UV Map"

    action : StringProperty(name="Action")

    old_name: StringProperty()  # เพิ่ม property เก็บชื่อเดิม

    @classmethod
    def poll(cls, context):
        selected_objects = context.selected_objects

        # Check if any objects are selected
        if not selected_objects:
            return False

        # Check if the active object is a mesh or a curve
        active_object = context.active_object
        if active_object and (active_object.type == 'MESH' or active_object.type == 'CURVE'):
            return True

        return False

    def invoke(self, context, event):
        action = self.action.split(':>')
        objs = context.selected_objects
        active_object = context.active_object
        if event.shift:
            self.action = f"uvrename:>{action[1]}:>{action[2]}"
            # เก็บชื่อเดิมไว้
            if active_object.data.uv_layers:

                target_index = int(action[1])
                self.old_name = context.active_object.data.uv_layers[target_index].name
                for obj in objs:
                    if obj.type == "MESH":
                        obj.data.uv_layers.active_index = target_index
                wm = context.window_manager
                return wm.invoke_props_dialog(self)
            else:
                self.report({'WARNING'}, "UV Is not available")
                return {'CANCELLED'}
        elif event.alt:
            bpy.ops.duckx_tools.delete_uvmap('INVOKE_DEFAULT', action=self.action)
            return self.execute(context)
        elif event.ctrl:
            self.action = "uvnew"
            return self.execute(context)
        else:
            return self.execute(context)

    def draw(self, context):
        layout = self.layout
        row = layout.row()
        uvmaps = context.active_object.data.uv_layers
        for uvmap in uvmaps:
            if context.active_object.data.uv_layers.active.name == uvmap.name:
                row.prop(uvmap, "name", text="")


    def execute(self, context):
        action = self.action.split(':>')
        objs = context.selected_objects
        active_object = context.active_object
        print(action)

        if action[0] == "uvactive":
            for obj in objs:
                if obj.type == "MESH":
                    obj.data.uv_layers.active_index = int(action[1])
                    for uv_layer in obj.data.uv_layers:
                        if uv_layer.name == action[2]:
                            uv_layer.active_render = True
                            break

        elif action[0] == "uvnew":
            # ตรวจลิมิต 8 UV maps ต่อ object แยกทีละตัว (ไม่ใช่แค่ active_object)
            # เพราะ Blender บังคับสูงสุด 8 UV maps ต่อ mesh เสมอ และ
            # uv_layers.new() จะคืนค่า None แบบเงียบ ๆ (ไม่ raise) ถ้าเกินลิมิต
            skipped = []
            for obj in objs:
                if obj.type != "MESH":
                    continue
                if len(obj.data.uv_layers) >= 8:
                    skipped.append(obj.name)
                    continue
                new_uv_layer = obj.data.uv_layers.new(name=f"UV{len(obj.data.uv_layers)+1}")
                if new_uv_layer is None:
                    skipped.append(obj.name)
                    continue
                obj.data.uv_layers.active = new_uv_layer
                print(f"New UV Map created: {new_uv_layer.name}")
            if skipped:
                self.report({'WARNING'}, "Cannot add more than 8 UV maps: " + ", ".join(skipped))

        elif action[0] == "uvrename":
            # เก็บชื่อ UV Map ของ uv_layer ที่ active อยู่
            new_name = active_object.data.uv_layers.active.name  # เพิ่ม .name ตรงนี้
            target_index = int(action[1])
            for obj in objs:
                if obj.type == "MESH":
                    if len(obj.data.uv_layers) > target_index:
                        obj.data.uv_layers[target_index].name = new_name
                        print(f"UV Map at index {target_index} renamed to: {new_name}")


        obj = bpy.context.active_object
        bpy.data.objects[obj.name].select_set(True)
        return {'FINISHED'}

    def cancel(self, context):
        # เมื่อกด cancel ให้คืนค่าชื่อเดิม
        action = self.action.split(':>')
        target_index = int(action[1])
        objs = context.selected_objects
        for obj in objs:
            if obj.type == "MESH":
                if len(obj.data.uv_layers) > target_index:
                    obj.data.uv_layers[target_index].name = self.old_name
        return None

class Duckx_OT_DeleteUVMap(bpy.types.Operator):
    bl_idname = "duckx_tools.delete_uvmap"
    bl_label = "Delele UV Map by Name"
    bl_options = {'REGISTER', 'UNDO'}

    action : StringProperty(name="Action")

    def invoke(self, context, event):
        # เรียก popup ยืนยัน
        return context.window_manager.invoke_confirm(self, event)

    def execute(self, context):
        action = self.action.split(':>')
        objs = context.selected_objects
        print("Deleting UV Map:", action)
        for obj in objs:
            if obj.type == "MESH":
                for uv_layer in obj.data.uv_layers:
                    if uv_layer.name == action[2]:
                        obj.data.uv_layers.remove(uv_layer)
        obj = bpy.context.active_object
        bpy.data.objects[obj.name].select_set(True)
        return {'FINISHED'}

class Duckx_OT_InvertSeam(Operator):
    bl_idname = "duckx_tools.invert_seam"
    bl_label = "Invert Seam"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_icon = "SHADERFX"
    bl_options = {"REGISTER", "UNDO"}
    bl_description = "Invert UV seam from edge selected"

    @classmethod
    def poll(cls, context):
        return (context.object is not None and
                context.object.type == 'MESH' and
                context.mode == 'EDIT_MESH')

    def execute(self, context):
        obj = context.edit_object
        me = obj.data

        bm = bmesh.from_edit_mesh(me)
        bm.faces.ensure_lookup_table()  # Ensure face data is updated

        for edge in bm.edges:
            if edge.select:
                edge.seam = not edge.seam


        bmesh.update_edit_mesh(me)
        return {'FINISHED'}

class Duckx_OT_UVControl(Operator):
    bl_idname = "duckx_tools.uv_control"
    bl_label = "UV Control"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_icon = "SHADERFX"
    bl_options = {"REGISTER", "UNDO"}
    bl_description = (
        "UV Control modal: Q/E ±90°, R free rotate, G grab, Esc exit. "
        "[SHIFT] selected only"
    )

    start_modal: bpy.props.BoolProperty(default=False)
    angle : FloatProperty(name="Angle")
    islands = True
    grab_sensitivity = 0.002
    rotate_sensitivity = 0.5  # degrees per pixel (fallback when pivot not on screen)

    @classmethod
    def poll(cls, context):
        return (context.object is not None and
                context.object.type == 'MESH' and
                context.mode == 'EDIT_MESH')

    def _init_grab_state(self):
        self.grab_mode = False
        self.rotate_mode = False
        self.grab_snapshot = None
        self.grab_selected_faces = set()
        self.grab_start_mouse = (0, 0)
        self.grab_use_selected_only = False
        self.grab_shift = False
        self.grab_screen_to_uv = None  # 2x2 row-major: maps screen delta -> UV delta
        self.rotate_pivot_uv = (0.5, 0.5)
        self.rotate_pivot_screen = None  # (x, y) or None → use mouse-X fallback
        self.rotate_start_angle = 0.0  # radians (screen polar) or unused in fallback
        self.rotate_angle_sign = -1.0  # VIEW_3D matches Q/E flip

    def _begin_modal(self, context):
        """Enter UV Control modal (shared by invoke and execute/menu EXEC path)."""
        self._init_grab_state()
        # Menu/panel click can land on empty viewport space and would exit instantly.
        self._ignore_exit_until = time.monotonic() + 0.25

        if context.area and context.area.type != 'IMAGE_EDITOR':
            bpy.ops.mesh.select_mode(type='FACE')

        context.window_manager.modal_handler_add(self)
        draw_handler.draw_handler_stop()

        pr = prefs.get_prefs()
        if pr and pr.overlay_uv_control:
            use_custom = bool(getattr(pr, "overlay_custom_color", False))
            color = tuple(pr.overlay_frame_color) if use_custom else (0.890196, 0.207843, 0.301961, 1)
            draw_handler.draw_handler_start(
                color=color,
                thickness=pr.overlay_frame_thickness,
                margin=pr.overlay_frame_margin,
            )
        self._set_header(context)
        return {'RUNNING_MODAL'}

    def invoke(self, context, event):
        if context.area.type == 'IMAGE_EDITOR':
            return self._apply_rotation(context)
        if self.start_modal:
            return self._begin_modal(context)
        if event.shift:
            self.islands = False
        return self._apply_rotation(context)

    def _select_mouse_type(self, context):
        try:
            return context.preferences.inputs.select_mouse  # 'LEFT' or 'RIGHT'
        except Exception:
            return 'LEFT'

    def _is_select_click(self, context, event):
        select_mouse = self._select_mouse_type(context)
        return (
            (select_mouse == 'LEFT' and event.type == 'LEFTMOUSE') or
            (select_mouse == 'RIGHT' and event.type == 'RIGHTMOUSE')
        )

    def _set_header(self, context):
        if self.grab_mode:
            scope = "Selected" if self.grab_use_selected_only else "Island"
            context.area.header_text_set(
                f"UV Grab [{scope}] — Move mouse | Hold Shift: selected only | Click: confirm | Esc: cancel"
            )
        elif self.rotate_mode:
            scope = "Selected" if self.grab_use_selected_only else "Island"
            context.area.header_text_set(
                f"UV Rotate [{scope}] — Move mouse | Hold Shift: selected only | Click: confirm | Esc: cancel"
            )
        else:
            context.area.header_text_set(
                "UV Control — [Q]-90°  [E]+90°  [R] Rotate  [G] Grab  (Shift = selected only)  [Esc] Exit"
            )

    def _finish_modal(self, context):
        context.area.header_text_set(None)
        draw_handler.draw_handler_stop()
        return {'FINISHED'}

    @staticmethod
    def _screen_to_uv_matrix_from_face(context, obj, face, uv_layer):
        """Build a 2x2 matrix mapping screen-pixel delta -> UV delta so texture follows the mouse.

        Returns ((a, b), (c, d)) or None when the face is degenerate / edge-on.
        """
        region = context.region
        rv3d = context.region_data
        if region is None or rv3d is None or len(face.loops) < 3:
            return None

        mw = obj.matrix_world
        loops = list(face.loops)
        n = len(loops)

        for i0 in range(n - 2):
            for i1 in range(i0 + 1, n - 1):
                for i2 in range(i1 + 1, n):
                    p0 = mw @ loops[i0].vert.co
                    p1 = mw @ loops[i1].vert.co
                    p2 = mw @ loops[i2].vert.co
                    uv0 = loops[i0][uv_layer].uv
                    uv1 = loops[i1][uv_layer].uv
                    uv2 = loops[i2][uv_layer].uv

                    edge1 = p1 - p0
                    edge2 = p2 - p0
                    du1 = uv1.x - uv0.x
                    dv1 = uv1.y - uv0.y
                    du2 = uv2.x - uv0.x
                    dv2 = uv2.y - uv0.y

                    det_uv = du1 * dv2 - du2 * dv1
                    if abs(det_uv) < 1e-12:
                        continue

                    inv_det = 1.0 / det_uv
                    # World-space ∂P/∂u and ∂P/∂v
                    tu = (dv2 * edge1 - dv1 * edge2) * inv_det
                    tv = (-du2 * edge1 + du1 * edge2) * inv_det
                    if tu.length < 1e-12 or tv.length < 1e-12:
                        continue

                    center = (p0 + p1 + p2) / 3.0
                    # Finite difference in a stable world length, then scale back to per-UV-unit
                    step_len = max(edge1.length, edge2.length, 1e-3) * 0.05
                    tu_dir = tu.normalized()
                    tv_dir = tv.normalized()

                    sc = view3d_utils.location_3d_to_region_2d(region, rv3d, center)
                    su = view3d_utils.location_3d_to_region_2d(region, rv3d, center + tu_dir * step_len)
                    sv = view3d_utils.location_3d_to_region_2d(region, rv3d, center + tv_dir * step_len)
                    if sc is None or su is None or sv is None:
                        continue

                    # Screen delta per +1 UV unit
                    su_uv = (su - sc) * (tu.length / step_len)
                    sv_uv = (sv - sc) * (tv.length / step_len)

                    # Texture on the surface moves opposite to +UV, so:
                    # mouse = -M @ uv_delta  =>  uv_delta = -inv(M) @ mouse
                    m00, m01 = su_uv.x, sv_uv.x
                    m10, m11 = su_uv.y, sv_uv.y
                    det_m = m00 * m11 - m01 * m10
                    if abs(det_m) < 1e-8:
                        continue

                    inv = 1.0 / det_m
                    a = -inv * m11
                    b = inv * m01
                    c = inv * m10
                    d = -inv * m00
                    return ((a, b), (c, d))

        return None

    def _mouse_to_uv_delta(self, event):
        dx = event.mouse_region_x - self.grab_start_mouse[0]
        dy = event.mouse_region_y - self.grab_start_mouse[1]

        mat = self.grab_screen_to_uv
        if mat is None:
            return dx * self.grab_sensitivity, dy * self.grab_sensitivity

        (a, b), (c, d) = mat
        return a * dx + b * dy, c * dx + d * dy

    def _begin_grab(self, context, event):
        obj = context.active_object
        if not obj or obj.type != 'MESH':
            return False

        bm = bmesh.from_edit_mesh(obj.data)
        bm.faces.ensure_lookup_table()
        uv_layer = bm.loops.layers.uv.verify()

        selected_faces = [face for face in bm.faces if face.select]
        if not selected_faces:
            self.report({'WARNING'}, "No faces selected")
            return False

        ref_face = bm.faces.active if (bm.faces.active and bm.faces.active.select) else selected_faces[0]
        island = uv_tools.get_uv_island(bm, ref_face, uv_layer)
        self.grab_snapshot = []
        for face in island:
            for loop_i, loop in enumerate(face.loops):
                self.grab_snapshot.append((face.index, loop_i, loop[uv_layer].uv.copy()))

        self.grab_selected_faces = {face.index for face in selected_faces}
        self.grab_start_mouse = (event.mouse_region_x, event.mouse_region_y)
        self.grab_shift = bool(event.shift)
        self.grab_use_selected_only = self.grab_shift
        self.grab_screen_to_uv = self._screen_to_uv_matrix_from_face(context, obj, ref_face, uv_layer)
        self.grab_mode = True
        self.rotate_mode = False
        return True

    def _restore_grab_snapshot(self, context):
        if not self.grab_snapshot:
            return

        obj = context.active_object
        bm = bmesh.from_edit_mesh(obj.data)
        bm.faces.ensure_lookup_table()
        uv_layer = bm.loops.layers.uv.verify()

        for face_index, loop_i, uv in self.grab_snapshot:
            if face_index >= len(bm.faces):
                continue
            face = bm.faces[face_index]
            if loop_i >= len(face.loops):
                continue
            face.loops[loop_i][uv_layer].uv = uv.copy()

        bmesh.update_edit_mesh(obj.data)

    def _apply_grab(self, context, event):
        if not self.grab_snapshot:
            return

        du, dv = self._mouse_to_uv_delta(event)
        selected_only = bool(self.grab_shift)
        self.grab_use_selected_only = selected_only

        obj = context.active_object
        bm = bmesh.from_edit_mesh(obj.data)
        bm.faces.ensure_lookup_table()
        uv_layer = bm.loops.layers.uv.verify()

        for face_index, loop_i, uv in self.grab_snapshot:
            if face_index >= len(bm.faces):
                continue
            face = bm.faces[face_index]
            if loop_i >= len(face.loops):
                continue

            if selected_only and face_index not in self.grab_selected_faces:
                face.loops[loop_i][uv_layer].uv = uv.copy()
            else:
                loop_uv = face.loops[loop_i][uv_layer].uv
                loop_uv.x = uv.x + du
                loop_uv.y = uv.y + dv

        bmesh.update_edit_mesh(obj.data)

    def _end_grab(self, context, *, confirm):
        if not confirm:
            self._restore_grab_snapshot(context)
        self.grab_mode = False
        self.rotate_mode = False
        self.grab_snapshot = None
        self.grab_selected_faces = set()
        self.grab_shift = False
        self.grab_screen_to_uv = None
        self.rotate_pivot_screen = None
        context.area.tag_redraw()

    def _uv_pivot_from_snapshot(self, selected_only):
        uvs = []
        for face_index, _loop_i, uv in self.grab_snapshot or ():
            if selected_only and face_index not in self.grab_selected_faces:
                continue
            uvs.append(uv)
        if not uvs:
            return (0.5, 0.5)
        return (
            sum(uv.x for uv in uvs) / len(uvs),
            sum(uv.y for uv in uvs) / len(uvs),
        )

    def _screen_angle(self, event):
        """Angle (radians) of mouse around rotate pivot, or None when using X-delta fallback."""
        pivot = self.rotate_pivot_screen
        if pivot is None:
            return None
        return math.atan2(
            event.mouse_region_y - pivot[1],
            event.mouse_region_x - pivot[0],
        )

    def _rotate_angle_degrees(self, event):
        screen_angle = self._screen_angle(event)
        if screen_angle is None:
            dx = event.mouse_region_x - self.grab_start_mouse[0]
            return dx * self.rotate_sensitivity * self.rotate_angle_sign
        delta = screen_angle - self.rotate_start_angle
        # Keep shortest turn so crossing ±π doesn't jump.
        delta = (delta + math.pi) % (2.0 * math.pi) - math.pi
        return math.degrees(delta) * self.rotate_angle_sign

    def _begin_rotate(self, context, event):
        obj = context.active_object
        if not obj or obj.type != 'MESH':
            return False

        bm = bmesh.from_edit_mesh(obj.data)
        bm.faces.ensure_lookup_table()
        uv_layer = bm.loops.layers.uv.verify()

        selected_faces = [face for face in bm.faces if face.select]
        if not selected_faces:
            self.report({'WARNING'}, "No faces selected")
            return False

        ref_face = bm.faces.active if (bm.faces.active and bm.faces.active.select) else selected_faces[0]
        island = uv_tools.get_uv_island(bm, ref_face, uv_layer)
        self.grab_snapshot = []
        for face in island:
            for loop_i, loop in enumerate(face.loops):
                self.grab_snapshot.append((face.index, loop_i, loop[uv_layer].uv.copy()))

        self.grab_selected_faces = {face.index for face in selected_faces}
        self.grab_start_mouse = (event.mouse_region_x, event.mouse_region_y)
        self.grab_shift = bool(event.shift)
        self.grab_use_selected_only = self.grab_shift
        self.rotate_pivot_uv = self._uv_pivot_from_snapshot(self.grab_use_selected_only)
        self.rotate_angle_sign = -1.0 if context.area and context.area.type != 'IMAGE_EDITOR' else 1.0

        region = context.region
        rv3d = context.region_data
        self.rotate_pivot_screen = None
        self.rotate_start_angle = 0.0
        if region is not None and rv3d is not None:
            center = obj.matrix_world @ ref_face.calc_center_median()
            co = view3d_utils.location_3d_to_region_2d(region, rv3d, center)
            if co is not None:
                self.rotate_pivot_screen = (co.x, co.y)
                self.rotate_start_angle = math.atan2(
                    event.mouse_region_y - co.y,
                    event.mouse_region_x - co.x,
                )

        self.rotate_mode = True
        self.grab_mode = False
        return True

    def _apply_rotate(self, context, event):
        if not self.grab_snapshot:
            return

        selected_only = bool(self.grab_shift)
        self.grab_use_selected_only = selected_only
        pivot_u, pivot_v = self._uv_pivot_from_snapshot(selected_only)
        self.rotate_pivot_uv = (pivot_u, pivot_v)

        angle = math.radians(self._rotate_angle_degrees(event))
        cos_a = math.cos(angle)
        sin_a = math.sin(angle)

        obj = context.active_object
        bm = bmesh.from_edit_mesh(obj.data)
        bm.faces.ensure_lookup_table()
        uv_layer = bm.loops.layers.uv.verify()

        for face_index, loop_i, uv in self.grab_snapshot:
            if face_index >= len(bm.faces):
                continue
            face = bm.faces[face_index]
            if loop_i >= len(face.loops):
                continue

            if selected_only and face_index not in self.grab_selected_faces:
                face.loops[loop_i][uv_layer].uv = uv.copy()
            else:
                x = uv.x - pivot_u
                y = uv.y - pivot_v
                loop_uv = face.loops[loop_i][uv_layer].uv
                loop_uv.x = pivot_u + x * cos_a - y * sin_a
                loop_uv.y = pivot_v + x * sin_a + y * cos_a

        bmesh.update_edit_mesh(obj.data)

    def _modal_grab(self, context, event):
        self._set_header(context)

        if event.type == 'ESC' and event.value == 'PRESS':
            self._end_grab(context, confirm=False)
            return {'RUNNING_MODAL'}

        if event.value == 'PRESS' and self._is_select_click(context, event):
            self._end_grab(context, confirm=True)
            return {'RUNNING_MODAL'}

        if event.type in {'LEFT_SHIFT', 'RIGHT_SHIFT'}:
            if event.value == 'PRESS':
                self.grab_shift = True
            elif event.value == 'RELEASE':
                self.grab_shift = False
            self._apply_grab(context, event)
            self._set_header(context)
            context.area.tag_redraw()
            return {'RUNNING_MODAL'}

        if event.type == 'MOUSEMOVE':
            self._apply_grab(context, event)
            context.area.tag_redraw()
            return {'RUNNING_MODAL'}

        # Keep grab exclusive so orbit/select don't steal the gesture.
        return {'RUNNING_MODAL'}

    def _modal_rotate(self, context, event):
        self._set_header(context)

        if event.type == 'ESC' and event.value == 'PRESS':
            self._end_grab(context, confirm=False)
            return {'RUNNING_MODAL'}

        if event.value == 'PRESS' and self._is_select_click(context, event):
            self._end_grab(context, confirm=True)
            return {'RUNNING_MODAL'}

        if event.type in {'LEFT_SHIFT', 'RIGHT_SHIFT'}:
            if event.value == 'PRESS':
                self.grab_shift = True
            elif event.value == 'RELEASE':
                self.grab_shift = False
            self._apply_rotate(context, event)
            self._set_header(context)
            context.area.tag_redraw()
            return {'RUNNING_MODAL'}

        if event.type == 'MOUSEMOVE':
            self._apply_rotate(context, event)
            context.area.tag_redraw()
            return {'RUNNING_MODAL'}

        return {'RUNNING_MODAL'}

    def modal(self, context, event):
        if self.grab_mode:
            return self._modal_grab(context, event)
        if self.rotate_mode:
            return self._modal_rotate(context, event)

        self._set_header(context)

        if event.type == 'ESC' and event.value == 'PRESS':
            return self._finish_modal(context)

        # Exit modal when clicking empty space in the 3D View.
        if event.value == 'PRESS':
            is_select_click = self._is_select_click(context, event)

            if is_select_click and context.area.type == 'VIEW_3D' and context.region.type == 'WINDOW':
                # Ignore the click that opened this operator from a popup menu.
                if time.monotonic() < getattr(self, '_ignore_exit_until', 0):
                    return {'RUNNING_MODAL'}
                try:
                    region = context.region
                    rv3d = context.region_data
                    if rv3d is not None:
                        coord = (event.mouse_region_x, event.mouse_region_y)
                        view_vec = view3d_utils.region_2d_to_vector_3d(region, rv3d, coord)
                        ray_origin = view3d_utils.region_2d_to_origin_3d(region, rv3d, coord)
                        depsgraph = context.evaluated_depsgraph_get()

                        hit, loc, nor, face_index, obj, _ = context.scene.ray_cast(depsgraph, ray_origin, view_vec)

                        if not hit:
                            return self._finish_modal(context)

                        if obj is None or not obj.select_get():
                            return self._finish_modal(context)

                        return {'PASS_THROUGH'}
                except Exception:
                    return self._finish_modal(context)

        if event.value in {'PRESS', 'REPEAT'}:
            if event.type == 'Q':
                self.islands = not event.shift
                self.angle = 90.0
                self._apply_rotation(context)
                context.area.tag_redraw()
                return {'RUNNING_MODAL'}

            if event.type == 'E':
                self.islands = not event.shift
                self.angle = -90.0
                self._apply_rotation(context)
                context.area.tag_redraw()
                return {'RUNNING_MODAL'}

            if event.type == 'G' and event.value == 'PRESS':
                if self._begin_grab(context, event):
                    self._set_header(context)
                    context.area.tag_redraw()
                return {'RUNNING_MODAL'}

            if event.type == 'R' and event.value == 'PRESS':
                if self._begin_rotate(context, event):
                    self._set_header(context)
                    context.area.tag_redraw()
                return {'RUNNING_MODAL'}

        return {'PASS_THROUGH'}

    def _apply_rotation(self, context):
        if not context.area.type == 'IMAGE_EDITOR':
            angle = self.angle * -1

            if not self.islands:
                uv_tools.move_selected_uv(0.000001, 0.000001)
                uv_tools.rotate_selected_uv_island(angle)
            else:
                avg_u, avg_v = uv_tools.get_active_uv_island_position()
                uv_tools.rotate_selected_uv_island(angle)
                uv_tools.move_selected_uv_island(avg_u, avg_v)
        else:
            angle = self.angle

            if not context.area.type == 'IMAGE_EDITOR':
                bpy.context.area.ui_type = 'UV'
                bpy.context.scene.tool_settings.use_uv_select_sync = False
                bpy.ops.uv.select_all(action='DESELECT')
                space_data = context.space_data
                current_pivot_point = space_data.pivot_point
                space_data.pivot_point = 'CURSOR'
                bpy.ops.transform.rotate(value=math.radians(angle), use_proportional_edit=False)
                space_data.pivot_point = current_pivot_point
                bpy.context.area.ui_type = 'VIEW_3D'
            else:
                bpy.ops.transform.rotate(value=math.radians(angle), use_proportional_edit=False)

        self.hold_shift = False
        return {'FINISHED'}

    def execute(self, context):
        # Menus default to EXEC; still honor start_modal so DuckxMenu works.
        if self.start_modal and context.area and context.area.type != 'IMAGE_EDITOR':
            return self._begin_modal(context)
        return self._apply_rotation(context)

class Duckx_OT_UVPositionRandom(Operator):
    bl_idname = "duckx_tools.uv_position_random"
    bl_label = "UV Random Position"
    bl_icon = "UV"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_options = {"REGISTER", "UNDO"}
    bl_description = "Random UV Island Position \nSHIFT CLICK for Random selected only"

    action : EnumProperty(
        name = "Property",
        items = [('x', "X", ""),
                 ('y', "Y", "")
                 ]
    )
    islands = True

    @classmethod
    def poll(cls, context):
        return context.mode == 'EDIT_MESH' and context.tool_settings.mesh_select_mode[2]

    def invoke(self, context, event):
        if event.shift:
            self.islands = False
            return self.execute(context)
        else:
            return self.execute(context)



    def execute(self, context):
        x, y = uv_tools.get_active_uv_island_position()
        if self.action == "x":
            #bpy.ops.uv.randomize_uv_transform(loc=(1, 0))
            if not self.islands:
                uv_tools.move_selected_uv(random.uniform(-1, 1), 0)
            else:
                uv_tools.move_selected_uv_island(random.uniform(-1, 1), y)
        elif self.action == "y":
            if not self.islands:
                uv_tools.move_selected_uv(x, random.uniform(-1, 1))
            else:
                uv_tools.move_selected_uv_island(x, random.uniform(-1, 1))
            #bpy.ops.uv.randomize_uv_transform(loc=(0, 1))

        return {'FINISHED'}


def draw_uvmanager(self, context, layout, properties):
    # Gated by SETTING → Object Management → "UV Maps"
    if not getattr(properties, "uvmaps", True):
        return
    active_object = context.active_object
    if active_object and active_object.type == 'MESH':
        box = layout.box()
        row = box.row(align=True)
        uv_active = False
        if active_object.data.uv_layers:
            for i, uv_layer in enumerate(active_object.data.uv_layers):
                if active_object.data.uv_layers.active == uv_layer:
                    uv_active = True
                else:
                    uv_active = False
                if len(active_object.data.uv_layers) < 5:
                    row.operator("duckx_tools.uv_map_manager", text=uv_layer.name, depress=uv_active).action = f"uvactive:>{i}:>{uv_layer.name}"
                else:
                    row.operator("duckx_tools.uv_map_manager", text=str(i+1), depress=uv_active).action = f"uvactive:>{i}:>{uv_layer.name}"
        else:
            row.operator("duckx_tools.uv_map_manager", text="New UV", depress=uv_active).action = f"uvnew:>0:>UV1"


def draw_invert_seam(self, context, layout, properties):
    layout.operator(Duckx_OT_InvertSeam.bl_idname)


def draw_uv_control(self, context, layout, properties):
    box = layout.box()
    row = box.row()
    row.label(text="UV Control")
    row.prop(properties, "uv_angle", text="")
    row.operator(Duckx_OT_UVControl.bl_idname, text="", icon="FILE_REFRESH").angle = properties.uv_angle
    row = box.row(align=True)
    bt = row.operator(Duckx_OT_UVControl.bl_idname, text="-90°")
    bt.start_modal = False
    bt.angle = -90
    bt = row.operator(Duckx_OT_UVControl.bl_idname, text="+90°")
    bt.start_modal = False
    bt.angle = 90
    row.separator()
    bt = row.operator(Duckx_OT_UVControl.bl_idname, text="-45°")
    bt.start_modal = False
    bt.angle = -45
    bt = row.operator(Duckx_OT_UVControl.bl_idname, text="+45°")
    bt.start_modal = False
    bt.angle = 45
    col = box.column(align=True)
    bt = col.operator(Duckx_OT_UVControl.bl_idname, text="180°")
    bt.start_modal = False
    bt.angle = 180
    row = col.row(align=True)
    row.scale_y = 1.5
    row.operator(Duckx_OT_UVControl.bl_idname, text="UV Control", icon="FILE_REFRESH").start_modal = True


# Automatically added to context.scene.duckx_tools
props = {
    "uv_angle": FloatProperty(name="UV Angle", step=1, default=0.0, precision=2),
}


def _draw_uv_control_menu(self, context):
    """3D View: modal UV Control."""
    if context.area.type == "IMAGE_EDITOR" or context.mode != "EDIT_MESH":
        return
    layout = self.layout
    layout.operator_context = "INVOKE_DEFAULT"
    layout.operator(
        Duckx_OT_UVControl.bl_idname,
        text="X UV Control",
        icon="GROUP_UVS",
    ).start_modal = True

def _draw_invert_seam(self, context):
    """Invert Seam"""
    if context.mode != "EDIT_MESH":
        return
    layout = self.layout
    layout.operator(Duckx_OT_InvertSeam.bl_idname, text="Invert Seam", **icons("blender", "EDGE_SEAM"))

def _draw_uv_rotate_neg90_menu(self, context):
    """UV Editor: rotate -90°."""
    if context.area.type != "IMAGE_EDITOR":
        return
    layout = self.layout
    layout.operator_context = "INVOKE_DEFAULT"
    bt = layout.operator(Duckx_OT_UVControl.bl_idname, text="Q -90°")
    bt.start_modal = False
    bt.angle = -90


def _draw_uv_rotate_pos90_menu(self, context):
    """UV Editor: rotate +90°."""
    if context.area.type != "IMAGE_EDITOR":
        return
    layout = self.layout
    layout.operator_context = "INVOKE_DEFAULT"
    bt = layout.operator(Duckx_OT_UVControl.bl_idname, text="E +90°")
    bt.start_modal = False
    bt.angle = 90


_MENU_SECTIONS = (
    ("uv_control", "UV Control", _draw_uv_control_menu, 110, "VIEW_3D"),
    ("invert_seam", "Invert Seam", _draw_invert_seam, 110, "VIEW_3D"),
    ("uv_rot_m90", "Q -90°", _draw_uv_rotate_neg90_menu, 120, "IMAGE_EDITOR"),
    ("uv_rot_p90", "E +90°", _draw_uv_rotate_pos90_menu, 130, "IMAGE_EDITOR"),
)


def register():
    registry.register_panel_section("UV Map Manager", draw_uvmanager, always=True, order=-10)
    registry.register_panel_section("Invert Seam", draw_invert_seam, tab="UV", order=0)
    registry.register_panel_section("UV Control", draw_uv_control, tab="UV", order=10)
    for section_id, label, draw_fn, order, space in _MENU_SECTIONS:
        registry.register_menu_section(
            section_id, label, draw_fn, default_order=order, space=space
        )


def unregister():
    for section_id, *_ in _MENU_SECTIONS:
        registry.unregister_menu_section(section_id)
    registry.unregister_panel_section("UV Map Manager")
    registry.unregister_panel_section("Invert Seam")
    registry.unregister_panel_section("UV Control")
