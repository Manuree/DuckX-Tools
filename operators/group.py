"""Object/collection groups panel — isolation show/hide, select, move-to.

PropertyGroup leaf types live in this file; ``tabs`` / ``tab_index`` are
contributed onto ``context.scene.duckx_tools`` via the module ``props``
dict. The SETTING toggle ``groups_panel`` is owned by
``operators/settings.py``.
"""

import bpy
from bpy.props import (
    BoolProperty,
    CollectionProperty,
    EnumProperty,
    IntProperty,
    PointerProperty,
    StringProperty,
)
from bpy.types import Operator, Panel, PropertyGroup

from ..icons import icons
from .func_core import collection_tools


# ---------------------------------------------------------------------------
# PropertyGroups
# ---------------------------------------------------------------------------

class Duckx_ObjectItem(PropertyGroup):
    obj: PointerProperty(type=bpy.types.Object)


class Duckx_CollectionItem(PropertyGroup):
    col: PointerProperty(type=bpy.types.Collection)


class Duckx_Group(PropertyGroup):
    name: StringProperty(name="Group Name", default="Group")
    kind: EnumProperty(
        name="Kind",
        items=(
            ("OBJECTS", "Objects", "Hold objects"),
            ("COLLECTIONS", "Collections", "Hold collections"),
        ),
        default="OBJECTS",
    )
    objects: CollectionProperty(type=Duckx_ObjectItem)
    collections: CollectionProperty(type=Duckx_CollectionItem)
    obj_index: IntProperty(default=-1)
    col_index: IntProperty(default=-1)


class Duckx_Tab(PropertyGroup):
    name: StringProperty(name="Tab Name", default="Tab")
    groups: CollectionProperty(type=Duckx_Group)
    group_index: IntProperty(default=-1)


