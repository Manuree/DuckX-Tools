"""Align selection to active, and set distance from active."""

import bmesh
import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty
from bpy.types import Operator
from mathutils import Vector

from ..core import registry
from ..icons import icons
from .func_core import metric_tools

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

_EPS = 1e-8


def _select_mode_elems(context, bm):
    """Selected elements for the active mesh select mode."""
    vert_m, edge_m, face_m = context.tool_settings.mesh_select_mode
    if vert_m:
        return [v for v in bm.verts if v.select], bmesh.types.BMVert
    if edge_m:
        return [e for e in bm.edges if e.select], bmesh.types.BMEdge
    if face_m:
        return [f for f in bm.faces if f.select], bmesh.types.BMFace
    return [], None


def _elem_verts(elem):
    if isinstance(elem, bmesh.types.BMVert):
        return (elem,)
    if isinstance(elem, bmesh.types.BMEdge):
        return tuple(elem.verts)
    if isinstance(elem, bmesh.types.BMFace):
        return tuple(elem.verts)
    return ()


def _active_elem(bm, elem_type, elems):
    active = bm.select_history.active
    if active is not None and isinstance(active, elem_type):
        return active
    for hist in reversed(bm.select_history):
        if isinstance(hist, elem_type):
            return hist
    return elems[-1] if elems else None


def _bbox_center(world_points):
    """AABB center from world-space points."""
    xs = [p.x for p in world_points]
    ys = [p.y for p in world_points]
    zs = [p.z for p in world_points]
    mn = Vector((min(xs), min(ys), min(zs)))
    mx = Vector((max(xs), max(ys), max(zs)))
    return (mn + mx) * 0.5


def _nearest_point(origin, world_points):
    """World-space point in ``world_points`` closest to ``origin``."""
    nearest = world_points[0]
    best = (nearest - origin).length_squared
    for p in world_points[1:]:
        d2 = (p - origin).length_squared
        if d2 < best:
            best = d2
            nearest = p
    return nearest


def _closest_pair_delta(points_a, points_b):
    """Vector from a point in ``points_a`` to the closest point in ``points_b``."""
    best_d2 = None
    best_delta = None
    for pa in points_a:
        for pb in points_b:
            delta = pb - pa
            d2 = delta.length_squared
            if best_d2 is None or d2 < best_d2:
                best_d2 = d2
                best_delta = delta
    return best_delta


def _set_world_translation(obj, loc):
    mw = obj.matrix_world.copy()
    mw.translation = loc
    obj.matrix_world = mw


def _object_world_verts(context, obj):
    """World-space vertices for a mesh object (evaluated), else its origin."""
    if obj.type != "MESH" or obj.data is None or len(obj.data.vertices) == 0:
        return [obj.matrix_world.translation.copy()]
    depsgraph = context.evaluated_depsgraph_get()
    eval_obj = obj.evaluated_get(depsgraph)
    mesh = eval_obj.to_mesh()
    try:
        mw = eval_obj.matrix_world
        return [mw @ v.co for v in mesh.vertices]
    finally:
        eval_obj.to_mesh_clear()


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


