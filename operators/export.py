"""Collection export panel (FILE_RENDER) + Outliner entry.

Ported from ``_old/operators/export_tools.py``.
"""

import json
import os
from collections import OrderedDict

import bpy
from bpy.props import EnumProperty, StringProperty
from bpy.types import Operator

from ..core import registry
from ..icons import icons
from .func_core import collection_tools, utils_tools


def _selected_collections_only(context):
    cols = collection_tools.collections_from_selected_objects(context)
    if not cols and context.view_layer and context.view_layer.active_layer_collection:
        cols = [context.view_layer.active_layer_collection.collection]
    return cols


def _parse_group_key(raw):
    try:
        return json.loads(raw or "{}")
    except Exception:
        return {}


def _export_data(coll):
    try:
        return json.loads(coll.get("Duckx Export Data", "{}"))
    except Exception:
        return {}


class Duckx_OT_CollectionExport(Operator):
    bl_idname = "duckx_tools.collection_export"
    bl_label = "Collection Export"
    bl_options = {"REGISTER", "UNDO"}
    bl_description = "Export Collection"

    group_key: StringProperty(name="Group Key")

    def execute(self, context):
        key = _parse_group_key(self.group_key)
        k_fp = key.get("file_path", "")
        k_ft = key.get("file_type", "")

        targets = []
        for coll in _selected_collections_only(context):
            ed = _export_data(coll)
            if not key or (ed.get("file_path", "") == k_fp and ed.get("file_type", "") == k_ft):
                targets.append((coll, ed))

        for coll, ed in targets:
            file_type = ed.get("file_type", ".fbx")
            file_name = coll.name + file_type
            export_path = ed.get("file_path", "") + file_name

            try:
                dirname = os.path.dirname(export_path)
                if dirname and not os.path.exists(dirname):
                    os.makedirs(dirname)
            except Exception:
                self.report({"ERROR"}, "Export Error")
                return {"CANCELLED"}

            try:
                if not export_path:
                    continue
                if file_type == ".fbx":
                    bpy.ops.export_scene.fbx(
                        filepath=export_path,
                        check_existing=False,
                        use_selection=False,
                        object_types={"MESH", "OTHER", "EMPTY", "ARMATURE"},
                        use_custom_props=True,
                        global_scale=1.0,
                        add_leaf_bones=False,
                        bake_anim=False,
                        use_active_collection=True,
                    )
                    self.report({"INFO"}, f"Exported to: {export_path}")
                else:
                    self.report({"INFO"}, "Work Inprogress")
                    return {"FINISHED"}
            except Exception:
                self.report({"ERROR"}, "Export Error")

        return {"FINISHED"}


class DUCKX_OT_PickExportPath(Operator):
    bl_idname = "duckx_tools.pick_export_path"
    bl_label = "Pick Folder"

    group_key: StringProperty(name="Group Key")
    directory: StringProperty(subtype="DIR_PATH")

    def _default_dir(self, context):
        if self.directory:
            return self.directory
        if bpy.data.filepath:
            return os.path.dirname(bpy.path.abspath(bpy.data.filepath))
        return os.path.expanduser("~")

    def invoke(self, context, event):
        self.directory = self._default_dir(context)
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def execute(self, context):
        d = bpy.path.abspath(self.directory)
        if d and not d.endswith(os.sep):
            d += os.sep
        self.directory = d

        key = _parse_group_key(self.group_key)
        k_fp = key.get("file_path", "")
        k_ft = key.get("file_type", "")

        updated = 0
        for coll in _selected_collections_only(context):
            ed = _export_data(coll)
            if ed.get("file_path", "") == k_fp and ed.get("file_type", "") == k_ft:
                coll["Duckx Export Data"] = json.dumps(
                    {
                        "file_path": self.directory,
                        "file_type": ed.get("file_type", k_ft or ".fbx"),
                        "file_setting": ed.get("file_setting", ""),
                    }
                )
                updated += 1

        print(f"[DuckX] Updated {updated} selected collections to dir: {self.directory}")
        return {"FINISHED"}


