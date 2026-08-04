"""Small immediate-mode viewport overlay UI toolkit (GPU + ``blf``).

Provides a tiny widget tree — ``Box`` (container), ``Row``/``Column``
(flex-like containers, see below) and ``Button`` (clickable, with idle/
hover/active looks) — that can be composed with ``draw_handler.box(...)``
/ ``draw_handler.row(...)`` / ``draw_handler.column(...)`` /
``draw_handler.button(...)`` to draw simple panels over the 3D View, with
9-point alignment relative to their parent container (or the viewport
itself for root elements).

Example::

    from .func_core import draw_handler as dh

    panel = dh.box(fill=(0, 0, 0, 0.5), stroke=(1, 1, 1, 0.6),
                    size=(220, 70), position=(20, 20), align=dh.Align.TOP_LEFT)

    panel.add(dh.button("Apply", fill=(0.2, 0.6, 1, 1),
                         size=(100, 30), position=(0, 0), align=dh.Align.CENTER,
                         on_click=lambda: print("clicked!")))

``Row``/``Column`` lay their children out left-to-right/top-to-bottom
with a ``gap`` between them, and (unlike ``Box``) hug their content by
default — no need to guess a pixel ``size``. Every container (``Box``/
``Row``/``Column``) also has ``.row()``/``.column()``/``.box()``/
``.button()`` *methods* that create+add a child in one step and hand it
back for further chaining — the same shape as Blender's own
``UILayout.row()``/``.column()``/``.box()``/``.operator()``, so nesting
these feels familiar instead of like a separate system::

    toolbar = panel.row(gap=6)
    toolbar.button("A", size=(28, 28), align=dh.Align.CENTER)
    toolbar.button("B", size=(28, 28), align=dh.Align.CENTER)

(``dh.row(gap=6, parent=panel)`` + ``panel.add(dh.button(...))`` still
works exactly the same — the methods are just sugar over that.)

See ``row()``'s docstring for how cross-axis alignment works (it reuses
each child's own ``align`` — no separate parameter needed).

Hover/click support needs a running modal operator to receive mouse
events (draw handlers are draw-only) — this module starts/stops one
automatically as soon as an interactive ``Button`` exists anywhere in the
tree, and it always ``PASS_THROUGH``es events it doesn't consume so normal
viewport navigation/selection keeps working.

Also keeps the original single-frame overlay API
(``draw_handler_start/stop/toggle/update/is_running/clear_all``) used by
``operators/uv.py`` and ``operators/preferences.py`` — implemented as a
special-case ``Box`` subclass under the hood, same signatures as before.

Ported from ``_old/operators/func_core/draw_handler.py``.
"""

import math

import bpy
import blf
import gpu
from dataclasses import dataclass
from enum import Enum, auto
from gpu_extras.batch import batch_for_shader

_REG_KEY = "DuckX_DrawHandles_Registry"

# Built lazily (not at import time): in background/headless mode (used by
# the "Check Addon (headless)" dev task) there is no GPU context yet, and
# gpu.shader.from_builtin() raises if called before one exists.
_shader = None


def _get_shader():
    global _shader
    if _shader is None:
        _shader = gpu.shader.from_builtin("UNIFORM_COLOR")
    return _shader


def _get_registry():
    """Returns the set of draw handlers stored in ``bpy.app.driver_namespace``.

    This survives module reloads and lets us clear everything at once.
    """
    ns = bpy.app.driver_namespace
    reg = ns.get(_REG_KEY)
    if reg is None:
        reg = set()
        ns[_REG_KEY] = reg
    return reg


def _tag_redraw_all_3dview():
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type == "VIEW_3D":
                for region in area.regions:
                    if region.type == "WINDOW":
                        region.tag_redraw()


def _blf_set_size(font_id, size):
    try:
        blf.size(font_id, size)
    except TypeError:
        # Blender < 4.0 required a dpi argument.
        blf.size(font_id, size, 72)


# ---------- Geometry helpers ----------
def _sharp_rect_verts(rect):
    x0, y0, x1, y1 = rect
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def _rounded_rect_verts(rect, radius, segments=8):
    x0, y0, x1, y1 = rect
    r = max(0.0, min(radius, (x1 - x0) / 2.0, (y1 - y0) / 2.0))

    # No "r <= 0 -> sharp rect" shortcut here: _stroke_ring_verts() below
    # pairs this rect's tessellation up 1:1 with an inset copy's, and needs
    # both to always have the same vertex count/angular layout even when
    # one of the two radii clamps to 0 (e.g. a thick stroke on a small
    # corner_radius). With r == 0 each corner's "arc" just degenerates to
    # segments+1 coincident copies of the sharp-corner point, which is
    # harmless — a few extra zero-length edges.
    corners = (
        (x1 - r, y0 + r, -90, 0),     # bottom-right
        (x1 - r, y1 - r, 0, 90),      # top-right
        (x0 + r, y1 - r, 90, 180),    # top-left
        (x0 + r, y0 + r, 180, 270),   # bottom-left
    )
    verts = []
    for cx, cy, start_deg, end_deg in corners:
        for i in range(segments + 1):
            t = math.radians(start_deg + (end_deg - start_deg) * (i / segments))
            verts.append((cx + r * math.cos(t), cy + r * math.sin(t)))
    return verts


