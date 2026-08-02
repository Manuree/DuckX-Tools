"""Append / update node groups from ``resources/nodes/<category>/``.

Plug-in for the NODES sidebar tab. Scanning is folder-based (geometry /
compositor / material) with a NodeTree.type filter so misplaced datablocks
do not appear under the wrong category.
"""

import bpy
from bpy.props import EnumProperty, StringProperty
from bpy.types import Operator

from ..core import registry
from ..icons import icons
from .func_core import node_library_tools as lib


# ---------------------------------------------------------------------------
# Scene props
# ---------------------------------------------------------------------------

props = {
    "nodes_category": EnumProperty(
        name="Category",
        items=lib.CATEGORY_ITEMS,
        default="GEOMETRY",
    ),
}


# ---------------------------------------------------------------------------
# Operators
# ---------------------------------------------------------------------------

class Duckx_OT_NodesLibRefresh(Operator):
    bl_idname = "duckx_tools.nodes_lib_refresh"
    bl_label = "Refresh Node Library"
    bl_description = "Rescan .blend files under resources/nodes"
    bl_options = {"REGISTER"}

    category: StringProperty(default="")

    def execute(self, context):
        catalog = lib.refresh_catalog(self.category or None)
        n = lib.count_groups(catalog, self.category or None)
        self.report({"INFO"}, f"Node library refreshed ({n} group(s))")
        return {"FINISHED"}


class Duckx_OT_NodesLibAppend(Operator):
    bl_idname = "duckx_tools.nodes_lib_append"
    bl_label = "Append Node Group"
    bl_description = "Append this node group from the library (skips if already present)"
    bl_options = {"REGISTER", "UNDO"}

    name: StringProperty()
    filepath: StringProperty(subtype="FILE_PATH")

    def execute(self, context):
        ng, status = lib.append_node_group(self.filepath, self.name)
        if status == "skipped":
            self.report({"INFO"}, f"Already present: {self.name}")
        elif status == "appended":
            self.report({"INFO"}, f"Appended: {self.name}")
        elif status == "missing":
            self.report({"ERROR"}, f"Not found in library: {self.name}")
            return {"CANCELLED"}
        else:
            self.report({"ERROR"}, f"Failed to append: {self.name}")
            return {"CANCELLED"}
        return {"FINISHED"}


class Duckx_OT_NodesLibUpdate(Operator):
    bl_idname = "duckx_tools.nodes_lib_update"
    bl_label = "Update Node Group"
    bl_description = (
        "Replace the local node group with the library version "
        "(remaps users; appends if missing)"
    )
    bl_options = {"REGISTER", "UNDO"}

    name: StringProperty()
    filepath: StringProperty(subtype="FILE_PATH")

    def execute(self, context):
        ng, status = lib.update_node_group(self.filepath, self.name)
        if status == "updated":
            self.report({"INFO"}, f"Updated: {self.name}")
        elif status == "appended":
            self.report({"INFO"}, f"Appended: {self.name}")
        elif status == "missing":
            self.report({"ERROR"}, f"Not found in library: {self.name}")
            return {"CANCELLED"}
        else:
            self.report({"ERROR"}, f"Failed to update: {self.name}")
            return {"CANCELLED"}
        return {"FINISHED"}


class Duckx_OT_NodesLibUpdateAll(Operator):
    bl_idname = "duckx_tools.nodes_lib_update_all"
    bl_label = "Update All Present"
    bl_description = "Update every local node group in this category from the library"
    bl_options = {"REGISTER", "UNDO"}

    category: StringProperty(default="GEOMETRY")

    def execute(self, context):
        counts = lib.update_all(self.category, only_present=True)
        self.report(
            {"INFO"},
            f"Update: {counts.get('updated', 0)} updated, "
            f"{counts.get('skipped', 0)} not present, "
            f"{counts.get('failed', 0) + counts.get('missing', 0)} failed",
        )
        return {"FINISHED"}


# ---------------------------------------------------------------------------
# Panel section
# ---------------------------------------------------------------------------

def draw_section(self, context, layout, properties):
    category = properties.nodes_category
    file_entries = lib.get_catalog(category, ensure=True)

    row = layout.row(align=True)
    row.prop(properties, "nodes_category", expand=True)

    row = layout.row(align=True)
    op = row.operator(Duckx_OT_NodesLibRefresh.bl_idname, text="Refresh", **icons("blender", "FILE_REFRESH"))
    op.category = category

    folder = lib.category_dir(category)
    if not folder.is_dir():
        layout.label(text=f"Missing folder: {folder.name}/", **icons("blender", "ERROR"))
        return

    if not file_entries:
        box = layout.box()
        box.label(text="No node groups found", **icons("blender", "INFO"))
        box.label(text=f"Add .blend files under resources/nodes/{folder.name}/")
        return

    for file_entry in file_entries:
        stem = file_entry["filename"].removesuffix(".blend")
        expand_key = f"nodes_lib:{category}:{file_entry['filename']}"
        box = registry.draw_expandable_box(
            layout, expand_key, stem, default_expand=False
        )
        if box is None:
            continue

        for entry in file_entry["groups"]:
            name = entry["name"]
            filepath = entry["filepath"]
            present = lib.is_present(name)

            row = box.row(align=True)
            row.label(text=name, **icons("blender", "NODETREE"))

            # Present = PACKAGE, absent = PACKAGE_INDIRECT (icon only).
            status_icon = "PACKAGE" if present else "PACKAGE_INDIRECT"
            row.label(text="", **icons("blender", status_icon))

            # Append (IMPORT) — useful when not in the file yet.
            append_row = row.row(align=True)
            append_row.enabled = not present
            op = append_row.operator(
                Duckx_OT_NodesLibAppend.bl_idname,
                text="",
                **icons("blender", "IMPORT"),
            )
            op.name = name
            op.filepath = filepath

            # Update this node only (FILE_REFRESH) — useful when already present.
            update_row = row.row(align=True)
            update_row.enabled = present
            op = update_row.operator(
                Duckx_OT_NodesLibUpdate.bl_idname,
                text="",
                **icons("blender", "FILE_REFRESH"),
            )
            op.name = name
            op.filepath = filepath

    row = layout.row(align=True)
    op = row.operator(Duckx_OT_NodesLibUpdateAll.bl_idname, text="Update All Present")
    op.category = category


def register():
    registry.register_panel_section(
        "Node Library", draw_section, tab="NODES", order=10
    )


def unregister():
    registry.unregister_panel_section("Node Library")
