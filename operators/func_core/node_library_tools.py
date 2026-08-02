"""Scan / append / update node groups from ``resources/nodes/<category>/``.

Folder layout (Approach A) plus a ``NodeTree.type`` filter so a misplaced
datablock in the wrong ``.blend`` does not show up under the wrong tab.
"""

from __future__ import annotations

from pathlib import Path

import bpy

# category key -> (subfolder under resources/nodes, Blender NodeTree.type)
CATEGORIES = {
    "GEOMETRY": ("geometry", "GEOMETRY"),
    "COMPOSITOR": ("compositor", "COMPOSITING"),
    "MATERIAL": ("material", "SHADER"),
}

CATEGORY_ITEMS = (
    ("GEOMETRY", "Geometry", "Geometry Nodes from resources/nodes/geometry"),
    ("COMPOSITOR", "Compositor", "Compositor Nodes from resources/nodes/compositor"),
    ("MATERIAL", "Material", "Material / Shader Nodes from resources/nodes/material"),
)

# category -> list[{filename, filepath, groups: [{name, filepath}, ...]}]
# Files sorted by filename; groups within each file sorted by name.
_catalog: dict[str, list[dict]] = {}


def nodes_root() -> Path:
    """``<addon>/resources/nodes``."""
    return Path(__file__).resolve().parents[2] / "resources" / "nodes"


def category_dir(category: str) -> Path:
    folder, _ = CATEGORIES[category]
    return nodes_root() / folder


def iter_blend_files(directory: Path):
    """Yield ``*.blend`` files A→Z, skipping Blender autosave ``*.blend1``."""
    if not directory.is_dir():
        return
    paths = [
        path
        for path in directory.glob("*.blend")
        if not path.name.endswith(".blend1")
    ]
    for path in sorted(paths, key=lambda p: p.name.casefold()):
        yield path


def list_node_group_names(filepath: str, expected_type: str | None = None) -> list[str]:
    """Return node-group names inside ``filepath``, optionally filtered by type.

    Uses a temporary *link* pass so types can be read without leaving local
    copies. Linked datablocks are removed before returning. Original names
    from the library are preserved even when a same-named local group exists.
    Names are returned sorted A→Z (case-insensitive).
    """
    path = str(filepath)
    if not Path(path).is_file():
        return []

    # Keep library names in a separate list — Blender mutates the list
    # assigned to ``data_to`` in place (replacing strings with IDs).
    with bpy.data.libraries.load(path, link=True) as (data_from, data_to):
        library_names = [str(n) for n in data_from.node_groups]
        data_to.node_groups = list(library_names)

    names: list[str] = []
    for original_name, ng in zip(library_names, data_to.node_groups):
        if ng is None:
            continue
        try:
            if expected_type is None or ng.type == expected_type:
                names.append(original_name)
        finally:
            bpy.data.node_groups.remove(ng)

    return sorted(names, key=str.casefold)


def scan_category(category: str) -> list[dict]:
    """Scan one category folder, grouped by ``.blend`` filename.

    Returns::

        [
            {
                "filename": "DUX_GeometryNodes.blend",
                "filepath": ".../DUX_GeometryNodes.blend",
                "groups": [{"name": "DUX_Instance", "filepath": "..."}, ...],
            },
            ...
        ]

    Files and groups are both sorted A→Z (case-insensitive). Empty blends
    (no matching node groups) are omitted.
    """
    if category not in CATEGORIES:
        return []

    folder, expected_type = CATEGORIES[category]
    directory = nodes_root() / folder
    files: list[dict] = []

    for blend in iter_blend_files(directory):
        filepath = str(blend)
        groups = [
            {"name": name, "filepath": filepath}
            for name in list_node_group_names(filepath, expected_type=expected_type)
        ]
        if not groups:
            continue
        files.append({
            "filename": blend.name,
            "filepath": filepath,
            "groups": groups,
        })

    return files


