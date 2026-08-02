"""Attributes Control — list / filter / set mesh attribute values.

MESH tab button + DuckXMenu entry (Object Mode and Edit Mesh).
"""

import bmesh
import bpy
from bpy.props import (
    BoolProperty,
    CollectionProperty,
    EnumProperty,
    FloatProperty,
    FloatVectorProperty,
    IntProperty,
    StringProperty,
)
from bpy.types import Operator, Panel, PropertyGroup, UIList

from ..core import registry
from ..icons import icons


# ---------------------------------------------------------------------------
# Labels / filter keys
# ---------------------------------------------------------------------------

# (RNA data_type, UI label, scene prop suffix)
_DATA_TYPES = (
    ("FLOAT", "Float", "float"),
    ("INT", "Integer", "int"),
    ("INT8", "8-Bit Integer", "int8"),
    ("BOOLEAN", "Boolean", "boolean"),
    ("FLOAT_VECTOR", "Vector", "float_vector"),
    ("FLOAT2", "2D Vector", "float2"),
    ("INT32_2D", "2D Integer Vector", "int32_2d"),
    ("FLOAT_COLOR", "Color", "float_color"),
    ("BYTE_COLOR", "Byte Color", "byte_color"),
    ("QUATERNION", "Quaternion", "quaternion"),
    ("FLOAT4X4", "4x4 Matrix", "float4x4"),
    ("STRING", "String", "string"),
)

# (RNA domain, UI label, scene prop suffix, icon)
_DOMAINS = (
    ("POINT", "Vertex", "point", "VERTEXSEL"),
    ("EDGE", "Edge", "edge", "EDGESEL"),
    ("FACE", "Face", "face", "FACESEL"),
    ("CORNER", "Face Corner", "corner", "UV"),
    ("CURVE", "Spline", "curve", "CURVE_DATA"),
    ("INSTANCE", "Instance", "instance", "EMPTY_AXIS"),
)

_DOMAIN_LABEL = {domain: label for domain, label, _suffix, _icon in _DOMAINS}
_TYPE_LABEL = {dt: label for dt, label, _ in _DATA_TYPES}


def _type_filter_prop(suffix):
    return f"attr_filter_{suffix}"


def _domain_filter_prop(suffix):
    return f"attr_domain_{suffix}"


def _enabled_data_types(props_):
    return {
        dt
        for dt, _label, suffix in _DATA_TYPES
        if getattr(props_, _type_filter_prop(suffix), False)
    }


def _enabled_domains(props_):
    return {
        domain
        for domain, _label, suffix, _icon in _DOMAINS
        if getattr(props_, _domain_filter_prop(suffix), False)
    }


def _filter_popover_text(kind, enabled, total, labels):
    if len(enabled) == total:
        return f"{kind}: All"
    if not enabled:
        return f"{kind}: None"
    if len(enabled) == 1:
        key = next(iter(enabled))
        return f"{kind}: {labels.get(key, key)}"
    return f"{kind}: {len(enabled)}/{total}"


def _type_filter_popover_text(props_):
    return _filter_popover_text(
        "Data Type",
        _enabled_data_types(props_),
        len(_DATA_TYPES),
        _TYPE_LABEL,
    )


def _domain_filter_popover_text(props_):
    return _filter_popover_text(
        "Domain",
        _enabled_domains(props_),
        len(_DOMAINS),
        _DOMAIN_LABEL,
    )


# ---------------------------------------------------------------------------
# PropertyGroups / UIList
# ---------------------------------------------------------------------------

class Duckx_AttributeListItem(PropertyGroup):
    name: StringProperty()
    data_type: StringProperty()
    domain: StringProperty()
    meta: StringProperty()


class DUCKX_UL_Attributes(UIList):
    bl_idname = "DUCKX_UL_attributes"

    def draw_item(
        self, context, layout, data, item, icon, active_data, active_propname, index
    ):
        if self.layout_type in {"DEFAULT", "COMPACT"}:
            row = layout.row(align=True)
            row.label(text=item.name, icon="SPREADSHEET")
            right = row.row(align=True)
            right.alignment = "RIGHT"
            right.enabled = False
            right.label(text=item.meta)
        elif self.layout_type == "GRID":
            layout.alignment = "CENTER"
            layout.label(text=item.name)


# ---------------------------------------------------------------------------
# Scene props (filter prefs persist across invokes)
# ---------------------------------------------------------------------------