class DUCKX_OT_PickFileType(Operator):
    bl_idname = "duckx_tools.pick_file_type"
    bl_label = "Pick File Type"
    bl_description = "Choose export file type for all collections in the same group"

    group_key: StringProperty(name="Group Key")
    file_type: EnumProperty(
        name="File Type",
        items=(
            (".fbx", "FBX (.fbx)", "Export as FBX"),
            (".obj", "OBJ (.obj)", "Export as OBJ"),
        ),
        default=".fbx",
    )
    export_settings: StringProperty(name="Export Settings", default="{}")

    def invoke(self, context, event):
        key = _parse_group_key(self.group_key)
        cur_ft = key.get("file_type", "")
        if cur_ft in {".fbx", ".obj"}:
            self.file_type = cur_ft
        return context.window_manager.invoke_props_dialog(self, width=320)

    def draw(self, context):
        self.layout.prop(self, "file_type", text="")

    def execute(self, context):
        key = _parse_group_key(self.group_key)
        k_fp = key.get("file_path", "")
        k_ft = key.get("file_type", "")

        updated = 0
        for coll in _selected_collections_only(context):
            ed = _export_data(coll)
            if ed.get("file_path", "") == k_fp and ed.get("file_type", "") == k_ft:
                ed["file_type"] = self.file_type
                coll["Duckx Export Data"] = json.dumps(ed)
                updated += 1

        print(f"[DuckX] Set file_type='{self.file_type}' for {updated} selected collections in group.")
        utils_tools.refresh_panel()
        return {"FINISHED"}


def _draw_outliner_collection_export(self, context):
    active_lc = context.view_layer.active_layer_collection
    if active_lc is None:
        return
    collection = bpy.data.collections.get(active_lc.collection.name)
    if collection is None:
        return
    if collection.get("Duckx Export Data") is None:
        return
    self.layout.operator(
        Duckx_OT_CollectionExport.bl_idname,
        text="Collection Export",
        **icons("duckx", "duckx_icon"),
    )


def draw_section(self, context, layout, properties):
    box = layout.box()
    col = box.column(align=True)
    col.label(text="Collection Export")

    cols = collection_tools.collections_from_selected_objects(context)

    groups = OrderedDict()
    for c in cols:
        ed = _export_data(c)
        fp = ed.get("file_path", "") or ""
        ft = ed.get("file_type", "") or ""
        key = (fp, ft)
        groups.setdefault(key, {"file_path": fp, "file_type": ft, "cols": []})
        groups[key]["cols"].append(c)

    for (fp, ft), info in groups.items():
        sub_box = col.box()

        header = sub_box.row(align=True)
        for c in info["cols"]:
            header.label(text=c.name, icon=collection_tools.collection_color_icon(c))

        row = sub_box.row(align=True)
        row.label(text=fp if fp else "Please select folder")

        group_key = json.dumps({"file_path": fp, "file_type": ft}, sort_keys=True)

        bt_ep = row.operator(
            DUCKX_OT_PickExportPath.bl_idname, text="", **icons("blender", "FILEBROWSER")
        )
        bt_ep.group_key = group_key

        sub = row.split(factor=1, align=True)
        sub.scale_x = 0.5
        bt_ft = sub.operator(DUCKX_OT_PickFileType.bl_idname, text=(ft if ft else ".fbx"))
        bt_ft.group_key = group_key

        bt_ex = row.operator(
            Duckx_OT_CollectionExport.bl_idname, text="", **icons("blender", "EXPORT")
        )
        bt_ex.group_key = group_key


def register():
    registry.register_panel_section(
        "Collection Export", draw_section, tab="FILE_RENDER", order=0
    )
    bpy.types.OUTLINER_MT_collection.prepend(_draw_outliner_collection_export)


def unregister():
    bpy.types.OUTLINER_MT_collection.remove(_draw_outliner_collection_export)
    registry.unregister_panel_section("Collection Export")
