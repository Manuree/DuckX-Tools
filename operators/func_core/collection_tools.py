"""Collection lookup / visibility / membership helpers."""

from contextlib import suppress

import bpy

_COLLECTION_COLOR_ICONS = {
    "NONE": "OUTLINER_COLLECTION",
    "COLOR_01": "COLLECTION_COLOR_01",
    "COLOR_02": "COLLECTION_COLOR_02",
    "COLOR_03": "COLLECTION_COLOR_03",
    "COLOR_04": "COLLECTION_COLOR_04",
    "COLOR_05": "COLLECTION_COLOR_05",
    "COLOR_06": "COLLECTION_COLOR_06",
    "COLOR_07": "COLLECTION_COLOR_07",
    "COLOR_08": "COLLECTION_COLOR_08",
}


def collections_from_selected_objects(context):
    """Collections selected in any Outliner, with active-layer fallback."""
    found = []

    def add_coll(coll):
        # Scene master collection is an embedded ID — cannot be stored in PointerProperty.
        if (
            coll
            and isinstance(coll, bpy.types.Collection)
            and not getattr(coll, "is_embedded_data", False)
            and coll not in found
        ):
            found.append(coll)

    wm = getattr(context, "window_manager", None) or bpy.context.window_manager
    if wm:
        for win in wm.windows:
            scr = getattr(win, "screen", None)
            if not scr:
                continue
            for area in scr.areas:
                if area.type != "OUTLINER":
                    continue
                for region in area.regions:
                    if region.type != "WINDOW":
                        continue
                    with suppress(Exception):
                        with context.temp_override(window=win, area=area, region=region):
                            for it in getattr(context, "selected_ids", []) or []:
                                if isinstance(it, bpy.types.Collection):
                                    add_coll(it)
                                elif isinstance(getattr(it, "collection", None), bpy.types.Collection):
                                    add_coll(it.collection)
                                elif isinstance(it, bpy.types.Object):
                                    for c in it.users_collection:
                                        add_coll(c)

    if not found:
        vl = getattr(context, "view_layer", None)
        alc = getattr(vl, "active_layer_collection", None) if vl else None
        if alc and isinstance(getattr(alc, "collection", None), bpy.types.Collection):
            add_coll(alc.collection)

    return found


def _find_layer_collection(layer_collection, name):
    coll = getattr(layer_collection, "collection", None)
    if coll and coll.name == name:
        return layer_collection
    for child in layer_collection.children:
        found = _find_layer_collection(child, name)
        if found:
            return found
    return None


def hide_collection(collection_name: str, hide_viewport: bool = True) -> bool:
    target = _find_layer_collection(bpy.context.view_layer.layer_collection, collection_name)
    if target is None:
        return False
    target.hide_viewport = hide_viewport
    return True


def select_objects_in_collection(collection_name) -> bool:
    collection = bpy.data.collections.get(collection_name)
    if collection is None:
        return False

    bpy.ops.object.select_all(action="DESELECT")
    for obj in collection.objects:
        obj.select_set(True)
    if collection.objects:
        bpy.context.view_layer.objects.active = collection.objects[0]
    return True


def get_hierarchy_collections(collection):
    """Names of ``collection``, all ancestors, and all descendants (unique)."""
    names = set()

    def find_parent(coll):
        for candidate in bpy.data.collections:
            if coll.name in candidate.children:
                return candidate
        return None

    def walk_children(coll):
        names.add(coll.name)
        for child in coll.children:
            walk_children(child)

    names.add(collection.name)
    parent = find_parent(collection)
    while parent:
        names.add(parent.name)
        parent = find_parent(parent)
    walk_children(collection)
    return list(names)


def collection_color_icon(coll: bpy.types.Collection) -> str:
    return _COLLECTION_COLOR_ICONS.get(getattr(coll, "color_tag", "NONE"), "OUTLINER_COLLECTION")


def move_to_collection(collection) -> int:
    """Unlink selected objects from every collection and link into ``collection``.

    Returns the number of objects moved, or 0 if ``collection`` is falsy.
    """
    if not collection:
        return 0
    selected = list(bpy.context.selected_objects)
    for obj in selected:
        for src in list(obj.users_collection):
            src.objects.unlink(obj)
        if obj.name not in collection.objects:
            collection.objects.link(obj)
    return len(selected)