def _rect_verts(rect, corner_radius=0):
    if corner_radius and corner_radius > 0:
        return _rounded_rect_verts(rect, corner_radius)
    return _sharp_rect_verts(rect)


def _stroke_ring_verts(rect, corner_radius, stroke_width, segments=8):
    """Verts for a ``TRI_STRIP`` filling the ring between ``rect`` and an
    inward-inset copy of it — i.e. the stroke, drawn as solid geometry
    instead of a GPU line primitive.

    Blender's line/polyline shaders extrude each straight sub-segment
    independently, perpendicular to its own direction, with no true miter
    fill at the joints; around a rounded corner (several short segments at
    slightly different angles) that can leave a subpixel gap at a joint,
    normally papered over by the shader's own antialiasing feather. Since
    a solid ring is just triangles (like the fill), it has no joints to
    leave gaps at and needs no such feather — corners are always exactly
    closed, and the width is always the exact pixel width requested.
    """
    x0, y0, x1, y1 = rect
    sw = max(0.0, min(stroke_width, (x1 - x0) / 2.0, (y1 - y0) / 2.0))
    inner_rect = (x0 + sw, y0 + sw, x1 - sw, y1 - sw)

    if corner_radius and corner_radius > 0:
        outer = _rounded_rect_verts(rect, corner_radius, segments)
        inner = _rounded_rect_verts(inner_rect, corner_radius - sw, segments)
    else:
        outer = _sharp_rect_verts(rect)
        inner = _sharp_rect_verts(inner_rect)

    verts = []
    for o, i in zip(outer, inner):
        verts.append(o)
        verts.append(i)
    verts.append(outer[0])
    verts.append(inner[0])
    return verts


# ---------- Data model ----------
class Align(Enum):
    """9-point alignment of an element relative to its parent's content
    rect (or the 3D View region, for a root element)."""
    TOP_LEFT = auto()
    TOP = auto()
    TOP_RIGHT = auto()
    LEFT = auto()
    CENTER = auto()
    RIGHT = auto()
    BOTTOM_LEFT = auto()
    BOTTOM = auto()
    BOTTOM_RIGHT = auto()


@dataclass
class Style:
    """Visual look of one element/state: ``fill``/``stroke`` are RGBA
    tuples or ``None`` to skip drawing that part."""
    fill: tuple = None
    stroke: tuple = None
    stroke_width: float = 1.0

    def scaled(self, fill_factor=1.0, alpha_boost=0.0):
        """Return a derived Style with brightness/alpha nudged — used to
        auto-generate hover/active looks from a single idle Style."""
        def adjust(color):
            if color is None:
                return None
            r, g, b, a = color
            return (
                min(1.0, max(0.0, r * fill_factor)),
                min(1.0, max(0.0, g * fill_factor)),
                min(1.0, max(0.0, b * fill_factor)),
                min(1.0, max(0.0, a + alpha_boost)),
            )
        return Style(fill=adjust(self.fill), stroke=adjust(self.stroke), stroke_width=self.stroke_width)


class Element:
    """Base of every widget: fixed pixel ``size``, a 9-point ``align``
    relative to its parent, and a pixel ``position`` that acts as an
    *inward* margin from whichever edge(s) it's anchored to — e.g.
    ``align=TOP_LEFT, position=(20, 20)`` sits 20px in from the top and
    20px in from the left, and the same ``position`` keeps that inset
    from any corner. For the purely-centered axis (no edge to be inset
    from) positive still means "toward the right"/"toward the top"."""

    def __init__(self, size=(100, 30), position=(0, 0), align=Align.TOP_LEFT):
        self.size = size
        self.position = position
        self.align = align
        self.parent = None
        self._cache_key = None
        self._cache_fill_batch = None
        self._cache_stroke_batch = None

    def measure(self):
        """Return this element's natural ``(w, h)`` — how much space it
        wants, used by flex containers (``Row``/``Column``) to size
        themselves and lay siblings out. Plain elements have a fixed
        ``size``; containers that hug their content (see ``_LinearLayout``
        below) override this to derive it from their children instead."""
        return self.size

    def resolve_rect(self, parent_rect, size=None):
        """Compute this element's ``(x0, y0, x1, y1)`` on screen, given
        its parent's (already resolved) rect.

        ``size`` overrides ``self.size`` for this computation only — used
        by auto-sized containers (``Row``/``Column``) whose effective size
        comes from ``measure()`` instead of a fixed ``self.size``."""
        px0, py0, px1, py1 = parent_rect
        pw, ph = px1 - px0, py1 - py0
        w, h = size if size is not None else self.size
        dx, dy = self.position
        align = self.align

        if align in (Align.TOP_LEFT, Align.LEFT, Align.BOTTOM_LEFT):
            x0 = px0 + dx
        elif align in (Align.TOP, Align.CENTER, Align.BOTTOM):
            x0 = px0 + (pw - w) / 2.0 + dx
        else:  # TOP_RIGHT, RIGHT, BOTTOM_RIGHT
            x0 = px1 - w - dx

        if align in (Align.BOTTOM_LEFT, Align.BOTTOM, Align.BOTTOM_RIGHT):
            y0 = py0 + dy
        elif align in (Align.LEFT, Align.CENTER, Align.RIGHT):
            y0 = py0 + (ph - h) / 2.0 + dy
        else:  # TOP_LEFT, TOP, TOP_RIGHT
            y0 = py1 - h - dy

        return (x0, y0, x0 + w, y0 + h)

    def hit_test(self, mx, my, parent_rect):
        x0, y0, x1, y1 = self.resolve_rect(parent_rect)
        return x0 <= mx <= x1 and y0 <= my <= y1

    def is_interactive(self):
        return False

    def draw(self, parent_rect):
        raise NotImplementedError

    def close(self):
        """Remove this element (and, if it's a Box, everything nested
        inside it) from the overlay entirely."""
        unregister_element(self)

    def _get_rect_batches(self, rect, corner_radius=0, stroke_width=1.0):
        # stroke_width is part of the geometry now (the ring's inner
        # boundary), not just a shader uniform, so it has to be part of
        # the cache key too.
        key = (rect, corner_radius, stroke_width)
        if self._cache_key != key:
            fill_verts = _rect_verts(rect, corner_radius)
            self._cache_fill_batch = batch_for_shader(_get_shader(), "TRI_FAN", {"pos": fill_verts})
            ring_verts = _stroke_ring_verts(rect, corner_radius, stroke_width)
            self._cache_stroke_batch = batch_for_shader(_get_shader(), "TRI_STRIP", {"pos": ring_verts})
            self._cache_key = key
        return self._cache_fill_batch, self._cache_stroke_batch

    def _draw_style(self, rect, style, corner_radius=0):
        if style is None or (style.fill is None and style.stroke is None):
            return
        fill_batch, stroke_batch = self._get_rect_batches(rect, corner_radius, style.stroke_width)
        gpu.state.blend_set("ALPHA")
        shader = _get_shader()
        shader.bind()
        if style.fill is not None:
            shader.uniform_float("color", style.fill)
            fill_batch.draw(shader)
        if style.stroke is not None:
            shader.uniform_float("color", style.stroke)
            stroke_batch.draw(shader)
        gpu.state.blend_set("NONE")