def _on_use_prefix_update(self, context):
    """When Prefix filter is turned on, ensure a default of DUX_."""
    if self.attr_use_prefix and not (self.attr_prefix or "").strip():
        self.attr_prefix = "DUX_"
    _refresh_attribute_list(context)


def _on_filter_changed(self, context):
    _refresh_attribute_list(context)


props = {
    **{
        _type_filter_prop(suffix): BoolProperty(
            name=label,
            description=f"Show {label} attributes",
            default=True,
            update=_on_filter_changed,
        )
        for _dt, label, suffix in _DATA_TYPES
    },
    **{
        _domain_filter_prop(suffix): BoolProperty(
            name=label,
            description=f"Show attributes on {label} domain",
            # Face Corner off by default so UV maps don't clutter the list.
            default=(_domain != "CORNER"),
            update=_on_filter_changed,
        )
        for _domain, label, suffix, _icon in _DOMAINS
    },
    "attr_use_prefix": BoolProperty(
        name="Prefix",
        description="Only show attributes whose name starts with the prefix",
        default=False,
        update=_on_use_prefix_update,
    ),
    "attr_prefix": StringProperty(
        name="Prefix",
        description="Attribute name prefix filter",
        default="DUX_",
        update=_on_filter_changed,
    ),
    "attr_list": CollectionProperty(type=Duckx_AttributeListItem),
    "attr_list_index": IntProperty(name="Attribute Index", default=0),
}


class DUCKX_PT_AttrDataTypeFilter(Panel):
    """Popover body: boolean toggles per attribute data type."""

    bl_label = "Data Type"
    bl_idname = "DUCKX_PT_attr_data_type_filter"
    bl_space_type = "VIEW_3D"
    bl_region_type = "WINDOW"
    bl_options = {"INSTANCED"}

    def draw(self, context):
        props_ = context.scene.duckx_tools
        layout = self.layout
        col = layout.column(align=True)
        for _dt, label, suffix in _DATA_TYPES:
            col.prop(props_, _type_filter_prop(suffix), text=label)


class DUCKX_PT_AttrDomainFilter(Panel):
    """Popover body: boolean toggles per attribute domain."""

    bl_label = "Domain"
    bl_idname = "DUCKX_PT_attr_domain_filter"
    bl_space_type = "VIEW_3D"
    bl_region_type = "WINDOW"
    bl_options = {"INSTANCED"}

    def draw(self, context):
        props_ = context.scene.duckx_tools
        layout = self.layout
        col = layout.column(align=True)
        for _domain, label, suffix, icon in _DOMAINS:
            col.prop(props_, _domain_filter_prop(suffix), text=label, icon=icon)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _mesh_object(context):
    obj = context.active_object
    if obj is None or obj.type != "MESH":
        return None
    return obj


def _attr_meta(attr):
    domain = _DOMAIN_LABEL.get(attr.domain, attr.domain)
    dtype = _TYPE_LABEL.get(attr.data_type, attr.data_type)
    return f"{domain} — {dtype}"


def _iter_filtered_attributes(mesh, enabled_types, enabled_domains, use_prefix, prefix):
    prefix = prefix or ""
    for attr in mesh.attributes:
        if attr.data_type not in enabled_types:
            continue
        if attr.domain not in enabled_domains:
            continue
        if use_prefix and not attr.name.startswith(prefix):
            continue
        yield attr


def _refresh_attribute_list(context):
    if context is None or getattr(context, "scene", None) is None:
        return
    props_ = getattr(context.scene, "duckx_tools", None)
    if props_ is None or not hasattr(props_, "attr_list"):
        return

    obj = _mesh_object(context)
    prev_name = None
    if 0 <= props_.attr_list_index < len(props_.attr_list):
        prev_name = props_.attr_list[props_.attr_list_index].name

    props_.attr_list.clear()
    if obj is None:
        props_.attr_list_index = 0
        return

    enabled_types = _enabled_data_types(props_)
    enabled_domains = _enabled_domains(props_)
    new_index = 0
    for i, attr in enumerate(
        _iter_filtered_attributes(
            obj.data,
            enabled_types,
            enabled_domains,
            props_.attr_use_prefix,
            props_.attr_prefix,
        )
    ):
        item = props_.attr_list.add()
        item.name = attr.name
        item.data_type = attr.data_type
        item.domain = attr.domain
        item.meta = _attr_meta(attr)
        if prev_name and attr.name == prev_name:
            new_index = i

    props_.attr_list_index = new_index if props_.attr_list else 0


def _active_list_item(props_):
    if props_ is None or not props_.attr_list:
        return None
    idx = props_.attr_list_index
    if 0 <= idx < len(props_.attr_list):
        return props_.attr_list[idx]
    return None


