"""Sidebar + DuckXMenu plug-in points.

Blender has no built-in way to let arbitrary files inject content into a
single custom ``Panel.draw()`` or a single custom ``Menu.draw()``. Files
under ``operators/`` call:

* ``register_panel_section()`` — sidebar tab blocks
* ``register_menu_section()`` — reorderable DuckXMenu blocks (stable ``id``)
* ``register_menu_footer()`` — DuckXMenu blocks that always stay last
  (e.g. Console)

This module is fixed core plumbing (not itself a plug-in) and is
registered directly by ``main.py``.
"""

import bpy
from bpy.props import StringProperty

_sections = []
_menu_sections = {}  # id -> {id, label, draw_func, default_order}
_menu_order = []  # custom index from JSON (may be empty = all default)
_menu_footers = []
# Ad-hoc expand keys used by :func:`draw_expandable_box` (and any caller that
# sets ``DUCKX_OT_ExpandPanel.panel_name`` to a key not registered as a section).
# Missing keys default to collapsed (False).
_expand_keys = {}


def register_panel_section(
    label, draw_func, tab="MESH", expandable=False, order=0, always=False, header_info=None
):
    """Contribute a block of UI under ``tab`` in the main sidebar panel.

    ``draw_func(self, context, layout, props)`` is called to draw the
    section's content. Set ``expandable=True`` to wrap it in a
    collapsible box (collapsed by default).

    ``header_info`` is an optional ``callable(context) -> str`` shown on
    the right of an expandable header (useful for a live status while
    collapsed).

    Set ``always=True`` to draw the section above the tab strip on every
    tab instead of under a specific one (``tab`` is ignored in that
    case). Use this sparingly — it's meant for things that should stay
    visible no matter which tab is selected (e.g. the UV Map Manager).
    """
    unregister_panel_section(label)
    _sections.append({
        "label": label,
        "draw_func": draw_func,
        "tab": tab,
        "expandable": expandable,
        "expand": False,
        "order": order,
        "always": always,
        "header_info": header_info,
    })
    _sections.sort(key=lambda section: section["order"])


def unregister_panel_section(label):
    global _sections
    _sections = [section for section in _sections if section["label"] != label]


def iter_sections(tab):
    for section in _sections:
        if not section["always"] and section["tab"] == tab:
            yield section


def iter_always_sections():
    """Sections registered with ``always=True``, drawn above the tab
    strip regardless of which tab is currently selected."""
    for section in _sections:
        if section["always"]:
            yield section


def is_expanded(key, default=False):
    """Return expand state for an ad-hoc ``key`` (see :func:`draw_expandable_box`)."""
    return _expand_keys.get(key, default)


def draw_expandable_box(layout, key, label, *, default_expand=False):
    """Draw a collapsible box header matching panel-section expands.

    Returns the ``box`` layout when expanded so the caller can draw into it,
    or ``None`` when collapsed. Expand state defaults to ``default_expand``
    (``False`` = collapsed) and is toggled via :class:`DUCKX_OT_ExpandPanel`.
    """
    expanded = _expand_keys.get(key, default_expand)
    box = layout.box()
    row = box.row(align=True)
    row.scale_y = 0.75

    left = row.row(align=True)
    left.alignment = "LEFT"
    icon = "TRIA_DOWN" if expanded else "TRIA_RIGHT"
    op = left.operator(
        DUCKX_OT_ExpandPanel.bl_idname,
        text=label,
        icon=icon,
        emboss=False,
    )
    op.panel_name = key
    return box if expanded else None


def draw_section(self, context, layout, section, props):
    if not section["expandable"]:
        section["draw_func"](self, context, layout, props)
        return

    box = layout.box()
    row = box.row(align=True)
    row.scale_y = 0.75

    left = row.row(align=True)
    left.alignment = "LEFT"
    icon = 'TRIA_DOWN' if section["expand"] else 'TRIA_RIGHT'
    op = left.operator(
        DUCKX_OT_ExpandPanel.bl_idname,
        text=section["label"],
        icon=icon,
        emboss=False,
    )
    op.panel_name = section["label"]

    info_fn = section.get("header_info")
    if info_fn is not None:
        info = info_fn(context) or ""
        if info:
            right = row.row(align=True)
            right.alignment = "RIGHT"
            right.label(text=info)

    if section["expand"]:
        section["draw_func"](self, context, box, props)