class Box(Element):
    """Container element: draws its own fill/stroke, then lays its
    children out inside its (padded) content rect, each according to its
    own ``align``/``position``.

    ``size=None`` (the default) auto-sizes the box to hug its children —
    see ``measure()``. Pass an explicit ``size=(w, h)`` to fix it instead,
    the same choice ``Row``/``Column`` offer."""

    # X-axis buckets mirror Element.resolve_rect's own: an align whose
    # name isn't in this set is X-centered (TOP/CENTER/BOTTOM), so it has
    # no fixed left/right edge to measure "space needed" from.
    _X_EDGE_ALIGNS = (Align.TOP_LEFT, Align.LEFT, Align.BOTTOM_LEFT,
                       Align.TOP_RIGHT, Align.RIGHT, Align.BOTTOM_RIGHT)
    # Y-axis buckets, same idea: an align not in this set is Y-centered
    # (LEFT/CENTER/RIGHT).
    _Y_EDGE_ALIGNS = (Align.TOP_LEFT, Align.TOP, Align.TOP_RIGHT,
                       Align.BOTTOM_LEFT, Align.BOTTOM, Align.BOTTOM_RIGHT)

    def __init__(self, fill=None, stroke=None, stroke_width=1.0,
                 size=None, position=(20, 20), align=Align.TOP_LEFT,
                 padding=8, corner_radius=0):
        super().__init__(size=size, position=position, align=align)
        self.style = Style(fill=fill, stroke=stroke, stroke_width=stroke_width)
        self.padding = padding
        self.corner_radius = corner_radius
        self.children = []

    def add(self, element):
        """Add a child element (``Box`` or ``Button``), aligned inside
        this box's content area. Returns the element, so calls can be
        chained/assigned in one line.

        Handles ``box.add(draw_handler.button(...))`` gracefully: since
        the factory functions register a parent-less element as its own
        root, adding it here demotes it from root to child instead of
        leaving it registered (and drawn/hit-tested) in both places."""
        if element in _roots:
            _roots.remove(element)
            _maybe_remove_draw_handler()
        element.parent = self
        self.children.append(element)
        _on_registry_changed()
        return element

    def remove(self, element):
        if element in self.children:
            self.children.remove(element)
            element.parent = None

    # ---- Blender-panel-style nesting: mirrors ``UILayout.row()`` /
    # ``.column()`` / ``.box()`` / ``.operator()`` — call these *on* a
    # container to create+add a child in one step and get it back for
    # further chaining, e.g. ``col = panel.column(); col.row().button("A")``,
    # the same shape as ``col = layout.column(); col.row().operator(...)``.
    # ``Row``/``Column`` inherit these too (both are ``Box`` subclasses),
    # so any container can spawn any other kind of container, just like
    # every ``UILayout`` sub-layout can.
    def row(self, **kwargs):
        """Create a ``Row``, add it as a child of this container, and
        return it. Equivalent to ``draw_handler.row(parent=self, **kwargs)``."""
        return row(parent=self, **kwargs)

    def column(self, **kwargs):
        """Create a ``Column``, add it as a child of this container, and
        return it. Equivalent to ``draw_handler.column(parent=self, **kwargs)``."""
        return column(parent=self, **kwargs)

    def box(self, **kwargs):
        """Create a nested ``Box``, add it as a child of this container,
        and return it. Equivalent to ``draw_handler.box(parent=self, **kwargs)``."""
        return box(parent=self, **kwargs)

    def button(self, *args, **kwargs):
        """Create a ``Button``, add it as a child of this container, and
        return it. Equivalent to ``draw_handler.button(*args, parent=self, **kwargs)``."""
        return button(*args, parent=self, **kwargs)

    def measure(self):
        """Return this box's natural ``(w, h)``.

        With an explicit ``size`` (fixed, like before) this is just that,
        unchanged. With ``size=None`` (auto), it hugs whatever space its
        children need: for each child, take ``child.measure()`` plus its
        own ``position``/``align``, then use the *largest* requirement on
        each axis (plus padding). An edge-anchored child (e.g. ``LEFT``
        for the X axis, ``TOP`` for the Y axis) needs exactly
        ``position + size`` from that edge; a centered child (e.g.
        ``CENTER``, or ``TOP``/``BOTTOM`` which are still X-centered) has
        no edge to measure from, so its ``position`` is instead treated
        as a symmetric margin (``size + 2 * abs(position)``) — matching
        how ``Element.resolve_rect`` centers it either side of that
        offset.

        This is only well-defined when children don't need to coexist
        without overlapping (e.g. one ``LEFT`` child and one ``RIGHT``
        child both wanting most of the width) — for that, nest a ``Row``/
        ``Column`` instead, which lays siblings out relative to each
        other on purpose (see ``_LinearLayout``)."""
        if self.size is not None:
            return self.size
        if not self.children:
            return (2 * self.padding, 2 * self.padding)

        max_w = max_h = 0.0
        for child in self.children:
            w, h = child.measure()
            dx, dy = child.position
            needed_w = (dx + w) if child.align in self._X_EDGE_ALIGNS else (w + 2 * abs(dx))
            needed_h = (dy + h) if child.align in self._Y_EDGE_ALIGNS else (h + 2 * abs(dy))
            max_w = max(max_w, needed_w)
            max_h = max(max_h, needed_h)

        return (max_w + 2 * self.padding, max_h + 2 * self.padding)

    def resolve_rect(self, parent_rect, size=None):
        return super().resolve_rect(parent_rect, size=size if size is not None else self.measure())

    def content_rect(self, rect):
        x0, y0, x1, y1 = rect
        p = self.padding
        x0p, x1p = x0 + p, x1 - p
        y0p, y1p = y0 + p, y1 - p
        if x1p < x0p:
            x0p = x1p = (x0 + x1) / 2.0
        if y1p < y0p:
            y0p = y1p = (y0 + y1) / 2.0
        return (x0p, y0p, x1p, y1p)

    def layout_children(self, rect):
        """Return ``[(child, child_parent_rect), ...]`` given this box's
        own already-resolved ``rect`` — the single hook both ``draw()``
        and the module-level hit-testing tree-walk use, so the two always
        agree on where every child actually is.

        Plain ``Box``: every child gets the same padded content rect and
        positions itself within it via its own ``align``/``position``
        (current behaviour, unchanged). ``Row``/``Column`` (see
        ``_LinearLayout`` below) override this to hand each child its own
        slice of the content rect instead."""
        inner = self.content_rect(rect)
        return [(child, inner) for child in self.children]

    def draw(self, parent_rect):
        rect = self.resolve_rect(parent_rect)
        self._draw_style(rect, self.style, self.corner_radius)
        for child, child_rect in self.layout_children(rect):
            child.draw(child_rect)
        return rect