# Merged into context.scene.duckx_tools
props = {
    "tabs": CollectionProperty(type=Duckx_Tab),
    "tab_index": IntProperty(default=-1),
    "edit_group": BoolProperty(name="Edit Group", default=False),
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _groups_data(context):
    return getattr(context.scene, "duckx_tools", None)


def _active_tab(context):
    data = _groups_data(context)
    if data is None or not (0 <= data.tab_index < len(data.tabs)):
        return None
    return data.tabs[data.tab_index]


def _redraw(context):
    screen = getattr(context, "screen", None) or (
        context.window.screen if context.window else None
    )
    if screen is None:
        return
    for area in screen.areas:
        area.tag_redraw()


def _add_tab(data, name="Untitled"):
    tab = data.tabs.add()
    tab.name = name
    data.tab_index = len(data.tabs) - 1
    return tab


def _refresh_group_name(grp):
    if grp.kind == "OBJECTS":
        names = [it.obj.name for it in grp.objects if it.obj]
        empty = "Objects Group"
    else:
        names = [it.col.name for it in grp.collections if it.col]
        empty = "Collections Group"
    if not names:
        grp.name = empty
    elif len(names) == 1:
        grp.name = names[0]
    else:
        grp.name = ", ".join(names)


def _group_at(context, group_index):
    """Return ``(tab, group)`` for ``group_index`` on the active tab, or ``(None, None)``."""
    tab = _active_tab(context)
    if tab is None:
        return None, None
    g_idx = group_index if group_index >= 0 else tab.group_index
    if not (0 <= g_idx < len(tab.groups)):
        return tab, None
    return tab, tab.groups[g_idx]


def _collection_assignable(col):
    """True if ``col`` can be stored on a PointerProperty (not the Scene Collection)."""
    return (
        col is not None
        and isinstance(col, bpy.types.Collection)
        and not getattr(col, "is_embedded_data", False)
    )


def _add_selection_to_group(grp, context):
    """Append current selection into ``grp``. Returns how many items were added.

    With no valid selection the group is left empty (no error) — creating a
    Collections group while nothing is selected used to try assigning the
    Scene Collection, which is an embedded ID and raises RNA errors.
    """
    added = 0
    if grp.kind == "OBJECTS":
        for obj in context.selected_objects:
            if obj is None or any(it.obj == obj for it in grp.objects):
                continue
            it = grp.objects.add()
            it.obj = obj
            added += 1
    else:
        cols = collection_tools.collections_from_selected_objects(context) or []
        for col in cols:
            if not _collection_assignable(col):
                continue
            if any(it.col == col for it in grp.collections):
                continue
            it = grp.collections.add()
            try:
                it.col = col
            except RuntimeError:
                # Embedded / invalid ID — drop the empty slot and keep going.
                grp.collections.remove(len(grp.collections) - 1)
                continue
            added += 1
    if added:
        _refresh_group_name(grp)
    return added


def _remove_selection_from_group(grp, context):
    """Remove current selection from ``grp``. Returns how many items were removed."""
    removed = 0
    if grp.kind == "OBJECTS":
        selected = set(context.selected_objects)
        for i in range(len(grp.objects) - 1, -1, -1):
            if grp.objects[i].obj in selected:
                grp.objects.remove(i)
                removed += 1
    else:
        selected = set(collection_tools.collections_from_selected_objects(context) or [])
        for i in range(len(grp.collections) - 1, -1, -1):
            if grp.collections[i].col in selected:
                grp.collections.remove(i)
                removed += 1
    if removed:
        _refresh_group_name(grp)
    return removed


def _move_group(tab, index, direction):
    """Move ``tab.groups[index]`` up or down. Returns the new index, or ``-1`` if no-op."""
    groups = tab.groups
    count = len(groups)
    if not (0 <= index < count):
        return -1
    new_index = index - 1 if direction == "UP" else index + 1
    if not (0 <= new_index < count):
        return -1
    groups.move(index, new_index)
    tab.group_index = new_index
    return new_index


def _add_group(tab, kind="OBJECTS", context=None):
    ctx = context or bpy.context
    grp = tab.groups.add()
    grp.kind = kind
    tab.group_index = len(tab.groups) - 1
    _add_selection_to_group(grp, ctx)
    if not (grp.objects if kind == "OBJECTS" else grp.collections):
        _refresh_group_name(grp)
    return grp


def _resolve_objects(names_or_objs):
    out = []
    for item in names_or_objs or []:
        if isinstance(item, bpy.types.Object):
            out.append(item)
        elif isinstance(item, str):
            obj = bpy.data.objects.get(item)
            if obj:
                out.append(obj)
    return out


def _resolve_collections(cols_or_names):
    out = []
    for item in cols_or_names or []:
        if isinstance(item, bpy.types.Collection):
            out.append(item)
        elif isinstance(item, str):
            col = bpy.data.collections.get(item)
            if col:
                out.append(col)
    return out


def _objects_in_collections(collections, include_children=True):
    result = []
    seen = set()
    for col in collections:
        stack = [col]
        visited = set()
        while stack:
            current = stack.pop()
            if current in visited:
                continue
            visited.add(current)
            for obj in current.objects:
                if obj not in seen:
                    seen.add(obj)
                    result.append(obj)
            if include_children:
                stack.extend(current.children)
    return result


def _set_active_layer_collection(context, name):
    def find(lc, nm):
        if lc.collection and lc.collection.name == nm:
            return lc
        for child in lc.children:
            found = find(child, nm)
            if found:
                return found
        return None

    lc = find(context.view_layer.layer_collection, name)
    if lc:
        context.view_layer.active_layer_collection = lc


def _ensure_object_mode():
    try:
        if bpy.context.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
    except Exception:
        pass


def _show_objects(context, objects, *, hide_others=True):
    targets = _resolve_objects(objects)
    if not targets:
        return

    _ensure_object_mode()

    keep_names = set()
    for obj in targets:
        for col in obj.users_collection:
            keep_names.update(collection_tools.get_hierarchy_collections(col))

    if hide_others:
        for coll in bpy.data.collections:
            collection_tools.hide_collection(coll.name, hide_viewport=(coll.name not in keep_names))
    else:
        for name in keep_names:
            collection_tools.hide_collection(name, hide_viewport=False)

    target_set = set(targets)
    for obj in target_set:
        try:
            obj.hide_set(False)
        except Exception:
            pass

    if hide_others:
        for obj in bpy.data.objects:
            if obj not in target_set:
                try:
                    obj.hide_set(True)
                except Exception:
                    pass

    try:
        bpy.ops.object.select_all(action="DESELECT")
    except Exception:
        pass

    valid = []
    for obj in targets:
        if obj.name in context.view_layer.objects:
            try:
                obj.select_set(True)
                valid.append(obj)
            except Exception:
                pass
    if valid:
        context.view_layer.objects.active = valid[0]


def _hide_objects(objects):
    for obj in _resolve_objects(objects):
        try:
            obj.hide_set(True)
        except Exception:
            pass


def _show_others_objects(objects):
    for col in bpy.data.collections:
        collection_tools.hide_collection(col.name, hide_viewport=False)
        for obj in col.objects:
            try:
                obj.hide_set(False)
            except Exception:
                pass
    _hide_objects(objects)


def _show_collections(context, collections, *, hide_others=True):
    cols = _resolve_collections(collections)
    if not cols:
        return

    _ensure_object_mode()
    try:
        bpy.ops.object.select_all(action="DESELECT")
    except Exception:
        pass

    target_names = [c.name for c in cols]
    keep_names = set()
    for col in cols:
        keep_names.update(collection_tools.get_hierarchy_collections(col))
        keep_names.add(col.name)

    if hide_others:
        for coll in bpy.data.collections:
            collection_tools.hide_collection(coll.name, hide_viewport=(coll.name not in keep_names))
    else:
        for name in keep_names:
            collection_tools.hide_collection(name, hide_viewport=False)

    to_show = _objects_in_collections(cols)
    if hide_others:
        allowed = set(to_show)
        for obj in bpy.data.objects:
            if obj not in allowed:
                try:
                    obj.hide_set(True)
                except Exception:
                    pass

    for obj in to_show:
        try:
            obj.hide_set(False)
        except Exception:
            pass

    valid = [
        o for o in to_show
        if o.name in context.view_layer.objects and o.visible_get()
    ]
    for obj in valid:
        try:
            obj.select_set(True)
        except Exception:
            pass
    if valid:
        context.view_layer.objects.active = valid[0]

    _set_active_layer_collection(context, target_names[0])


def _hide_collections(context, collections):
    for col in _resolve_collections(collections):
        collection_tools.hide_collection(col.name, hide_viewport=True)


def _show_others_collections(collections):
    for col in bpy.data.collections:
        collection_tools.hide_collection(col.name, hide_viewport=False)
        for obj in col.objects:
            try:
                obj.hide_set(False)
            except Exception:
                pass
    for col in _resolve_collections(collections):
        collection_tools.hide_collection(col.name, hide_viewport=True)
        for obj in col.objects:
            try:
                obj.hide_set(True)
            except Exception:
                pass


def _select_objects_in_collections(context, collections):
    _ensure_object_mode()
    try:
        bpy.ops.object.select_all(action="DESELECT")
    except Exception:
        pass
    objs = _objects_in_collections(_resolve_collections(collections))
    valid = []
    for obj in objs:
        if obj.name in context.view_layer.objects:
            try:
                obj.hide_set(False)
                obj.select_set(True)
                valid.append(obj)
            except Exception:
                pass
    if valid:
        context.view_layer.objects.active = valid[0]


# ---------------------------------------------------------------------------
# Operators
# ---------------------------------------------------------------------------

class Duckx_OT_GroupToolsAddTab(Operator):
    bl_idname = "duckx_tools.group_tools_add_tab"
    bl_label = "Add Tab"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        data = _groups_data(context)
        if data is None:
            return {"CANCELLED"}
        _add_tab(data, "Untitled")
        return {"FINISHED"}


class Duckx_OT_GroupToolsRemoveTab(Operator):
    bl_idname = "duckx_tools.group_tools_remove_tab"
    bl_label = "Remove Tab"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        data = _groups_data(context)
        if data is None:
            return {"CANCELLED"}
        i = data.tab_index
        if not (0 <= i < len(data.tabs)):
            return {"CANCELLED"}
        data.tabs.remove(i)
        data.tab_index = min(i, len(data.tabs) - 1) if data.tabs else -1
        return {"FINISHED"}


class Duckx_OT_GroupToolsActiveTab(Operator):
    bl_idname = "duckx_tools.group_tools_active_tab"
    bl_label = "Active Tab"
    bl_options = {"REGISTER"}
    bl_description = "Activate tab. SHIFT CLICK to rename."

    tab_index: IntProperty()
    rename_mode: BoolProperty(default=False, options={"SKIP_SAVE", "HIDDEN"})
    new_name: StringProperty(name="Tab name", default="")

    @classmethod
    def poll(cls, context):
        return _groups_data(context) is not None

    def invoke(self, context, event):
        data = _groups_data(context)
        if data is None or not data.tabs:
            self.report({"WARNING"}, "No tabs available.")
            return {"CANCELLED"}
        if not (0 <= self.tab_index < len(data.tabs)):
            self.report({"WARNING"}, f"Invalid tab index: {self.tab_index}")
            return {"CANCELLED"}

        if event.shift:
            self.rename_mode = True
            self.new_name = data.tabs[self.tab_index].name
            return context.window_manager.invoke_props_dialog(self, width=260)
        return self.execute(context)

    def draw(self, context):
        if self.rename_mode:
            col = self.layout.column()
            col.label(text="Rename Tab")
            col.prop(self, "new_name", text="")

    def execute(self, context):
        data = _groups_data(context)
        if data is None or not (0 <= self.tab_index < len(data.tabs)):
            self.report({"WARNING"}, f"Invalid tab index: {self.tab_index}")
            return {"CANCELLED"}

        if self.rename_mode:
            name = self.new_name.strip()
            if not name:
                self.report({"WARNING"}, "Name cannot be empty.")
                return {"CANCELLED"}
            data.tabs[self.tab_index].name = name
            data.tab_index = self.tab_index
            self.report({"INFO"}, f"Renamed to: {name}")
        else:
            data.tab_index = self.tab_index

        _redraw(context)
        return {"FINISHED"}


class Duckx_OT_GroupToolsAddGroup(Operator):
    bl_idname = "duckx_tools.group_tools_add_group"
    bl_label = "Add Group"
    bl_options = {"REGISTER", "UNDO"}
    bl_description = "Add selected objects or Outliner collections to a new group"

    kind: EnumProperty(
        name="Kind",
        items=(
            ("COLLECTIONS", "Collections", "Add Collections to group"),
            ("OBJECTS", "Objects", "Add Objects to group"),
        ),
        default="OBJECTS",
    )

    @classmethod
    def poll(cls, context):
        return _active_tab(context) is not None

    def execute(self, context):
        tab = _active_tab(context)
        if tab is None:
            return {"CANCELLED"}
        _add_group(tab, kind=self.kind, context=context)
        return {"FINISHED"}


class Duckx_OT_GroupToolsRemoveGroup(Operator):
    bl_idname = "duckx_tools.group_tools_remove_group"
    bl_label = "Remove Group"
    bl_options = {"REGISTER", "UNDO"}

    group_index: IntProperty(default=-1)

    @classmethod
    def poll(cls, context):
        return _groups_data(context) is not None

    def execute(self, context):
        tab = _active_tab(context)
        if tab is None:
            self.report({"WARNING"}, "No active tab.")
            return {"CANCELLED"}
        if not tab.groups:
            self.report({"WARNING"}, "No groups to remove.")
            return {"CANCELLED"}

        g_idx = self.group_index if self.group_index >= 0 else tab.group_index
        if not (0 <= g_idx < len(tab.groups)):
            self.report({"WARNING"}, f"Invalid group index: {g_idx}")
            return {"CANCELLED"}

        tab.groups.remove(g_idx)
        tab.group_index = min(g_idx, len(tab.groups) - 1) if tab.groups else -1
        _redraw(context)
        self.report({"INFO"}, "Group removed.")
        return {"FINISHED"}

class Duckx_OT_GroupToolsAddToGroup(Operator):
    bl_idname = "duckx_tools.group_tools_add_to_group"
    bl_label = "Add To Group"
    bl_description = "Add the current selection to this group"
    bl_options = {"REGISTER", "UNDO"}

    group_index: IntProperty(default=-1)

    @classmethod
    def poll(cls, context):
        return _active_tab(context) is not None

    def execute(self, context):
        _tab, group = _group_at(context, self.group_index)
        if group is None:
            self.report({"WARNING"}, "No active group.")
            return {"CANCELLED"}

        added = _add_selection_to_group(group, context)
        if added == 0:
            if group.kind == "OBJECTS":
                self.report({"WARNING"}, "Select object(s) to add (or they are already in the group).")
            else:
                self.report({"WARNING"}, "Select collection(s) in the Outliner to add.")
            return {"CANCELLED"}

        _redraw(context)
        self.report({"INFO"}, f"Added {added} item(s) to '{group.name}'.")
        return {"FINISHED"}


class Duckx_OT_GroupToolsRemoveFromGroup(Operator):
    bl_idname = "duckx_tools.group_tools_remove_from_group"
    bl_label = "Remove From Group"
    bl_description = "Remove the current selection from this group"
    bl_options = {"REGISTER", "UNDO"}

    group_index: IntProperty(default=-1)

    @classmethod
    def poll(cls, context):
        return _active_tab(context) is not None

    def execute(self, context):
        _tab, group = _group_at(context, self.group_index)
        if group is None:
            self.report({"WARNING"}, "No active group.")
            return {"CANCELLED"}

        removed = _remove_selection_from_group(group, context)
        if removed == 0:
            if group.kind == "OBJECTS":
                self.report({"WARNING"}, "Select object(s) that are in this group to remove.")
            else:
                self.report({"WARNING"}, "Select collection(s) in this group (Outliner) to remove.")
            return {"CANCELLED"}

        _redraw(context)
        self.report({"INFO"}, f"Removed {removed} item(s) from '{group.name}'.")
        return {"FINISHED"}

class Duckx_OT_GroupToolsSortGroup(Operator):
    bl_idname = "duckx_tools.group_tools_sort_group"
    bl_label = "Sort Group"
    bl_description = "Move this group up or down in the list"
    bl_options = {"REGISTER", "UNDO"}

    group_index: IntProperty(default=-1)
    direction: EnumProperty(
        name="Direction",
        items=(
            ("UP", "Up", "Move the group up in the list"),
            ("DOWN", "Down", "Move the group down in the list"),
        ),
        default="UP",
    )

    @classmethod
    def poll(cls, context):
        return _active_tab(context) is not None

    def execute(self, context):
        tab = _active_tab(context)
        if tab is None:
            self.report({"WARNING"}, "No active tab.")
            return {"CANCELLED"}
        if len(tab.groups) < 2:
            self.report({"WARNING"}, "Need at least two groups to reorder.")
            return {"CANCELLED"}

        g_idx = self.group_index if self.group_index >= 0 else tab.group_index
        new_index = _move_group(tab, g_idx, self.direction)
        if new_index < 0:
            # Already at top/bottom — not an error, just nothing to do.
            return {"CANCELLED"}

        _redraw(context)
        return {"FINISHED"}

class Duckx_OT_GroupToolsMoveToCollections(Operator):
    bl_idname = "duckx_tools.group_tools_move_to_collections"
    bl_label = "Move to Collections"
    bl_options = {"REGISTER", "UNDO"}

    collection_names: StringProperty(options={"HIDDEN", "SKIP_SAVE"})

    def _enum_items(self, context):
        names = [n for n in self.collection_names.split("\n") if n]
        if not names:
            return [("NONE", "(none)", "", 0)]
        return [(n, n, "", i) for i, n in enumerate(names)]

    col_target: EnumProperty(
        name="Target Collection",
        description="Choose collection to move selected objects into",
        items=_enum_items,
    )

    def invoke(self, context, event):
        if not self.collection_names.strip():
            self.report({"WARNING"}, "No collections available")
            return {"CANCELLED"}
        return context.window_manager.invoke_props_dialog(self)

    def draw(self, context):
        self.layout.prop(self, "col_target", text="Collection", expand=True)

    def execute(self, context):
        target = bpy.data.collections.get(self.col_target)
        if not target:
            self.report({"WARNING"}, "Collection not found")
            return {"CANCELLED"}
        moved = collection_tools.move_to_collection(target)
        self.report({"INFO"}, f"Moved {moved} object(s) to '{target.name}'")
        return {"FINISHED"}


class Duckx_OT_GroupToolsActiveGroup(Operator):
    bl_idname = "duckx_tools.group_tools_active_group"
    bl_label = "Active Group"
    bl_options = {"REGISTER", "UNDO"}
    bl_description = (
        "Show/hide group contents\n"
        "SHIFT: keep others visible\n"
        "SHIFT+ALT: show others, hide this group\n"
        "CTRL: select contents\n"
        "ALT: hide this group\n"
        "CTRL+ALT: move selection into this collection group"
    )

    group_index: IntProperty(default=-1)
    hide_others: BoolProperty(default=True, options={"SKIP_SAVE", "HIDDEN"})
    invert: BoolProperty(default=False, options={"SKIP_SAVE", "HIDDEN"})
    hide_invert: BoolProperty(default=False, options={"SKIP_SAVE", "HIDDEN"})
    select: BoolProperty(default=False, options={"SKIP_SAVE", "HIDDEN"})
    move: BoolProperty(default=False, options={"SKIP_SAVE", "HIDDEN"})

    @classmethod
    def poll(cls, context):
        return _groups_data(context) is not None

    def invoke(self, context, event):
        self.hide_others = True
        self.invert = False
        self.hide_invert = False
        self.select = False
        self.move = False

        if event.shift and event.alt:
            self.hide_invert = True
        elif event.shift:
            self.hide_others = False
            if event.ctrl:
                self.select = True
        elif event.ctrl and event.alt:
            self.move = True
        elif event.alt:
            self.invert = True
        elif event.ctrl:
            self.select = True
        return self.execute(context)

    def execute(self, context):
        tab = _active_tab(context)
        if tab is None:
            self.report({"WARNING"}, "No active tab.")
            return {"CANCELLED"}

        g_idx = self.group_index if self.group_index >= 0 else tab.group_index
        if not (0 <= g_idx < len(tab.groups)):
            self.report({"WARNING"}, "No active group.")
            return {"CANCELLED"}

        tab.group_index = g_idx
        group = tab.groups[g_idx]

        if group.kind == "OBJECTS":
            objs = [it.obj.name for it in group.objects if it.obj]
            if self.hide_invert:
                _show_others_objects(objs)
            elif self.invert:
                _hide_objects(objs)
            else:
                _show_objects(context, objs, hide_others=self.hide_others)
            return {"FINISHED"}

        cols = [it.col for it in group.collections if it.col]
        if self.move:
            if not cols:
                self.report({"WARNING"}, "No collections in group.")
                return {"CANCELLED"}
            if len(cols) == 1:
                collection_tools.move_to_collection(cols[0])
            else:
                names = "\n".join(c.name for c in cols)
                bpy.ops.duckx_tools.group_tools_move_to_collections(
                    "INVOKE_DEFAULT", collection_names=names
                )
            return {"FINISHED"}

        if self.select:
            _select_objects_in_collections(context, cols)
            return {"FINISHED"}

        if self.hide_invert:
            _show_others_collections(cols)
        elif self.invert:
            _hide_collections(context, cols)
        else:
            _show_collections(context, cols, hide_others=self.hide_others)
        return {"FINISHED"}


# ---------------------------------------------------------------------------
# Panel draw helpers
# ---------------------------------------------------------------------------

def _draw_group_row(layout, group, index, *, edit_mode=False):
    """One group entry ~2 rows tall.

    Normal:  [ Group (2x) ][+]
             [             ][-]

    Edit:    [ Group (2x) ][▲][ Trash (2x) ]
             [             ][▼][             ]
    """
    row = layout.row(align=True)

    main = row.row(align=True)
    main.scale_y = 2.0
    icon_name = "OBJECT_DATA" if group.kind == "OBJECTS" else "OUTLINER_COLLECTION"
    op = main.operator(
        Duckx_OT_GroupToolsActiveGroup.bl_idname,
        text=(group.name or "-"),
        **icons("blender", icon_name),
    )
    op.group_index = index

    side = row.column(align=True)
    if not edit_mode:
        side.operator(
            Duckx_OT_GroupToolsAddToGroup.bl_idname,
            text="",
            **icons("blender", "ADD"),
        ).group_index = index
        side.operator(
            Duckx_OT_GroupToolsRemoveFromGroup.bl_idname,
            text="",
            **icons("blender", "REMOVE"),
        ).group_index = index
        return

    op_up = side.operator(
        Duckx_OT_GroupToolsSortGroup.bl_idname,
        text="",
        **icons("blender", "TRIA_UP"),
    )
    op_up.group_index = index
    op_up.direction = "UP"
    op_down = side.operator(
        Duckx_OT_GroupToolsSortGroup.bl_idname,
        text="",
        **icons("blender", "TRIA_DOWN"),
    )
    op_down.group_index = index
    op_down.direction = "DOWN"

    trash = row.column(align=True)
    trash.alert = True
    trash.scale_y = 2.0
    trash.operator(
        Duckx_OT_GroupToolsRemoveGroup.bl_idname,
        text="",
        **icons("blender", "TRASH"),
    ).group_index = index



# ---------------------------------------------------------------------------
# Panel + settings section
# ---------------------------------------------------------------------------

class VIEW3D_PT_Duckx_Groups(Panel):
    bl_idname = "VIEW3D_PT_duckx_groups_panel"
    bl_label = "Groups"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "🦆"
    bl_order = 1

    @classmethod
    def poll(cls, context):
        props = getattr(context.scene, "duckx_tools", None)
        return bool(props and getattr(props, "groups_panel", False))

    def draw(self, context):
        data = _groups_data(context)
        if data is None:
            return

        layout = self.layout
        active_tab_index = data.tab_index

        row = layout.row(align=True)
        row.alignment = "CENTER"
        for i, tab in enumerate(data.tabs):
            op = row.operator(
                Duckx_OT_GroupToolsActiveTab.bl_idname,
                text=tab.name,
                depress=(i == active_tab_index),
            )
            op.tab_index = i
        row.operator(Duckx_OT_GroupToolsAddTab.bl_idname, text="", **icons("blender", "ADD"))
        row.operator(Duckx_OT_GroupToolsRemoveTab.bl_idname, text="", **icons("blender", "REMOVE"))

        box = layout.box()
        col = box.column(align=True)
        if 0 <= active_tab_index < len(data.tabs):
            tab = data.tabs[active_tab_index]
            for i, group in enumerate(tab.groups):
                _draw_group_row(col, group, i, edit_mode=data.edit_group)


        row = box.row()

        left = row.row()
        left.alignment = "LEFT"
        left.operator(
            Duckx_OT_GroupToolsAddGroup.bl_idname,
            text="+",
            **icons("blender", "OUTLINER_COLLECTION"),
        ).kind = "COLLECTIONS"
        left.operator(
            Duckx_OT_GroupToolsAddGroup.bl_idname,
            text="+",
            **icons("blender", "OBJECT_DATA"),
        ).kind = "OBJECTS"

        right = row.row(align=True)
        right.alignment = "RIGHT"
        right.prop(data, "edit_group", text="", **icons("blender", "THREE_DOTS"))