def _in_edit_mesh(obj):
    return obj is not None and obj.type == "MESH" and obj.mode == "EDIT"


def _read_element_value(data_item, dt):
    if dt in {"FLOAT", "INT", "INT8", "BOOLEAN", "STRING", "QUATERNION"}:
        return data_item.value
    if dt in {"FLOAT_VECTOR", "FLOAT2", "INT32_2D"}:
        return tuple(data_item.vector)
    if dt in {"FLOAT_COLOR", "BYTE_COLOR"}:
        return tuple(data_item.color)
    return None


def _mean_of_values(values, dt):
    """Mean (or representative) value — same idea as Mean Bevel Weight."""
    if not values:
        return None
    if dt == "BOOLEAN":
        # Uniform → that value; mixed → False (unchecked), like a partial state.
        return all(bool(v) for v in values)
    if dt in {"FLOAT", "INT", "INT8"}:
        return sum(values) / len(values)
    if dt in {"FLOAT_VECTOR", "FLOAT2", "INT32_2D", "FLOAT_COLOR", "BYTE_COLOR", "QUATERNION"}:
        size = len(values[0])
        return tuple(sum(v[i] for v in values) / len(values) for i in range(size))
    if dt == "STRING":
        return values[0]
    return values[0]


def _read_via_bmesh(mesh, attr_name, domain, dt, indices):
    """Read values from the edit bmesh (live Edit Mode data)."""
    layer_type = _BMESH_LAYER_TYPE.get(dt)
    seq_name = _BMESH_DOMAIN.get(domain)
    if not layer_type or not seq_name or not indices:
        return None

    bm = bmesh.from_edit_mesh(mesh)
    seq = getattr(bm, seq_name)
    seq.ensure_lookup_table()
    layers = getattr(seq.layers, layer_type, None)
    if layers is None:
        return None
    layer = layers.get(attr_name)
    if layer is None:
        return None

    values = []
    for i in indices:
        if 0 <= i < len(seq):
            values.append(seq[i][layer])
    return _mean_of_values(values, dt)


def _read_sample_value(obj, attr, indices=None):
    """Read current sample/mean value for the attribute.

    Edit Mode reads through bmesh so the Value field matches the selection
    (same idea as Mean Bevel Weight). Object Mode reads attribute RNA.
    """
    dt = attr.data_type
    if _in_edit_mesh(obj):
        if not indices:
            return None
        sample = _read_via_bmesh(obj.data, attr.name, attr.domain, dt, indices)
        if sample is not None:
            return sample
        # Fallback: RNA may still be readable for some attribute types.
    data = attr.data
    if len(data) == 0:
        return None
    if indices:
        values = [
            _read_element_value(data[i], dt)
            for i in indices
            if 0 <= i < len(data)
        ]
        values = [v for v in values if v is not None]
        return _mean_of_values(values, dt)
    return _read_element_value(data[0], dt)


def _value_for_data_type(dt, values):
    """Map operator value fields to a concrete attribute payload."""
    if dt == "FLOAT":
        return values["float"]
    if dt in {"INT", "INT8"}:
        return int(values["int"])
    if dt == "BOOLEAN":
        return bool(values["bool"])
    if dt == "FLOAT2":
        return tuple(values["vec2"])
    if dt == "INT32_2D":
        v = values["vec2"]
        return (int(v[0]), int(v[1]))
    if dt == "FLOAT_VECTOR":
        return tuple(values["vec3"])
    if dt in {"FLOAT_COLOR", "BYTE_COLOR"}:
        return tuple(values["color"])
    if dt == "QUATERNION":
        return tuple(values["quat"])
    return None


def _write_attribute_element(data_item, dt, value):
    if dt in {"FLOAT", "INT", "INT8", "BOOLEAN", "QUATERNION"}:
        data_item.value = value
    elif dt in {"FLOAT2", "INT32_2D", "FLOAT_VECTOR"}:
        data_item.vector = value
    elif dt in {"FLOAT_COLOR", "BYTE_COLOR"}:
        data_item.color = value
    else:
        raise ValueError(dt)


# domain → (bmesh sequence name, layer collection name by data_type)
_BMESH_DOMAIN = {
    "POINT": "verts",
    "EDGE": "edges",
    "FACE": "faces",
    "CORNER": "loops",
}

_BMESH_LAYER_TYPE = {
    "FLOAT": "float",
    "INT": "int",
    "BOOLEAN": "bool",
    "FLOAT_VECTOR": "float_vector",
    "FLOAT_COLOR": "float_color",
    "BYTE_COLOR": "color",
    "STRING": "string",
}