class Button(Element):
    """Clickable element with idle/hover/active looks (each a full
    ``Style`` — fill + stroke) and an optional text label."""

    def __init__(self, label=None, size=(120, 30), position=(0, 0), align=Align.CENTER,
                 fill=None, stroke=None, stroke_width=1.0, text_color=(1, 1, 1, 1),
                 idle=None, hover=None, active=None, on_click=None, font_size=14):
        super().__init__(size=size, position=position, align=align)
        self.idle = idle if idle is not None else Style(fill=fill, stroke=stroke, stroke_width=stroke_width)
        # If hover/active aren't explicitly styled, derive a reasonable
        # look from idle so a simple button still gives visual feedback.
        self.hover = hover if hover is not None else self.idle.scaled(fill_factor=1.25, alpha_boost=0.1)
        self.active = active if active is not None else self.idle.scaled(fill_factor=0.8, alpha_boost=0.15)
        self.label = label
        self.text_color = text_color
        self.font_size = font_size
        self.on_click = on_click
        self.state = "idle"  # "idle" | "hover" | "active", driven by the input modal

    def is_interactive(self):
        return True

    def _current_style(self):
        return {"idle": self.idle, "hover": self.hover, "active": self.active}[self.state]

    def draw(self, parent_rect):
        rect = self.resolve_rect(parent_rect)
        self._draw_style(rect, self._current_style())
        if self.label:
            self._draw_label(rect)
        return rect

    def _draw_label(self, rect):
        x0, y0, x1, y1 = rect
        font_id = 0
        _blf_set_size(font_id, self.font_size)
        text_w, text_h = blf.dimensions(font_id, self.label)
        tx = x0 + ((x1 - x0) - text_w) / 2.0
        ty = y0 + ((y1 - y0) - text_h) / 2.0
        blf.color(font_id, *self.text_color)
        blf.position(font_id, tx, ty, 0)
        blf.draw(font_id, self.label)