class Duckx_OT_DistanceFromActive(Operator):
    bl_idname = "duckx_tools.distance_from_active"
    bl_label = "Distance From Active"
    bl_description = (
        "Set distance between the active element/object and the rest of the selection.\n"
        "Edit Mode: verts / edges / faces. Object Mode: selected objects.\n"
        "Measure to Center or Nearest Vertex. From Active keeps the active "
        "fixed; From Center moves both equally."
    )
    bl_options = {"REGISTER", "UNDO"}

    distance: FloatProperty(
        name="Distance",
        description="Target distance in scene length units",
        default=1.0,
        min=0.0,
        soft_max=100.0,
        unit="LENGTH",
        precision=4,
    )
    pivot_mode: EnumProperty(
        name="Pivot",
        description="How distance is applied",
        items=(
            (
                "FROM_ACTIVE",
                "From Active",
                "Keep active fixed; move the other selection away from it",
            ),
            (
                "FROM_CENTER",
                "From Center",
                "Move active and selection away from their midpoint equally",
            ),
        ),
        default="FROM_ACTIVE",
    )
    measure_mode: EnumProperty(
        name="Measure",
        description="What the distance value refers to",
        items=(
            (
                "CENTER",
                "Center",
                "Distance to selection center (bbox / object origins)",
            ),
            (
                "NEAREST_VERT",
                "Nearest Vert",
                "Distance to the closest selected vertex",
            ),
        ),
        default="CENTER",
    )

    # Runtime capture (not RNA props).
    _orig_coords: dict | None = None
    _orig_world_locs: dict | None = None
    _active_vert_ids: tuple = ()
    _other_vert_ids: tuple = ()
    _active_obj_name: str = ""
    _other_obj_names: tuple = ()
    _use_bbox: bool = True
    _unit_short: str = "m"
    _last_measure_mode: str = ""
    _dirty: bool = False

    @classmethod
    def poll(cls, context):
        if context.mode == "OBJECT":
            active = context.active_object
            return (
                active is not None
                and active in context.selected_objects
                and len(context.selected_objects) >= 2
            )
        if context.mode != "EDIT_MESH":
            return False
        obj = context.object
        if obj is None or obj.type != "MESH":
            return False
        me = obj.data
        vert_m, edge_m, face_m = context.tool_settings.mesh_select_mode
        if vert_m:
            return me.total_vert_sel >= 2
        if edge_m:
            return me.total_edge_sel >= 2
        if face_m:
            return me.total_face_sel >= 2
        return False

    def _cache_unit_label(self, context):
        length_unit = context.scene.unit_settings.length_unit or "METERS"
        if length_unit == "ADAPTIVE":
            length_unit = "METERS"
        self._unit_short = metric_tools.unit_short(length_unit)
        self._last_measure_mode = self.measure_mode

    def _finish_capture(self, context, set_distance: bool):
        current = self._measure(context)
        if current is None:
            self._orig_coords = None
            self._orig_world_locs = None
            return "Active and selection occupy the same position."
        if set_distance:
            self.distance = max(0.0, current)
        return None

    def _capture_object(self, context, set_distance: bool):
        active = context.active_object
        others = [o for o in context.selected_objects if o != active]
        if active is None or not others:
            return "Select at least 2 objects (active + others)."

        self._orig_coords = None
        self._active_obj_name = active.name
        self._other_obj_names = tuple(o.name for o in others)
        self._use_bbox = len(others) > 1
        names = (self._active_obj_name, *self._other_obj_names)
        self._orig_world_locs = {
            name: bpy.data.objects[name].matrix_world.translation.copy()
            for name in names
        }
        self._cache_unit_label(context)
        return self._finish_capture(context, set_distance)

    def _capture_edit(self, context, set_distance: bool):
        obj = context.active_object
        bm = bmesh.from_edit_mesh(obj.data)
        bm.verts.ensure_lookup_table()

        elems, elem_type = _select_mode_elems(context, bm)
        if elem_type is None or len(elems) < 2:
            return "Select at least 2 elements."

        active = _active_elem(bm, elem_type, elems)
        if active is None:
            return "No active element."

        others = [e for e in elems if e != active]
        if not others:
            return "Select at least one element besides the active."

        active_verts = list(_elem_verts(active))
        other_vert_set = set()
        for e in others:
            other_vert_set.update(_elem_verts(e))
        other_verts = [v for v in other_vert_set if v not in active_verts]
        if not other_verts:
            return "Other selection has no vertices to move."

        self._orig_world_locs = None
        self._active_vert_ids = tuple(v.index for v in active_verts)
        self._other_vert_ids = tuple(v.index for v in other_verts)
        self._use_bbox = len(others) > 1

        store_ids = set(self._active_vert_ids) | set(self._other_vert_ids)
        self._orig_coords = {i: bm.verts[i].co.copy() for i in store_ids}
        self._cache_unit_label(context)
        return self._finish_capture(context, set_distance)

    def _capture(self, context, set_distance: bool):
        if context.mode == "OBJECT":
            return self._capture_object(context, set_distance)
        return self._capture_edit(context, set_distance)

    def _measure_object(self, context):
        locs = self._orig_world_locs
        if not locs:
            return None, None

        active = bpy.data.objects.get(self._active_obj_name)
        others = [bpy.data.objects.get(n) for n in self._other_obj_names]
        others = [o for o in others if o is not None]
        if active is None or not others:
            return None, None

        # Restore-measure uses stored translations; temporarily apply for vert query.
        self._restore_object(context)

        if self.measure_mode == "NEAREST_VERT":
            active_pts = _object_world_verts(context, active)
            other_pts = []
            for obj in others:
                other_pts.extend(_object_world_verts(context, obj))
            delta = _closest_pair_delta(active_pts, other_pts)
            if delta is None or delta.length < _EPS:
                return None, None
            return delta.length, delta.normalized()

        origin = locs[self._active_obj_name].copy()
        other_locs = [locs[n] for n in self._other_obj_names if n in locs]
        if self._use_bbox:
            target = _bbox_center(other_locs)
        else:
            target = other_locs[0]
        delta = target - origin
        if delta.length < _EPS:
            return None, None
        return delta.length, delta.normalized()

    def _measure_edit(self, context, coords_by_id):
        obj = context.active_object
        bm = bmesh.from_edit_mesh(obj.data)
        bm.verts.ensure_lookup_table()
        mw = obj.matrix_world

        def world_of(idx):
            if coords_by_id is not None and idx in coords_by_id:
                return mw @ coords_by_id[idx]
            return mw @ bm.verts[idx].co

        if len(self._active_vert_ids) == 1:
            origin = world_of(self._active_vert_ids[0])
        else:
            pts = [world_of(i) for i in self._active_vert_ids]
            origin = sum(pts, Vector()) / len(pts)

        other_pts = [world_of(i) for i in self._other_vert_ids]
        if self.measure_mode == "NEAREST_VERT":
            target = _nearest_point(origin, other_pts)
        elif self._use_bbox:
            target = _bbox_center(other_pts)
        else:
            target = sum(other_pts, Vector()) / len(other_pts)

        delta = target - origin
        if delta.length < _EPS:
            return None, None
        return delta.length, delta.normalized()

    def _measure_from_coords(self, context, coords_by_id):
        if self._orig_world_locs is not None:
            return self._measure_object(context)
        return self._measure_edit(context, coords_by_id)

    def _measure(self, context):
        dist, _direction = self._measure_from_coords(context, self._orig_coords)
        return dist

    def _restore_object(self, context):
        if not self._orig_world_locs:
            return
        for name, loc in self._orig_world_locs.items():
            obj = bpy.data.objects.get(name)
            if obj is not None:
                _set_world_translation(obj, loc)

    def _restore_edit(self, context):
        if not self._orig_coords:
            return
        obj = context.active_object
        bm = bmesh.from_edit_mesh(obj.data)
        bm.verts.ensure_lookup_table()
        for idx, co in self._orig_coords.items():
            bm.verts[idx].co = co.copy()
        bmesh.update_edit_mesh(obj.data, loop_triangles=False, destructive=False)

    def _restore(self, context):
        if self._orig_world_locs is not None:
            self._restore_object(context)
        else:
            self._restore_edit(context)

    def _apply_object(self, context):
        if not self._orig_world_locs:
            return False

        self._restore_object(context)
        dist, direction = self._measure_object(context)
        if direction is None:
            return False

        move = self.distance - dist
        if abs(move) < _EPS:
            return True

        delta = direction * move
        if self.pivot_mode == "FROM_CENTER":
            half = delta * 0.5
            active = bpy.data.objects.get(self._active_obj_name)
            if active is not None:
                _set_world_translation(
                    active, self._orig_world_locs[self._active_obj_name] - half
                )
            for name in self._other_obj_names:
                obj = bpy.data.objects.get(name)
                if obj is not None:
                    _set_world_translation(obj, self._orig_world_locs[name] + half)
        else:
            for name in self._other_obj_names:
                obj = bpy.data.objects.get(name)
                if obj is not None:
                    _set_world_translation(obj, self._orig_world_locs[name] + delta)
        return True

    def _apply_edit(self, context):
        if not self._orig_coords:
            return False

        self._restore_edit(context)
        dist, direction = self._measure_edit(context, self._orig_coords)
        if direction is None:
            return False

        move = self.distance - dist
        if abs(move) < _EPS:
            return True

        obj = context.active_object
        bm = bmesh.from_edit_mesh(obj.data)
        bm.verts.ensure_lookup_table()
        rot = obj.matrix_world.inverted().to_3x3()

        if self.pivot_mode == "FROM_CENTER":
            other_local = rot @ (direction * (move * 0.5))
            active_local = -other_local
            for idx in self._other_vert_ids:
                bm.verts[idx].co = self._orig_coords[idx] + other_local
            for idx in self._active_vert_ids:
                bm.verts[idx].co = self._orig_coords[idx] + active_local
        else:
            other_local = rot @ (direction * move)
            for idx in self._other_vert_ids:
                bm.verts[idx].co = self._orig_coords[idx] + other_local
            for idx in self._active_vert_ids:
                bm.verts[idx].co = self._orig_coords[idx].copy()

        bmesh.update_edit_mesh(obj.data, loop_triangles=False, destructive=False)
        return True

    def _apply(self, context):
        if self._orig_world_locs is not None:
            return self._apply_object(context)
        return self._apply_edit(context)

    def invoke(self, context, event):
        err = self._capture(context, set_distance=True)
        if err:
            self.report({"WARNING"}, err)
            return {"CANCELLED"}
        self._dirty = False
        # Popup without OK / Cancel — click outside to dismiss.
        return context.window_manager.invoke_popup(self, width=280)

    def draw(self, context):
        layout = self.layout
        layout.prop(self, "pivot_mode", expand=True)
        layout.prop(self, "measure_mode", expand=True)
        layout.prop(self, "distance")
        layout.label(text=f"Unit: {self._unit_short}  ({context.scene.unit_settings.system.title()})")

    def check(self, context):
        # Switching measure mode: refresh Distance to the baseline under the new mode.
        if self.measure_mode != getattr(self, "_last_measure_mode", None):
            self._last_measure_mode = self.measure_mode
            current = self._measure(context)
            if current is not None:
                self.distance = max(0.0, current)
        self._apply(context)
        self._dirty = True
        return True

    def cancel(self, context):
        # invoke_popup closes via cancel (not execute), so UNDO in bl_options
        # never runs — push one step for the live-applied result.
        if self._dirty:
            bpy.ops.ed.undo_push(message=self.bl_label)
        self._orig_coords = None
        self._orig_world_locs = None
        self._dirty = False

    def execute(self, context):
        # Redo panel / direct exec: capture current state as baseline.
        if self._orig_coords is None and self._orig_world_locs is None:
            err = self._capture(context, set_distance=False)
            if err:
                self.report({"WARNING"}, err)
                return {"CANCELLED"}
        if not self._apply(context):
            self.report({"WARNING"}, "Could not apply distance.")
            return {"CANCELLED"}
        self._orig_coords = None
        self._orig_world_locs = None
        self._dirty = False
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

    col.separator()
    col.operator_context = "INVOKE_DEFAULT"
    col.operator(
        Duckx_OT_DistanceFromActive.bl_idname,
        text="Distance From Active",
        icon="CON_DISTLIMIT",
    )


def _draw_menu_distance_from_active(self, context):
    if context.area.type == "IMAGE_EDITOR":
        return
    if context.mode not in {"EDIT_MESH", "OBJECT"}:
        return
    if not Duckx_OT_DistanceFromActive.poll(context):
        return
    layout = self.layout
    layout.operator_context = "INVOKE_DEFAULT"
    layout.operator(
        Duckx_OT_DistanceFromActive.bl_idname,
        text="Distance From Active",
        icon="CON_DISTLIMIT",
    )


def register():
    registry.register_panel_section(
        "Align", draw_section, tab="MESH", expandable=True, order=20
    )
    registry.register_menu_section(
        "distance_from_active",
        "Distance From Active",
        _draw_menu_distance_from_active,
        default_order=45,  # after Edge Pivot Align (40)
        space="VIEW_3D",
    )


def unregister():
    registry.unregister_menu_section("distance_from_active")
    registry.unregister_panel_section("Align")