def _selected_domain_indices(mesh, domain):
    """Indices of selected elements for ``domain`` while in Edit Mode."""
    bm = bmesh.from_edit_mesh(mesh)
    if domain == "POINT":
        bm.verts.ensure_lookup_table()
        indices = [v.index for v in bm.verts if v.select]
        # Face/edge selection still implies their vertices.
        if not indices:
            bm.edges.ensure_lookup_table()
            bm.faces.ensure_lookup_table()
            seen = set()
            for e in bm.edges:
                if e.select:
                    for v in e.verts:
                        seen.add(v.index)
            for f in bm.faces:
                if f.select:
                    for v in f.verts:
                        seen.add(v.index)
            indices = sorted(seen)
        return indices
    if domain == "EDGE":
        bm.edges.ensure_lookup_table()
        indices = [e.index for e in bm.edges if e.select]
        if not indices:
            # Vertex selection → edges whose both verts are selected.
            indices = [
                e.index for e in bm.edges if e.verts[0].select and e.verts[1].select
            ]
        return indices
    if domain == "FACE":
        bm.faces.ensure_lookup_table()
        indices = [f.index for f in bm.faces if f.select]
        if not indices:
            # Vert/edge mode: faces with all vertices selected.
            indices = [
                f.index for f in bm.faces if all(v.select for v in f.verts)
            ]
        if not indices and bm.faces.active is not None:
            indices = [bm.faces.active.index]
        return indices
    if domain == "CORNER":
        bm.faces.ensure_lookup_table()
        face_indices = _selected_domain_indices(mesh, "FACE")
        indices = []
        for fi in face_indices:
            if 0 <= fi < len(bm.faces):
                indices.extend(loop.index for loop in bm.faces[fi].loops)
        return indices
    return []


def _apply_via_bmesh(mesh, attr_name, domain, dt, value, indices):
    """Write selected elements through bmesh (stays in Edit Mode)."""
    layer_type = _BMESH_LAYER_TYPE.get(dt)
    seq_name = _BMESH_DOMAIN.get(domain)
    if not layer_type or not seq_name:
        return False

    bm = bmesh.from_edit_mesh(mesh)
    seq = getattr(bm, seq_name)
    seq.ensure_lookup_table()
    layers = getattr(seq.layers, layer_type, None)
    if layers is None:
        return False
    layer = layers.get(attr_name)
    if layer is None:
        return False

    for i in indices:
        if 0 <= i < len(seq):
            seq[i][layer] = value
    bmesh.update_edit_mesh(mesh, loop_triangles=False, destructive=False)
    return True


def _apply_attribute_value(context, obj, attr_name, values, indices=None):
    """Set attribute values on ``indices`` (selection) or every element.

    Edit Mode prefers bmesh writes so only the selection changes — same
    behaviour as Mean Bevel Weight / Crease.
    """
    mesh = obj.data
    attr = mesh.attributes.get(attr_name)
    if attr is None:
        return False, f"Attribute '{attr_name}' not found"

    dt = attr.data_type
    if dt in {"STRING", "FLOAT4X4"}:
        return False, f"{dt} attributes cannot be set here"

    value = _value_for_data_type(dt, values)
    if value is None:
        return False, f"Unsupported type: {dt}"

    edit = _in_edit_mesh(obj)
    if edit:
        if attr.domain not in _BMESH_DOMAIN:
            return False, f"Unsupported domain in Edit Mode: {attr.domain}"
        if indices is None:
            indices = _selected_domain_indices(mesh, attr.domain)
        if not indices:
            return False, "Nothing selected to set"

        # Preferred path: edit selected elements only, no mode switch.
        if _apply_via_bmesh(mesh, attr_name, attr.domain, dt, value, indices):
            return True, None

        # Fallback for types without a bmesh layer (e.g. INT8, QUATERNION).
        bpy.ops.object.mode_set(mode="OBJECT")
        try:
            attr = mesh.attributes.get(attr_name)
            if attr is None:
                return False, f"Attribute '{attr_name}' not found"
            data = attr.data
            for i in indices:
                if 0 <= i < len(data):
                    _write_attribute_element(data[i], dt, value)
            mesh.update()
        finally:
            if context.mode != "EDIT_MESH":
                bpy.ops.object.mode_set(mode="EDIT")
        return True, None

    # Object Mode: write every element.
    data = attr.data
    for i in range(len(data)):
        _write_attribute_element(data[i], dt, value)
    mesh.update()
    return True, None