class _LinearLayout(Box):
    """Shared implementation behind ``Row``/``Column``: lays children out
    one after another along a main axis with ``gap`` between them,
    instead of stacking every child on the same content rect like a plain
    ``Box`` does.

    Hugs its children by default (``size=None``) — see ``measure()``,
    which sums the main-axis sizes (plus ``gap``s) and takes the max of
    the cross-axis sizes, recursing into any nested ``Row``/``Column``.
    Passing an explicit ``size`` still works exactly like ``Box`` (fixed,
    not derived from children) and makes ``main_align`` meaningful (see
    below), since there's then room left over to distribute.

    No dedicated cross-axis parameter: a child's cell always spans the
    *entire* cross-axis of the content rect, but is sized to exactly fit
    the child on the main axis. Since a child positions itself within its
    cell using its own existing ``align``, the main-axis component of
    that ``align`` is then a no-op (the cell already matches its size
    there) while the cross-axis component works exactly as expected —
    e.g. in a ``Row`` (main axis = X), give a child ``align=Align.TOP``/
    ``CENTER``/``BOTTOM`` to control its vertical position; in a
    ``Column`` (main axis = Y), use ``LEFT``/``CENTER``/``RIGHT`` for its
    horizontal position. A child's own ``position`` offset still applies
    as an extra nudge on top of that.
    """
    _is_row = True  # Column flips this to False

    def __init__(self, gap=8, main_align="start", padding=8, size=None,
                 position=(20, 20), align=Align.TOP_LEFT,
                 fill=None, stroke=None, stroke_width=1.0, corner_radius=0):
        super().__init__(fill=fill, stroke=stroke, stroke_width=stroke_width,
                          size=size, position=position, align=align,
                          padding=padding, corner_radius=corner_radius)
        self.gap = gap
        self.main_align = main_align

    def measure(self):
        if self.size is not None:
            return self.size
        sizes = [child.measure() for child in self.children]
        if not sizes:
            return (2 * self.padding, 2 * self.padding)
        gaps = self.gap * (len(sizes) - 1)
        if self._is_row:
            main_total = sum(w for w, _h in sizes) + gaps
            cross_max = max(h for _w, h in sizes)
            return (main_total + 2 * self.padding, cross_max + 2 * self.padding)
        else:
            main_total = sum(h for _w, h in sizes) + gaps
            cross_max = max(w for w, _h in sizes)
            return (cross_max + 2 * self.padding, main_total + 2 * self.padding)

    # resolve_rect() needs no override here — Box.resolve_rect() already
    # falls back to self.measure() when size is None, and measure() above
    # is what makes that hug the row/column's children instead of a plain
    # Box's (polymorphism takes care of the rest).

    def layout_children(self, rect):
        if not self.children:
            return []
        ix0, iy0, ix1, iy1 = self.content_rect(rect)
        main_sizes = [
            (child.measure()[0] if self._is_row else child.measure()[1])
            for child in self.children
        ]
        n = len(main_sizes)
        available = (ix1 - ix0) if self._is_row else (iy1 - iy0)
        needed = sum(main_sizes) + self.gap * (n - 1)
        extra = max(0.0, available - needed)

        gap = self.gap
        start_offset = 0.0
        if self.main_align == "center":
            start_offset = extra / 2.0
        elif self.main_align == "end":
            start_offset = extra
        elif self.main_align == "space_between" and n > 1:
            gap = self.gap + extra / (n - 1)
        elif self.main_align == "space_around" and n > 0:
            start_offset = extra / (2.0 * n)
            gap = self.gap + extra / n
        # "start" (default) and single-child space_between/space_around: no offset.

        cells = []
        if self._is_row:
            cursor = ix0 + start_offset
            for main_size in main_sizes:
                cells.append((cursor, iy0, cursor + main_size, iy1))
                cursor += main_size + gap
        else:
            # Column main axis runs top -> down; y1 is the top in this
            # bottom-up coordinate system, so "start" begins at iy1.
            cursor = iy1 - start_offset
            for main_size in main_sizes:
                cells.append((ix0, cursor - main_size, ix1, cursor))
                cursor -= main_size + gap

        return list(zip(self.children, cells))


class Row(_LinearLayout):
    """A ``Row`` lays its children out left-to-right. See
    ``_LinearLayout`` for ``measure()``/cross-axis-alignment details."""
    _is_row = True


class Column(_LinearLayout):
    """A ``Column`` lays its children out top-to-bottom. See
    ``_LinearLayout`` for ``measure()``/cross-axis-alignment details."""
    _is_row = False


# ---------- Tree registry (root elements + tree-walking helpers) ----------
_roots = []
_draw_handle = None
_input_running = False


def _walk_tree(element, parent_rect):
    yield element, parent_rect
    if isinstance(element, Box):
        rect = element.resolve_rect(parent_rect)
        for child, child_rect in element.layout_children(rect):
            yield from _walk_tree(child, child_rect)


def _iter_all_elements(region_rect):
    for root in list(_roots):
        yield from _walk_tree(root, region_rect)


