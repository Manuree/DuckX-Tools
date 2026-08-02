"""UV flipping helpers.

Ported from ``_old/operators/func_core/uv_rotation_tools.py`` (renamed
here since the file only ever contained flipping logic, not rotation —
UV rotation math lives in ``uv_tools.py``).

Used by ``operators/flip.py``.
"""

import bpy
import bmesh


def flip_uv(x=True):
    """Flip UVs directly from the 3D View.

    x=True  -> flip along the U axis
    x=False -> flip along the V axis

    Edit Mode behaviour:
      1) If any face is selected -> flip every UV loop of the selected
         faces (ignoring UV selection).
      2) Else if any UV is selected -> flip only the selected UVs.
      3) Else -> flip the whole mesh.
    Object Mode: applies to every selected mesh object.
    """
    axis = 0 if x else 1
    ctx = bpy.context
    obj = ctx.active_object
    if not obj or obj.type != 'MESH':
        return

    if obj.mode == 'EDIT':
        me = obj.data
        bm = bmesh.from_edit_mesh(me)
        uv_layer = bm.loops.layers.uv.active
        if uv_layer is None:
            return

        faces_sel = [f for f in bm.faces if f.select]
        if faces_sel:
            for f in faces_sel:
                for loop in f.loops:
                    luv = loop[uv_layer]
                    uv = luv.uv
                    uv[axis] = 1.0 - uv[axis]
        else:
            any_uv_selected = any(loop[uv_layer].select for f in bm.faces for loop in f.loops)
            if any_uv_selected:
                for f in bm.faces:
                    for loop in f.loops:
                        luv = loop[uv_layer]
                        if luv.select:
                            uv = luv.uv
                            uv[axis] = 1.0 - uv[axis]
            else:
                for f in bm.faces:
                    for loop in f.loops:
                        luv = loop[uv_layer]
                        uv = luv.uv
                        uv[axis] = 1.0 - uv[axis]

        bmesh.update_edit_mesh(me, loop_triangles=False, destructive=False)

    else:
        targets = [o for o in (ctx.selected_objects or []) if o.type == 'MESH'] or [obj]
        for ob in targets:
            me = ob.data
            uv_act = me.uv_layers.active
            if not uv_act:
                continue
            for li in me.loops:
                uv = uv_act.data[li.index].uv
                uv[axis] = 1.0 - uv[axis]
            me.update()