def _tag_view3d_redraw(context):
    screen = getattr(context, "screen", None)
    if screen is None:
        return
    for area in screen.areas:
        if area.type == "VIEW_3D":
            area.tag_redraw()


# ---------------------------------------------------------------------------
# Operator
# ---------------------------------------------------------------------------

class Duckx_OT_AttributesControl(Operator):
    bl_idname = "duckx_tools.attributes_control"
    bl_label = "Attributes Control"
    bl_description = (
        "Show mesh attributes with data-type / prefix filters and set values "
        "(Value applies in realtime)"
    )
    bl_options = {"REGISTER", "UNDO"}

    value_float: FloatProperty(name="Value", default=0.0)
    value_int: IntProperty(name="Value", default=0)
    value_bool: BoolProperty(name="Value", default=False)
    value_vec2: FloatVectorProperty(name="Value", size=2, default=(0.0, 0.0))
    value_vec3: FloatVectorProperty(
        name="Value", size=3, default=(0.0, 0.0, 0.0)
    )
    value_color: FloatVectorProperty(
        name="Value",
        size=4,
        subtype="COLOR",
        min=0.0,
        max=1.0,
        default=(1.0, 1.0, 1.0, 1.0),
    )
    value_quat: FloatVectorProperty(
        name="Value", size=4, default=(1.0, 0.0, 0.0, 0.0)
    )

    @classmethod
    def poll(cls, context):
        return _mesh_object(context) is not None

    def _filter_key(self, context):
        props_ = context.scene.duckx_tools
        obj = _mesh_object(context)
        obj_name = obj.name if obj else ""
        type_flags = tuple(
            getattr(props_, _type_filter_prop(suffix))
            for _dt, _label, suffix in _DATA_TYPES
        )
        domain_flags = tuple(
            getattr(props_, _domain_filter_prop(suffix))
            for _domain, _label, suffix, _icon in _DOMAINS
        )
        return (
            obj_name,
            type_flags,
            domain_flags,
            props_.attr_use_prefix,
            props_.attr_prefix,
        )

    def _capture_indices(self, context, domain):
        """Snapshot selection for the attribute domain (Edit Mode only)."""
        obj = _mesh_object(context)
        if _in_edit_mesh(obj) and domain in _BMESH_DOMAIN:
            self._target_indices = _selected_domain_indices(obj.data, domain)
        else:
            self._target_indices = None

    def _current_values(self):
        return {
            "float": self.value_float,
            "int": self.value_int,
            "bool": self.value_bool,
            "vec2": self.value_vec2,
            "vec3": self.value_vec3,
            "color": self.value_color,
            "quat": self.value_quat,
        }

    def _values_key(self):
        return (
            float(self.value_float),
            int(self.value_int),
            bool(self.value_bool),
            tuple(self.value_vec2),
            tuple(self.value_vec3),
            tuple(self.value_color),
            tuple(self.value_quat),
        )

    def _remember_values_key(self):
        self._last_values_key = self._values_key()

    def _apply_live(self, context):
        """Write current Value into the mesh (selection in Edit Mode)."""
        obj = _mesh_object(context)
        if obj is None:
            return False, "No active mesh"
        props_ = context.scene.duckx_tools
        item = _active_list_item(props_)
        if item is None:
            return False, "No attribute selected"
        attr = obj.data.attributes.get(item.name)
        if attr is None:
            return False, f"Attribute '{item.name}' not found"

        if _in_edit_mesh(obj):
            self._capture_indices(context, attr.domain)
            indices = getattr(self, "_target_indices", None)
            if not indices:
                return False, "Nothing selected to set"
        else:
            indices = None

        ok, err = _apply_attribute_value(
            context, obj, item.name, self._current_values(), indices=indices
        )
        if ok:
            _tag_view3d_redraw(context)
        return ok, err

    def _sync_value_from_selection(self, context, force=False):
        props_ = context.scene.duckx_tools
        item = _active_list_item(props_)
        obj = _mesh_object(context)
        if item is None or obj is None:
            self._last_attr_name = ""
            self._target_indices = None
            return

        attr = obj.data.attributes.get(item.name)
        if attr is None:
            return

        name_changed = item.name != getattr(self, "_last_attr_name", None)
        if not name_changed and not force:
            return

        self._last_attr_name = item.name
        self._capture_indices(context, attr.domain)

        indices = getattr(self, "_target_indices", None)
        # Edit Mode: mean of selection (like Mean Bevel Weight). Object: first.
        sample = _read_sample_value(
            obj, attr, indices if _in_edit_mesh(obj) else None
        )

        if sample is None:
            dt = attr.data_type
            if dt == "FLOAT":
                self.value_float = 0.0
            elif dt in {"INT", "INT8"}:
                self.value_int = 0
            elif dt == "BOOLEAN":
                self.value_bool = False
        else:
            dt = attr.data_type
            if dt == "FLOAT":
                self.value_float = float(sample)
            elif dt in {"INT", "INT8"}:
                self.value_int = int(round(sample))
            elif dt == "BOOLEAN":
                self.value_bool = bool(sample)
            elif dt in {"FLOAT2", "INT32_2D"}:
                self.value_vec2 = (float(sample[0]), float(sample[1]))
            elif dt == "FLOAT_VECTOR":
                self.value_vec3 = tuple(float(x) for x in sample[:3])
            elif dt in {"FLOAT_COLOR", "BYTE_COLOR"}:
                self.value_color = tuple(float(x) for x in sample[:4])
            elif dt == "QUATERNION":
                self.value_quat = tuple(float(x) for x in sample[:4])

        # Suppress live-apply until the user edits Value.
        self._remember_values_key()

    def invoke(self, context, event):
        props_ = context.scene.duckx_tools
        if props_.attr_use_prefix and not (props_.attr_prefix or "").strip():
            props_.attr_prefix = "DUX_"

        self._last_attr_name = ""
        self._target_indices = None
        self._live_enabled = False
        self._cached_filter_key = self._filter_key(context)
        _refresh_attribute_list(context)
        self._sync_value_from_selection(context, force=True)
        self._live_enabled = True
        # Popup without OK / Cancel — click outside to dismiss.
        return context.window_manager.invoke_popup(self, width=280)

    def check(self, context):
        # Keep dialog live when filters / list / Value change.
        key = self._filter_key(context)
        props_ = context.scene.duckx_tools
        item = _active_list_item(props_)
        name = item.name if item else ""
        index = props_.attr_list_index

        changed = False
        if key != getattr(self, "_cached_filter_key", None):
            self._cached_filter_key = key
            self._last_attr_name = ""
            _refresh_attribute_list(context)
            changed = True

        if index != getattr(self, "_cached_list_index", None):
            self._cached_list_index = index
            changed = True

        if name != getattr(self, "_last_attr_name", None):
            self._sync_value_from_selection(context)
            changed = True

        # Realtime apply: props-dialog calls check() when operator props change.
        values_key = self._values_key()
        if (
            getattr(self, "_live_enabled", False)
            and values_key != getattr(self, "_last_values_key", None)
        ):
            self._last_values_key = values_key
            self._apply_live(context)
            changed = True

        return changed

    def draw(self, context):
        layout = self.layout
        props_ = context.scene.duckx_tools
        obj = _mesh_object(context)

        # Sync value fields when the UIList selection changes (scene prop).
        self._sync_value_from_selection(context)

        box = layout.box()
        col = box.column(align=True)
        row = col.row(align=True)
        row.popover(
            panel=DUCKX_PT_AttrDomainFilter.bl_idname,
            text=_domain_filter_popover_text(props_),
        )
        row.popover(
            panel=DUCKX_PT_AttrDataTypeFilter.bl_idname,
            text=_type_filter_popover_text(props_),
        )
        row = col.row(align=True)
        row.prop(props_, "attr_use_prefix", text="Prefix")
        sub = row.row(align=True)
        sub.enabled = props_.attr_use_prefix
        sub.prop(props_, "attr_prefix", text="")

        box = layout.box()
        if obj is None:
            box.label(text="No active mesh", icon="ERROR")
            return

        box.label(text=f"Attributes — {obj.name}")
        row = box.row()
        row.template_list(
            DUCKX_UL_Attributes.bl_idname,
            "",
            props_,
            "attr_list",
            props_,
            "attr_list_index",
            rows=6,
        )
        side = row.column(align=True)
        side.operator(
            Duckx_OT_AttributeAdd.bl_idname, text="", icon="ADD"
        )
        side.operator(
            Duckx_OT_AttributeRemove.bl_idname, text="", icon="REMOVE"
        )

        if not props_.attr_list:
            box.label(text="No matching attributes", icon="INFO")
            return

        item = _active_list_item(props_)
        if item is None:
            return

        attr = obj.data.attributes.get(item.name)
        if attr is None:
            return

        box = layout.box()
        col = box.column(align=True)
        dt = attr.data_type
        indices = getattr(self, "_target_indices", None)
        if _in_edit_mesh(obj):
            n = len(indices) if indices else 0
            col.label(text=f"Mean of {n} selected" if n else "Nothing selected")
        live = _in_edit_mesh(obj)
        value_enabled = (not live) or bool(indices)
        col.enabled = value_enabled

        if dt == "FLOAT":
            col.prop(self, "value_float", text="Value")
        elif dt in {"INT", "INT8"}:
            col.prop(self, "value_int", text="Value")
        elif dt == "BOOLEAN":
            col.prop(self, "value_bool", text="Value", toggle=True)
        elif dt in {"FLOAT2", "INT32_2D"}:
            col.prop(self, "value_vec2", text="")
        elif dt == "FLOAT_VECTOR":
            col.prop(self, "value_vec3", text="")
        elif dt in {"FLOAT_COLOR", "BYTE_COLOR"}:
            col.prop(self, "value_color", text="")
        elif dt == "QUATERNION":
            col.prop(self, "value_quat", text="")
        elif dt == "STRING":
            col.enabled = True
            col.label(text="String attributes are view-only", icon="INFO")
        elif dt == "FLOAT4X4":
            col.enabled = True
            col.label(text="Matrix attributes are view-only", icon="INFO")
        else:
            col.enabled = True
            col.label(text=f"Unsupported type: {dt}", icon="ERROR")

    def execute(self, context):
        # Popup is dismissed by clicking outside; values are already applied live.
        self._live_enabled = False
        return {"FINISHED"}

    def cancel(self, context):
        # Popup dismiss must return None (not a set).
        self._live_enabled = False