def register_menu_section(section_id, label, draw_func, default_order=0, space=None):
    """Contribute a reorderable block to DuckXMenu.

    ``section_id`` is the stable key stored in ``menu_order.json``.
    ``draw_func(self, context)`` matches a Blender menu draw callback.
    ``default_order`` is used when the section is not yet in the custom
    index (the "uncustomized" zone at the end of the reorderable list).
    ``space`` is an optional Settings hint: ``"VIEW_3D"``, ``"IMAGE_EDITOR"``,
    or ``None`` (both / context-dependent). Does not filter drawing itself.
    """
    if not section_id:
        raise ValueError("menu section id must be non-empty")
    _menu_sections[section_id] = {
        "id": section_id,
        "label": label,
        "draw_func": draw_func,
        "default_order": default_order,
        "space": space,
    }


def unregister_menu_section(section_id):
    _menu_sections.pop(section_id, None)


def set_menu_order(order):
    """Replace the custom index (list of section ids). Pass ``[]`` to clear."""
    global _menu_order
    if not order:
        _menu_order = []
        return
    seen = set()
    cleaned = []
    for section_id in order:
        if not isinstance(section_id, str) or not section_id:
            continue
        if section_id in seen:
            continue
        seen.add(section_id)
        cleaned.append(section_id)
    _menu_order = cleaned


def get_menu_order():
    """Return the raw custom index (may include stale ids not currently registered)."""
    return list(_menu_order)


def _uncustomized_ids():
    custom = set(_menu_order)
    return sorted(
        (sid for sid in _menu_sections if sid not in custom),
        key=lambda sid: (_menu_sections[sid]["default_order"], sid),
    )


def iter_menu_sections():
    """Yield registered menu sections in draw order.

    Order is: custom index (known ids only) → uncustomized (by
    ``default_order``). Footers are separate via :func:`iter_menu_footers`.
    """
    seen = set()
    for section_id in _menu_order:
        section = _menu_sections.get(section_id)
        if section is None or section_id in seen:
            continue
        seen.add(section_id)
        yield section
    for section_id in _uncustomized_ids():
        yield _menu_sections[section_id]


def list_menu_section_rows():
    """UI rows for Settings: ``(section, zone)`` with zone ``custom``/``default``.

    Console / footers are not included — they are fixed at the bottom.
    """
    rows = []
    seen = set()
    for section_id in _menu_order:
        section = _menu_sections.get(section_id)
        if section is None or section_id in seen:
            continue
        seen.add(section_id)
        rows.append((section, "custom"))
    for section_id in _uncustomized_ids():
        rows.append((_menu_sections[section_id], "default"))
    return rows


def move_menu_section(section_id, direction):
    """Move a section up/down in the effective order. Returns True if changed.

    Any move materializes the full effective list into the custom index so
    newly discovered sections stay where the user put them.
    """
    if section_id not in _menu_sections:
        return False
    effective = [section["id"] for section in iter_menu_sections()]
    try:
        index = effective.index(section_id)
    except ValueError:
        return False
    target = index - 1 if direction < 0 else index + 1
    if target < 0 or target >= len(effective):
        return False
    effective[index], effective[target] = effective[target], effective[index]
    set_menu_order(effective)
    return True


def register_menu_footer(draw_fn):
    """Contribute a DuckXMenu draw callback that always stays at the bottom.

    Drawn by ``DuckXMenu`` after every reorderable menu section (e.g. Console).
    """
    unregister_menu_footer(draw_fn)
    _menu_footers.append(draw_fn)


def unregister_menu_footer(draw_fn):
    try:
        _menu_footers.remove(draw_fn)
    except ValueError:
        pass


def iter_menu_footers():
    return tuple(_menu_footers)


def reset():
    """Clear all registered sections. Called on full addon unregister as
    a safety net in case a module fails to clean up after itself."""
    global _sections, _menu_sections, _menu_order, _menu_footers, _expand_keys
    _sections = []
    _menu_sections = {}
    _menu_order = []
    _menu_footers = []
    _expand_keys = {}


class DUCKX_OT_ExpandPanel(bpy.types.Operator):
    bl_idname = "duckx_tools.duckx_expand_panel"
    bl_label = "Toggle Panel Section"
    bl_description = "Expand/collapse this panel section"

    panel_name: StringProperty(name="Panel Name")

    def execute(self, context):
        for section in _sections:
            if section["label"] == self.panel_name:
                section["expand"] = not section["expand"]
                return {'FINISHED'}
        # Ad-hoc keys from :func:`draw_expandable_box` (default collapsed).
        _expand_keys[self.panel_name] = not _expand_keys.get(self.panel_name, False)
        return {'FINISHED'}