def refresh_catalog(category: str | None = None) -> dict[str, list[dict]]:
    """Rescan one category or every category; update the module cache."""
    global _catalog
    keys = [category] if category else list(CATEGORIES)
    for key in keys:
        if key in CATEGORIES:
            _catalog[key] = scan_category(key)
    return _catalog


def get_catalog(category: str, *, ensure: bool = True) -> list[dict]:
    """Return file groups for ``category`` (see :func:`scan_category`)."""
    if ensure and category not in _catalog:
        refresh_catalog(category)
    return list(_catalog.get(category, []))


def iter_entries(category: str, *, ensure: bool = True):
    """Yield flat ``{name, filepath}`` entries across every file in ``category``."""
    for file_entry in get_catalog(category, ensure=ensure):
        yield from file_entry["groups"]


def count_groups(catalog: dict[str, list[dict]] | None = None, category: str | None = None) -> int:
    """Count node groups in the cache (optionally one category)."""
    data = catalog if catalog is not None else _catalog
    keys = [category] if category else list(data)
    total = 0
    for key in keys:
        for file_entry in data.get(key, []):
            total += len(file_entry.get("groups", []))
    return total


def is_present(name: str) -> bool:
    return name in bpy.data.node_groups


def append_node_group(filepath: str, name: str) -> tuple[bpy.types.NodeTree | None, str]:
    """Append ``name`` from ``filepath``. Skip if a local group already exists.

    Returns ``(node_tree_or_None, status)`` where status is one of
    ``skipped`` / ``missing`` / ``appended`` / ``failed``.
    """
    existing = bpy.data.node_groups.get(name)
    if existing is not None:
        return existing, "skipped"

    path = str(filepath)
    if not Path(path).is_file():
        return None, "missing"

    with bpy.data.libraries.load(path, link=False) as (data_from, data_to):
        available = {str(n) for n in data_from.node_groups}
        if name not in available:
            return None, "missing"
        data_to.node_groups = [name]

    new = data_to.node_groups[0] if data_to.node_groups else None
    if new is None:
        return None, "failed"
    return new, "appended"


def update_node_group(filepath: str, name: str) -> tuple[bpy.types.NodeTree | None, str]:
    """Replace an existing local group with the library version (user remap).

    If the group is not present locally, appends instead.
    Returns ``(node_tree_or_None, status)`` —
    ``missing`` / ``appended`` / ``updated`` / ``failed``.
    """
    path = str(filepath)
    if not Path(path).is_file():
        return None, "missing"

    old = bpy.data.node_groups.get(name)

    with bpy.data.libraries.load(path, link=False) as (data_from, data_to):
        available = {str(n) for n in data_from.node_groups}
        if name not in available:
            return None, "missing"
        data_to.node_groups = [name]

    new = data_to.node_groups[0] if data_to.node_groups else None
    if new is None:
        return None, "failed"

    if old is None:
        return new, "appended"

    if old == new:
        return new, "updated"

    old.user_remap(new)
    bpy.data.node_groups.remove(old)
    new.name = name
    return new, "updated"


def append_all(category: str) -> dict[str, int]:
    """Append every missing group in ``category``. Returns counts by status."""
    counts = {"appended": 0, "skipped": 0, "missing": 0, "failed": 0}
    for entry in iter_entries(category, ensure=True):
        _, status = append_node_group(entry["filepath"], entry["name"])
        counts[status] = counts.get(status, 0) + 1
    return counts


def update_all(category: str, *, only_present: bool = True) -> dict[str, int]:
    """Update groups in ``category``. By default only those already in the file."""
    counts = {"updated": 0, "appended": 0, "missing": 0, "failed": 0, "skipped": 0}
    for entry in iter_entries(category, ensure=True):
        name = entry["name"]
        if only_present and not is_present(name):
            counts["skipped"] += 1
            continue
        _, status = update_node_group(entry["filepath"], name)
        counts[status] = counts.get(status, 0) + 1
    return counts