# ---------------------------------------------------------------------------
# Add / Remove attributes
# ---------------------------------------------------------------------------

_ADD_DOMAIN_ITEMS = (
    ("POINT", "Vertex", "Store on vertices"),
    ("EDGE", "Edge", "Store on edges"),
    ("FACE", "Face", "Store on faces"),
    ("CORNER", "Face Corner", "Store on face corners"),
)

_ADD_TYPE_ITEMS = tuple(
    (dt, label, label) for dt, label, _suffix in _DATA_TYPES
)


class Duckx_OT_AttributeAdd(Operator):
    bl_idname = "duckx_tools.attribute_add"
    bl_label = "Add Attribute"
    bl_description = "Create a new mesh attribute"
    bl_options = {"REGISTER", "UNDO"}

    name: StringProperty(name="Name", default="Attribute")
    domain: EnumProperty(
        name="Domain",
        items=_ADD_DOMAIN_ITEMS,
        default="POINT",
    )
    data_type: EnumProperty(
        name="Data Type",
        items=_ADD_TYPE_ITEMS,
        default="FLOAT",
    )

    @classmethod
    def poll(cls, context):
        return _mesh_object(context) is not None

    def invoke(self, context, event):
        props_ = context.scene.duckx_tools
        if props_.attr_use_prefix:
            prefix = (props_.attr_prefix or "DUX_").strip() or "DUX_"
            if not self.name.startswith(prefix):
                self.name = f"{prefix}Attribute"
        return context.window_manager.invoke_props_dialog(self, width=260)

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        col = layout.column()
        col.prop(self, "name")
        col.prop(self, "domain")
        col.prop(self, "data_type")

    def execute(self, context):
        obj = _mesh_object(context)
        if obj is None:
            return {"CANCELLED"}

        name = (self.name or "").strip()
        if not name:
            self.report({"WARNING"}, "Name cannot be empty")
            return {"CANCELLED"}

        mesh = obj.data
        if mesh.attributes.get(name) is not None:
            self.report({"WARNING"}, f"Attribute '{name}' already exists")
            return {"CANCELLED"}

        try:
            mesh.attributes.new(
                name=name, type=self.data_type, domain=self.domain
            )
        except RuntimeError as exc:
            self.report({"WARNING"}, str(exc))
            return {"CANCELLED"}

        _refresh_attribute_list(context)
        # Select the newly created attribute in the filtered list.
        props_ = context.scene.duckx_tools
        for i, item in enumerate(props_.attr_list):
            if item.name == name:
                props_.attr_list_index = i
                break

        self.report({"INFO"}, f"Added '{name}'")
        return {"FINISHED"}


