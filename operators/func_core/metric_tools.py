"""Distance / edge-length helpers in the scene's length unit."""

import bmesh
import bpy

from . import utils_tools

_UNIT_TO_METERS = {
    "KILOMETERS": 1000.0,
    "METERS": 1.0,
    "CENTIMETERS": 0.01,
    "MILLIMETERS": 0.001,
    "MICROMETERS": 1e-6,
    "MILES": 1609.344,
    "FEET": 0.3048,
    "INCHES": 0.0254,
    "THOU": 0.0000254,
}

_UNIT_SHORT = {
    "kilometers": "km",
    "meters": "m",
    "centimeters": "cm",
    "millimeters": "mm",
    "micrometers": "µm",
    "miles": "mi",
    "feet": "ft",
    "inches": "in",
    "thou": "thou",
}


def _meters_to_unit(val_meters, unit):
    factor = _UNIT_TO_METERS.get(unit)
    if factor is None or factor == 0.0:
        return val_meters
    return val_meters / factor


def unit_short(unit: str) -> str:
    return _UNIT_SHORT.get(unit.lower(), unit)


def _scene_length_unit(scene):
    unit = scene.unit_settings.length_unit or "METERS"
    if unit == "ADAPTIVE":
        return "METERS"
    return unit


def edge_length(context):
    """Measure selected edges in Edit Mode.

    Returns ``(rows, None)`` on success, or ``(None, error_message)``.
    ``rows`` is a list of ``(label, value)`` string pairs suitable for UI.
    Also copies the primary value (total if multi-select, else active) to
    the clipboard.
    """
    obj = context.active_object
    if not (obj and obj.type == "MESH" and obj.mode == "EDIT"):
        return None, "Please be in Edit Mode and select a mesh first."

    unit = _scene_length_unit(context.scene)
    bm = bmesh.from_edit_mesh(obj.data)
    try:
        sel_edges = [e for e in bm.edges if e.select]
        if not sel_edges:
            return None, "Please select Edge"

        mw = obj.matrix_world
        scale_len = context.scene.unit_settings.scale_length or 1.0

        def edge_len_meters(edge):
            v1 = mw @ edge.verts[0].co
            v2 = mw @ edge.verts[1].co
            return (v2 - v1).length * scale_len

        lengths_u = [_meters_to_unit(edge_len_meters(e), unit) for e in sel_edges]
        short = unit_short(unit)

        active_edge = next(
            (elem for elem in reversed(bm.select_history) if isinstance(elem, bmesh.types.BMEdge)),
            None,
        )
        active_len = (
            _meters_to_unit(edge_len_meters(active_edge), unit)
            if active_edge is not None
            else lengths_u[-1]
        )

        active_text = f"{active_len:.4f} {short}"
        rows = [("Active Edge", active_text)]
        if len(lengths_u) > 1:
            total = sum(lengths_u)
            avg = total / len(lengths_u)
            total_text = f"{total:.4f} {short}"
            rows.extend(
                [
                    ("Selected", str(len(lengths_u))),
                    ("Total", total_text),
                    ("Average", f"{avg:.4f} {short}"),
                ]
            )
            utils_tools.clipboard(f"{total:.6f} {short}")
        else:
            utils_tools.clipboard(f"{active_len:.6f} {short}")
        return rows, None
    finally:
        bmesh.update_edit_mesh(obj.data, loop_triangles=False)


def _elem_world_point(elem, matrix_world):
    """Representative world-space point for a bmesh element."""
    if isinstance(elem, bmesh.types.BMVert):
        return matrix_world @ elem.co
    if isinstance(elem, bmesh.types.BMEdge):
        mid = (elem.verts[0].co + elem.verts[1].co) * 0.5
        return matrix_world @ mid
    if isinstance(elem, bmesh.types.BMFace):
        return matrix_world @ elem.calc_center_median()
    raise TypeError(f"Unsupported element type: {type(elem)!r}")


def _edit_selection_pair(context, bm):
    """Return ``((elem_a, elem_b), None)`` or ``(None, error)``."""
    vert_m, edge_m, face_m = context.tool_settings.mesh_select_mode
    if vert_m:
        elems = [v for v in bm.verts if v.select]
        elem_type = bmesh.types.BMVert
        kind = "vertices"
    elif edge_m:
        elems = [e for e in bm.edges if e.select]
        elem_type = bmesh.types.BMEdge
        kind = "edges"
    elif face_m:
        elems = [f for f in bm.faces if f.select]
        elem_type = bmesh.types.BMFace
        kind = "faces"
    else:
        return None, "No mesh select mode active."

    if len(elems) != 2:
        return None, f"Please select exactly 2 {kind}."

    hist = [e for e in bm.select_history if isinstance(e, elem_type)]
    if len(hist) >= 2:
        return (hist[-2], hist[-1]), None
    return (elems[0], elems[1]), None


def distance_measure(context=None):
    """Measure distance between two selections (Object or Edit Mode).

    Returns ``(distance, unit_short, None)`` on success, or
    ``(None, None, error_message)`` on failure.

    - Object Mode: distance between origins of exactly two selected objects.
    - Edit Mode: distance between representative points of exactly two
      selected vertices (position), edges (midpoint), or faces (center),
      according to the active mesh select mode.
    """
    ctx = context or bpy.context
    scene = ctx.scene
    unit = _scene_length_unit(scene)
    short = unit_short(unit)
    scale_len = scene.unit_settings.scale_length or 1.0

    if ctx.mode == "OBJECT":
        sel = list(ctx.selected_objects)
        if len(sel) != 2:
            return None, None, "Please select exactly 2 objects."
        obj_a, obj_b = sel
        dist_bu = (obj_b.matrix_world.translation - obj_a.matrix_world.translation).length
        dist_u = _meters_to_unit(dist_bu * scale_len, unit)
        utils_tools.clipboard(f"{dist_u:.6f} {short}")
        return float(dist_u), short, None

    if ctx.mode == "EDIT_MESH":
        obj = ctx.active_object
        if not (obj and obj.type == "MESH"):
            return None, None, "Please select a mesh in Edit Mode."
        bm = bmesh.from_edit_mesh(obj.data)
        try:
            pair, err = _edit_selection_pair(ctx, bm)
            if err:
                return None, None, err
            elem_a, elem_b = pair
            mw = obj.matrix_world
            p_a = _elem_world_point(elem_a, mw)
            p_b = _elem_world_point(elem_b, mw)
            dist_u = _meters_to_unit((p_b - p_a).length * scale_len, unit)
            utils_tools.clipboard(f"{dist_u:.6f} {short}")
            return float(dist_u), short, None
        finally:
            bmesh.update_edit_mesh(obj.data, loop_triangles=False)

    return None, None, "Distance works in Object or Edit Mode only."


def distance_calculator(context=None) -> float:
    """Backward-compatible wrapper around :func:`distance_measure`.

    Returns the distance as a float, or raises ``RuntimeError`` on failure.
    """
    dist, _short, err = distance_measure(context)
    if err:
        raise RuntimeError(err)
    return dist