def _any_interactive():
    for element, _ in _iter_all_elements((0, 0, 1, 1)):
        if element.is_interactive():
            return True
    return False


def _hit_test_topmost(mx, my, region_rect):
    """Last matching element wins (drawn last = visually on top)."""
    hit = None
    for element, parent_rect in _iter_all_elements(region_rect):
        if element.is_interactive() and element.hit_test(mx, my, parent_rect):
            hit = element
    return hit


def _register_root(element):
    _roots.append(element)
    _ensure_draw_handler()
    _on_registry_changed()
    _tag_redraw_all_3dview()
    return element


def unregister_element(element):
    """Remove a box/button (and everything nested inside it, if it's a
    Box) from the overlay. Safe to call even if already removed."""
    parent = element.parent
    if parent is not None:
        parent.remove(element)
    elif element in _roots:
        _roots.remove(element)
        element.parent = None
    _maybe_remove_draw_handler()
    _tag_redraw_all_3dview()


# ---------- Drawing ----------
def _draw_callback():
    region = bpy.context.region
    if region is None:
        return
    w, h = region.width, region.height
    if w <= 0 or h <= 0:
        return

    region_rect = (0, 0, w, h)
    for root in list(_roots):
        try:
            root.draw(region_rect)
        except Exception as e:
            print(f"[DuckX Tools] draw_handler: element failed to draw: {e}")


def _ensure_draw_handler():
    global _draw_handle
    if _draw_handle is None:
        _draw_handle = bpy.types.SpaceView3D.draw_handler_add(
            _draw_callback, (), "WINDOW", "POST_PIXEL"
        )
        _get_registry().add(_draw_handle)


def _maybe_remove_draw_handler():
    global _draw_handle
    if _draw_handle is not None and not _roots:
        try:
            bpy.types.SpaceView3D.draw_handler_remove(_draw_handle, "WINDOW")
        except Exception:
            pass
        _get_registry().discard(_draw_handle)
        _draw_handle = None


# ---------- Input (hover/click) — self-managing modal ----------
def _on_registry_changed():
    if _any_interactive():
        _ensure_input_running()
    # Stopping is handled lazily: the modal checks _any_interactive()
    # itself on every tick and cancels itself once nothing is left.


def _ensure_input_running():
    global _input_running
    if _input_running:
        return
    try:
        bpy.ops.duckx_tools.ui_overlay_input('INVOKE_DEFAULT')
    except Exception as e:
        print(f"[DuckX Tools] could not start UI overlay input: {e}")


class DUCKX_OT_ui_overlay_input(bpy.types.Operator):
    """Background modal that feeds mouse events to draw_handler's Buttons
    (hover/click). Auto-started by draw_handler when needed, auto-stops
    once no interactive element is left. PASS_THROUGH's everything it
    doesn't consume, so viewport navigation/selection keeps working."""
    bl_idname = "duckx_tools.ui_overlay_input"
    bl_label = "DuckX UI Overlay Input"
    bl_options = {'INTERNAL'}

    _hover = None
    _pressed = None

    def invoke(self, context, event):
        global _input_running
        _input_running = True
        self._hover = None
        self._pressed = None
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def modal(self, context, event):
        if not _any_interactive():
            return self._end()

        area = context.area
        region = context.region
        if area is None or area.type != 'VIEW_3D' or region is None or region.type != 'WINDOW':
            return {'PASS_THROUGH'}

        region_rect = (0, 0, region.width, region.height)
        mx, my = event.mouse_region_x, event.mouse_region_y

        if event.type == 'MOUSEMOVE' and self._pressed is None:
            hovered = _hit_test_topmost(mx, my, region_rect)
            if hovered is not self._hover:
                if self._hover is not None:
                    self._hover.state = "idle"
                self._hover = hovered
                if hovered is not None:
                    hovered.state = "hover"
                area.tag_redraw()
            return {'PASS_THROUGH'}

        if event.type == 'LEFTMOUSE' and event.value == 'PRESS':
            hovered = _hit_test_topmost(mx, my, region_rect)
            if hovered is not None:
                self._pressed = hovered
                hovered.state = "active"
                area.tag_redraw()
                return {'RUNNING_MODAL'}
            return {'PASS_THROUGH'}

        if event.type == 'LEFTMOUSE' and event.value == 'RELEASE' and self._pressed is not None:
            pressed = self._pressed
            self._pressed = None
            still_hovered = _hit_test_topmost(mx, my, region_rect) is pressed
            pressed.state = "hover" if still_hovered else "idle"
            self._hover = pressed if still_hovered else None
            area.tag_redraw()
            if still_hovered and pressed.on_click:
                try:
                    pressed.on_click()
                except Exception as e:
                    print(f"[DuckX Tools] button on_click failed: {e}")
            return {'RUNNING_MODAL'}

        return {'PASS_THROUGH'}

    def _end(self):
        global _input_running
        if self._hover is not None:
            self._hover.state = "idle"
        if self._pressed is not None:
            self._pressed.state = "idle"
        self._hover = None
        self._pressed = None
        _input_running = False
        return {'CANCELLED'}