class Duckx_OT_AttributeRemove(Operator):
    bl_idname = "duckx_tools.attribute_remove"
    bl_label = "Remove Attribute"
    bl_description = "Remove the selected mesh attribute"
    bl_options = {"REGISTER", "UNDO"}

    name: StringProperty(
        name="Name",
        description="Attribute to remove (empty = use list selection)",
        default="",
    )

    @classmethod
    def poll(cls, context):
        return _mesh_object(context) is not None

    def execute(self, context):
        obj = _mesh_object(context)
        if obj is None:
            return {"CANCELLED"}

        name = (self.name or "").strip()
        if not name:
            item = _active_list_item(context.scene.duckx_tools)
            if item is None:
                self.report({"WARNING"}, "No attribute selected")
                return {"CANCELLED"}
            name = item.name

        attr = obj.data.attributes.get(name)
        if attr is None:
            self.report({"WARNING"}, f"Attribute '{name}' not found")
            return {"CANCELLED"}
        if getattr(attr, "is_internal", False):
            self.report({"WARNING"}, f"Cannot remove internal attribute '{name}'")
            return {"CANCELLED"}

        try:
            obj.data.attributes.remove(attr)
        except RuntimeError as exc:
            self.report({"WARNING"}, str(exc))
            return {"CANCELLED"}

        _refresh_attribute_list(context)
        self.report({"INFO"}, f"Removed '{name}'")
        return {"FINISHED"}


