"""UV-space math shared by the UV feature files (island detection,
moving/rotating islands or raw UV selections).

Ported from ``_old/operators/func_core/uv_tools.py``.
"""

import bpy
import bmesh

from math import cos, sin, radians


def get_active_uv_island_position():
    """Returns the average UV coordinates of the active UV island.

    The active UV island is determined by the currently selected faces in Edit Mode.

    Returns:
        tuple: (avg_u, avg_v) - The average U and V coordinates of the island,
               or (None, None) if no faces are selected or an error occurs.
    """

    obj = bpy.context.active_object
    if obj.type != 'MESH':
        return None, None

    if obj.mode != 'EDIT':
        return None, None

    me = obj.data
    bm = bmesh.from_edit_mesh(me)

    uv_layer = bm.loops.layers.uv.active
    if not uv_layer:
        return None, None

    selected_faces = [face for face in bm.faces if face.select]
    if not selected_faces:
        return None, None

    island = get_uv_island(bm, selected_faces[0], uv_layer)
    avg_u, avg_v = calculate_average_uv(island, uv_layer)

    return avg_u, avg_v


def move_selected_uv(delta_u=0.0, delta_v=0.0):
    """Moves the UV coordinates of selected faces by the given delta values.

    Args:
        delta_u (float): The amount to move the U coordinate.
        delta_v (float): The amount to move the V coordinate.
    """

    obj = bpy.context.active_object

    if obj.type != 'MESH':
        return

    bpy.ops.object.mode_set(mode='EDIT')

    me = obj.data
    bm = bmesh.from_edit_mesh(me)

    uv_layer = bm.loops.layers.uv.verify()

    for face in bm.faces:
        if face.select:
            for loop in face.loops:
                loop[uv_layer].uv.x += delta_u
                loop[uv_layer].uv.y += delta_v

    bmesh.update_edit_mesh(me)


def translate_uv_island(delta_u=0.0, delta_v=0.0):
    """Translates the UV island of selected faces by the given delta values.

    Args:
        delta_u (float): The amount to move the U coordinate.
        delta_v (float): The amount to move the V coordinate.
    """

    obj = bpy.context.active_object
    if not obj or obj.type != 'MESH':
        return

    bpy.ops.object.mode_set(mode='EDIT')

    me = obj.data
    bm = bmesh.from_edit_mesh(me)
    uv_layer = bm.loops.layers.uv.verify()

    selected_faces = [face for face in bm.faces if face.select]
    if not selected_faces:
        return

    island = get_uv_island(bm, selected_faces[0], uv_layer)
    for face in island:
        for loop in face.loops:
            loop[uv_layer].uv.x += delta_u
            loop[uv_layer].uv.y += delta_v

    bmesh.update_edit_mesh(me)


def move_selected_uv_island(target_u=0.5, target_v=0.5):
    """Moves the UV island of selected faces to the target UV coordinates.

    Args:
        target_u (float): The target U coordinate for the island.
        target_v (float): The target V coordinate for the island.
    """

    obj = bpy.context.active_object
    me = obj.data

    if obj.type != 'MESH':
        return

    bpy.ops.object.mode_set(mode='EDIT')

    bm = bmesh.from_edit_mesh(me)

    uv_layer = bm.loops.layers.uv.verify()

    selected_faces = [face for face in bm.faces if face.select]
    if not selected_faces:
        return

    island = get_uv_island(bm, selected_faces[0], uv_layer)

    avg_u, avg_v = calculate_average_uv(island, uv_layer)

    delta_u = target_u - avg_u
    delta_v = target_v - avg_v

    for face in island:
        for loop in face.loops:
            loop[uv_layer].uv.x += delta_u
            loop[uv_layer].uv.y += delta_v

    bmesh.update_edit_mesh(me)


def get_uv_island(bm, start_face, uv_layer):
    """Returns a list of faces belonging to the UV island of the given start face.

    Args:
        bm (bmesh.types.BMesh): The bmesh representation of the mesh.
        start_face (bmesh.types.BMFace): The face to start the island search from.
        uv_layer (bmesh.types.BMLayerItem): The active UV layer.

    Returns:
        list: A list of faces belonging to the UV island.
    """

    island = []
    visited = set()
    queue = [start_face]

    while queue:
        face = queue.pop(0)
        if face in visited:
            continue

        visited.add(face)
        island.append(face)

        for edge in face.edges:
            for other_face in edge.link_faces:
                if other_face != face and other_face not in visited:
                    is_connected = False
                    for loop1 in face.loops:
                        for loop2 in other_face.loops:
                            if loop1[uv_layer].uv == loop2[uv_layer].uv:
                                is_connected = True
                                break
                        if is_connected:
                            break
                    if is_connected:
                        queue.append(other_face)

    return island


def calculate_average_uv(faces, uv_layer):
    """Calculates the average UV coordinates of the given faces.

    Args:
        faces (list): A list of faces to calculate the average UV for.
        uv_layer (bmesh.types.BMLayerItem): The active UV layer.

    Returns:
        tuple: The average U and V coordinates.
    """

    total_u = 0.0
    total_v = 0.0
    count = 0

    for face in faces:
        for loop in face.loops:
            total_u += loop[uv_layer].uv.x
            total_v += loop[uv_layer].uv.y
            count += 1

    return total_u / count, total_v / count


def rotate_selected_uv_island(angle):
    """Rotates the UV island of selected faces around the island's center.

    Args:
        angle (float): The angle of rotation in degrees.
    """

    obj = bpy.context.active_object
    me = obj.data

    if obj.type != 'MESH':
        return

    bpy.ops.object.mode_set(mode='EDIT')

    bm = bmesh.from_edit_mesh(me)

    uv_layer = bm.loops.layers.uv.verify()

    selected_faces = [face for face in bm.faces if face.select]
    if not selected_faces:
        return

    island = get_uv_island(bm, selected_faces[0], uv_layer)

    pivot_u, pivot_v = calculate_average_uv(island, uv_layer)

    angle = radians(angle)

    for face in island:
        for loop in face.loops:
            u = loop[uv_layer].uv.x - pivot_u
            v = loop[uv_layer].uv.y - pivot_v

            rotated_u = u * cos(angle) - v * sin(angle)
            rotated_v = u * sin(angle) + v * cos(angle)

            loop[uv_layer].uv.x = rotated_u + pivot_u
            loop[uv_layer].uv.y = rotated_v + pivot_v

    bmesh.update_edit_mesh(me)