# ---------- Public API ----------
def _nested_layout_defaults(parent, position, padding):
    """Root containers keep a viewport inset + panel padding; nested ones
    (``panel.row()`` / ``.column()`` / ``.box()``, or ``parent=...``) default
    to flush ``position=(0, 0)`` and ``padding=0`` so children don't inherit
    the root 20px inset and poke past the parent — the bug that made the
    UI toolkit demo's buttons overflow the panel."""
    if position is None:
        position = (0, 0) if parent is not None else (20, 20)
    if padding is None:
        padding = 0 if parent is not None else 8
    return position, padding


def box(fill=None, stroke=None, stroke_width=1.0, size=None,
        position=None, align=Align.TOP_LEFT, padding=None, corner_radius=0,
        parent=None):
    """Create a ``Box`` — the main container element. Draws a filled/
    stroked rectangle and lays out anything added to it via ``.add()``.
    Anchors to the 3D View region unless ``parent`` (another Box) is
    given, in which case it nests inside that box's content area.

    Defaults depend on nesting: a root box uses ``position=(20, 20)`` and
    ``padding=8``; a nested box (``parent=...`` or ``some_box.box()``)
    uses ``position=(0, 0)`` and ``padding=0`` so it sits flush in its
    parent's content rect. Pass either explicitly to override.

    Hugs its children by default (``size=None``, same as ``row()``/
    ``column()``) — see ``Box.measure()`` for exactly how that's derived
    (works cleanly for the common case, e.g. one child, or several
    stacked with matching alignment; for children that need to coexist
    without overlapping — like a left-anchored label next to a
    right-anchored button — nest a ``row()``/``column()`` instead, which
    is built for exactly that). Pass an explicit ``size=(w, h)`` to fix
    it, like before."""
    position, padding = _nested_layout_defaults(parent, position, padding)
    element = Box(fill=fill, stroke=stroke, stroke_width=stroke_width, size=size,
                  position=position, align=align, padding=padding, corner_radius=corner_radius)
    if parent is not None:
        parent.add(element)
    else:
        _register_root(element)
    return element


def button(label=None, size=(120, 30), position=(0, 0), align=Align.CENTER,
           fill=None, stroke=None, stroke_width=1.0, text_color=(1, 1, 1, 1),
           idle=None, hover=None, active=None, on_click=None, font_size=14,
           parent=None):
    """Create a clickable ``Button``.

    Simple form — a single look, hover/active auto-derived::

        draw_handler.button("Apply", fill=(0.2, 0.6, 1, 1), stroke=(1, 1, 1, 0.5),
                             size=(100, 30), position=(0, 0), on_click=my_func)

    Full form — explicit fill+stroke per state::

        draw_handler.button(
            idle=Style(fill=..., stroke=...),
            hover=Style(fill=..., stroke=...),
            active=Style(fill=..., stroke=...),
            size=(32, 32), position=(10, 10), align=Align.BOTTOM_RIGHT,
            on_click=my_func)

    Pass ``parent=some_box`` (or call ``some_box.add(...)`` on the
    result) to nest it inside a container instead of anchoring it
    directly to the 3D View region.
    """
    element = Button(label=label, size=size, position=position, align=align,
                      fill=fill, stroke=stroke, stroke_width=stroke_width,
                      text_color=text_color, idle=idle, hover=hover, active=active,
                      on_click=on_click, font_size=font_size)
    if parent is not None:
        parent.add(element)
    else:
        _register_root(element)
    return element


def _make_linear_layout(cls, gap, main_align, padding, size, position, align,
                         fill, stroke, stroke_width, corner_radius, parent):
    element = cls(gap=gap, main_align=main_align, padding=padding, size=size,
                  position=position, align=align, fill=fill, stroke=stroke,
                  stroke_width=stroke_width, corner_radius=corner_radius)
    if parent is not None:
        parent.add(element)
    else:
        _register_root(element)
    return element


def row(gap=8, main_align="start", padding=None, size=None,
        position=None, align=Align.TOP_LEFT,
        fill=None, stroke=None, stroke_width=1.0, corner_radius=0,
        parent=None):
    """Create a ``Row`` — a flex-like container that lays children out
    left-to-right with ``gap`` px between them.

    Hugs its children by default (``size=None``): width/height are
    derived automatically from what's inside, no need to guess pixels.
    Pass an explicit ``size`` to override that and make ``main_align``
    ("start"/"center"/"end"/"space_between"/"space_around") meaningful,
    the same way ``box()``'s ``fill``/``stroke``/``corner_radius`` give it
    an optional background panel look::

        toolbar = draw_handler.row(gap=6, position=(20, 20))
        toolbar.add(draw_handler.button("A", size=(28, 28), align=draw_handler.Align.CENTER))
        toolbar.add(draw_handler.button("B", size=(28, 28), align=draw_handler.Align.CENTER))

    Or, if nesting inside another container, call ``.row()`` on it
    instead — same result, one step, reads like Blender's own
    ``layout.row()``::

        toolbar = panel.row(gap=6)
        toolbar.button("A", size=(28, 28), align=draw_handler.Align.CENTER)
        toolbar.button("B", size=(28, 28), align=draw_handler.Align.CENTER)

    Nested rows default to ``position=(0, 0)`` and ``padding=0`` (root
    rows keep the viewport inset / padding); see
    ``_nested_layout_defaults``.

    A child's own ``align`` still applies for cross-axis (vertical)
    positioning within the row — e.g. ``Align.TOP``/``CENTER``/``BOTTOM``
    — see ``Row``'s docstring for why the horizontal component of that
    ``align`` has no effect here.

    Pass ``parent=some_box_or_row_or_column`` to nest instead of
    anchoring directly to the 3D View region — rows/columns can be
    nested arbitrarily deep in one another (same as ``Box.row()``, just
    spelled as a keyword arg instead of a method call — see above).
    """
    position, padding = _nested_layout_defaults(parent, position, padding)
    return _make_linear_layout(Row, gap, main_align, padding, size, position, align,
                                fill, stroke, stroke_width, corner_radius, parent)