# ---------------------------------------------------------------------------
# Panel / Menu
# ---------------------------------------------------------------------------

_PANEL_PREFIX = "DUX_"


def _format_display_value(value, dt):
    if value is None:
        return "—"
    if dt == "BOOLEAN":
        return "True" if value else "False"
    if dt in {"FLOAT", "INT", "INT8"}:
        if isinstance(value, float):
            return f"{value:.4g}"
        return str(int(value)) if dt in {"INT", "INT8"} else f"{float(value):.4g}"
    if isinstance(value, (tuple, list)):
        parts = []
        for x in value:
            if isinstance(x, float):
                parts.append(f"{x:.3g}")
            else:
                parts.append(str(x))
        return f"({', '.join(parts)})"
    return str(value)


def _panel_attr_value(obj, attr):
    """Representative value for the sidebar row (selection mean / first)."""
    indices = None
    if _in_edit_mesh(obj) and attr.domain in _BMESH_DOMAIN:
        indices = _selected_domain_indices(obj.data, attr.domain) or None
    return _read_sample_value(obj, attr, indices)


def _iter_prefix_attributes(mesh, prefix=_PANEL_PREFIX):
    for attr in mesh.attributes:
        if getattr(attr, "is_internal", False):
            continue
        if attr.name.startswith(prefix):
            yield attr


def draw_section(self, context, layout, properties):
    row = layout.row(align=True)
    row.scale_y = 1.3
    row.operator(
        Duckx_OT_AttributesControl.bl_idname,
        text="Attributes Control",
        **icons("blender", "SPREADSHEET"),
    )

    obj = _mesh_object(context)
    box = layout.box()
    header = box.row(align=True)
    header.label(text=f"Prefix {_PANEL_PREFIX}")
    header.operator(Duckx_OT_AttributeAdd.bl_idname, text="", icon="ADD")

    if obj is None:
        box.label(text="No active mesh", icon="INFO")
        return

    dux_attrs = list(_iter_prefix_attributes(obj.data))
    if not dux_attrs:
        box.label(text=f"No {_PANEL_PREFIX} attributes", icon="INFO")
        return

    col = box.column(align=True)
    for attr in dux_attrs:
        value = _panel_attr_value(obj, attr)
        text = f"{attr.name} [ {_format_display_value(value, attr.data_type)} ]"
        row = col.row(align=True)
        row.label(text=text, icon="SPREADSHEET")
        op = row.operator(
            Duckx_OT_AttributeRemove.bl_idname, text="", icon="REMOVE"
        )
        op.name = attr.name


def _draw_menu_entry(self, context):
    if context.area.type == "IMAGE_EDITOR":
        return
    if context.mode not in {"OBJECT", "EDIT_MESH"}:
        return
    layout = self.layout
    layout.operator_context = "INVOKE_DEFAULT"
    layout.operator(
        Duckx_OT_AttributesControl.bl_idname,
        text="Attributes Control",
        icon="SPREADSHEET",
    )


def register():
    registry.register_panel_section(
        "Attributes", draw_section, tab="MESH", expandable=True, order=25
    )
    registry.register_menu_section(
        "attributes_control",
        "Attributes Control",
        _draw_menu_entry,
        default_order=110,
        space="VIEW_3D",
    )


def unregister():
    registry.unregister_menu_section("attributes_control")
    registry.unregister_panel_section("Attributes")
