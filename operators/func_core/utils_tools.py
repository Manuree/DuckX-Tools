"""Selection, cursor, and misc UI helpers shared by feature files."""

import os
import subprocess
import sys

import bmesh
import bpy
from mathutils import Vector

_INDEX_SELECT_MODE = {
    "vertex": ("verts", "VERT"),
    "edge": ("edges", "EDGE"),
    "face": ("faces", "FACE"),
}


# --- Selection ------------------------------------------------------------

def select_object_by_name(name):
    obj = bpy.data.objects.get(name)
    if obj is None:
        return False
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    return True


def deselect_object_by_name(name):
    obj = bpy.data.objects.get(name)
    if obj is None:
        return
    obj.select_set(False)
    if bpy.context.view_layer.objects.active == obj:
        bpy.context.view_layer.objects.active = None


def deselect_objects_by_name(name_list):
    names = set(name_list) if not isinstance(name_list, (str, bytes)) else {name_list}
    for obj in bpy.context.scene.objects:
        if obj.name in names:
            obj.select_set(False)


def objects_to_list():
    return [obj.name for obj in bpy.context.selected_objects]


def select_face_by_size(size="L"):
    """Select the smallest (``S``) or largest (``L``) face on the active mesh."""
    obj = bpy.context.active_object
    if not (obj and obj.type == "MESH"):
        return

    if bpy.context.mode != "EDIT_MESH":
        bpy.ops.object.mode_set(mode="EDIT")

    bm = bmesh.from_edit_mesh(obj.data)
    if not bm.faces:
        return

    bpy.ops.mesh.select_all(action="DESELECT")
    pick = min if size == "S" else max
    target = pick(bm.faces, key=lambda f: f.calc_area())
    target.select_set(True)
    bmesh.update_edit_mesh(obj.data)


def select_mesh_element_by_index(obj, element_type, index):
    """Select a single vert/edge/face by index on ``obj``.

    ``element_type`` is one of ``"vertex"``, ``"edge"``, ``"face"``.
    Returns True on success, False if the object isn't a mesh or the
    index is out of range.
    """
    if obj is None or obj.type != "MESH":
        return False

    entry = _INDEX_SELECT_MODE.get(element_type)
    if entry is None:
        return False
    attr_name, _select_mode = entry

    was_edit = obj.mode == "EDIT"
    if was_edit:
        bpy.ops.object.mode_set(mode="OBJECT")

    mesh = obj.data
    bm = bmesh.new()
    try:
        bm.from_mesh(mesh)
        elements = getattr(bm, attr_name)
        elements.ensure_lookup_table()
        for elem in elements:
            elem.select = False
        if index < 0 or index >= len(elements):
            return False
        elements[index].select = True
        bm.to_mesh(mesh)
    finally:
        bm.free()

    bpy.ops.object.mode_set(mode="EDIT")
    return True


def select_vertex_by_index(obj, vertex_index):
    return select_mesh_element_by_index(obj, "vertex", vertex_index)


def select_edge_by_index(obj, edge_index):
    return select_mesh_element_by_index(obj, "edge", edge_index)


def select_face_by_index(obj, face_index):
    return select_mesh_element_by_index(obj, "face", face_index)


# --- 3D Cursor ------------------------------------------------------------

def store_cursor_position():
    cursor = bpy.context.scene.cursor
    return {
        "location": cursor.location.copy(),
        "rotation_euler": cursor.rotation_euler.copy(),
    }


def restore_cursor_position(cursor_data):
    if not cursor_data or "location" not in cursor_data:
        return False
    cursor = bpy.context.scene.cursor
    cursor.location = cursor_data["location"]
    if "rotation_euler" in cursor_data:
        cursor.rotation_euler = cursor_data["rotation_euler"]
    return True


def get_cursor_location():
    return bpy.context.scene.cursor.location.copy()


def set_cursor_location(location):
    if isinstance(location, (list, tuple)):
        location = Vector(location)
    bpy.context.scene.cursor.location = location
    return True


def reset_cursor_to_origin():
    cursor = bpy.context.scene.cursor
    cursor.location = (0.0, 0.0, 0.0)
    cursor.rotation_euler = (0.0, 0.0, 0.0)
    return True


# --- Object / UI misc -----------------------------------------------------

def compare_colors(color1, color2, epsilon=0.001):
    return all(abs(c1 - c2) <= epsilon for c1, c2 in zip(color1, color2))


def refresh_panel():
    """Tag every visible 3D View UI region for redraw."""
    screen = getattr(bpy.context, "screen", None)
    if screen is None:
        wm = bpy.context.window_manager
        window = wm.windows[0] if wm.windows else None
        screen = window.screen if window else None
    if screen is None:
        return
    for area in screen.areas:
        if area.type != "VIEW_3D":
            continue
        for region in area.regions:
            if region.type == "UI":
                region.tag_redraw()


def message_box(message="", title="Message Box", icon="INFO"):
    def draw(self, _context):
        for line in str(message).split("\n"):
            self.layout.label(text=line)

    bpy.context.window_manager.popup_menu(draw, title=title, icon=icon)


def focus_object_in_outliner():
    screen = bpy.context.screen
    if screen is None:
        return
    for area in screen.areas:
        if area.type != "OUTLINER":
            continue
        for region in area.regions:
            if region.type != "WINDOW":
                continue
            try:
                with bpy.context.temp_override(area=area, region=region):
                    bpy.ops.outliner.show_active()
            except Exception:
                pass


def clipboard(value):
    """Copy ``value`` to the system clipboard. Returns True on success."""
    value_str = str(value)
    try:
        if os.name == "nt":
            subprocess.run(["clip"], input=value_str, text=True, check=True)
        elif sys.platform == "darwin":
            subprocess.run(["pbcopy"], input=value_str.encode("utf-8"), check=True)
        else:
            subprocess.run(
                ["xclip", "-selection", "clipboard"],
                input=value_str.encode("utf-8"),
                check=True,
            )
        return True
    except Exception:
        return False