def column(gap=8, main_align="start", padding=None, size=None,
           position=None, align=Align.TOP_LEFT,
           fill=None, stroke=None, stroke_width=1.0, corner_radius=0,
           parent=None):
    """Create a ``Column`` — a flex-like container that lays children out
    top-to-bottom with ``gap`` px between them. Same parameters/behaviour
    as ``row()`` (see its docstring), just the other axis: a child's own
    ``align`` controls its horizontal (cross-axis) position — e.g.
    ``Align.LEFT``/``CENTER``/``RIGHT``.
    """
    position, padding = _nested_layout_defaults(parent, position, padding)
    return _make_linear_layout(Column, gap, main_align, padding, size, position, align,
                                fill, stroke, stroke_width, corner_radius, parent)


# ---------- Legacy frame-overlay API (kept for backward compatibility with
# operators/uv.py and operators/preferences.py — same signatures as before,
# now implemented as a special-case Box under the hood). ----------
class _FrameOverlay(Box):
    """A Box that always stretches to fill the whole region minus a
    margin, ignoring size/position/align (unlike a normal Box)."""

    def __init__(self, color, thickness, margin):
        super().__init__(fill=None, stroke=tuple(color), stroke_width=float(thickness), padding=0)
        self.margin = int(margin)

    def resolve_rect(self, parent_rect):
        x0, y0, x1, y1 = parent_rect
        m = self.margin
        return (x0 + m, y0 + m, x1 - m, y1 - m)


_legacy_frame = None
_frame_color = (0.0, 1.0, 0.0, 1.0)
_frame_thickness = 2.0
_frame_margin = 8


def draw_handler_start(color=(0.0, 1.0, 0.0, 1.0), thickness=2.0, margin=8):
    """Start drawing the frame overlay on every 3D View."""
    global _legacy_frame, _frame_color, _frame_thickness, _frame_margin
    _frame_color = tuple(color)
    _frame_thickness = float(thickness)
    _frame_margin = int(margin)

    if _legacy_frame is None:
        _legacy_frame = _FrameOverlay(_frame_color, _frame_thickness, _frame_margin)
        _register_root(_legacy_frame)
    else:
        _legacy_frame.style = Style(fill=None, stroke=_frame_color, stroke_width=_frame_thickness)
        _legacy_frame.margin = _frame_margin
        _tag_redraw_all_3dview()


def draw_handler_stop():
    """Stop drawing the frame overlay (only this module's current handler)."""
    global _legacy_frame
    if _legacy_frame is not None:
        unregister_element(_legacy_frame)
        _legacy_frame = None


def draw_handler_toggle(color=None, thickness=None, margin=None):
    """Toggle on/off (re-opens with the given params, or the previous ones)."""
    if draw_handler_is_running():
        draw_handler_stop()
    else:
        c = color if color is not None else _frame_color
        t = thickness if thickness is not None else _frame_thickness
        m = margin if margin is not None else _frame_margin
        draw_handler_start(c, t, m)


def draw_handler_update(color=None, thickness=None, margin=None):
    """Update parameters while the overlay is running."""
    global _frame_color, _frame_thickness, _frame_margin
    if color is not None:
        _frame_color = tuple(color)
    if thickness is not None:
        _frame_thickness = float(thickness)
    if margin is not None:
        _frame_margin = int(margin)
    if draw_handler_is_running():
        _legacy_frame.style = Style(fill=None, stroke=_frame_color, stroke_width=_frame_thickness)
        _legacy_frame.margin = _frame_margin
        _tag_redraw_all_3dview()


def draw_handler_is_running():
    return _legacy_frame is not None


def draw_handler_clear_all():
    """Remove every overlay handler this module/addon has ever created
    (including stale ones from before a module reload), reset any
    lingering GPU state, and force a redraw of every 3D View. Returns
    the number of draw handlers removed."""
    global _draw_handle, _legacy_frame, _roots, _input_running
    removed = 0

    reg = _get_registry()
    for h in list(reg):
        try:
            bpy.types.SpaceView3D.draw_handler_remove(h, "WINDOW")
            removed += 1
        except Exception:
            pass
        finally:
            reg.discard(h)

    if _draw_handle is not None:
        try:
            bpy.types.SpaceView3D.draw_handler_remove(_draw_handle, "WINDOW")
            removed += 1
        except Exception:
            pass
        _draw_handle = None

    _roots = []
    _legacy_frame = None
    _input_running = False

    try:
        gpu.state.line_width_set(1.0)
        gpu.state.blend_set("NONE")
    except Exception:
        pass

    _tag_redraw_all_3dview()
    return removed
