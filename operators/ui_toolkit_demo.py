"""Interactive test/demo for ``operators/func_core/draw_handler.py``'s
Box/Row/Column/Button viewport UI toolkit.

Also still shows the full plug-in contract other feature files can
follow — operator + sidebar panel section — with zero changes required
anywhere else in the codebase. Delete this file to remove the demo.
"""

import bpy

from ..core import registry
from .func_core import draw_handler

_demo_box = None  # the root Box while the demo overlay is open, else None


def _stop_demo():
    global _demo_box
    if _demo_box is not None:
        _demo_box.close()
        _demo_box = None


def _on_toolbar_click(label):
    print(f"[DuckX Tools] UI Toolkit demo: '{label}' button clicked")


# Demo layout (see the panel this builds)::
#
#     [            title            [x] ]
#     [ [        button A        ] ]
#     [ [button B][button C] ]
#     [             X  [button X] ]
#     [             Y  [button Y] ]
#     [             Z  [button Z] ]
#
# Every row below is sized so its children's widths + gaps add up to
# exactly _CONTENT_WIDTH — a plain hugging Row already ends up exactly
# that wide with no size override needed. The one exception is the title
# row: its label's width is arbitrary/independent of the panel, so *it*
# gets an explicit `size=(_CONTENT_WIDTH, ...)` + `main_align=
# "space_between"` to push "x" out to the row's true right edge instead.
_CONTENT_WIDTH = 256
# > corner_radius (see below) so the content area's flush bottom/side
# edges sit inside the panel's straight walls, not tangent to its
# rounded corners (which reads as visually "cut off" at that radius).
_PANEL_PADDING = 8


def _build_demo_overlay():
    # Column: from here on everything nests via .row()/.column()/.button()
    # called *on* the parent container — create+add in one step, same
    # shape as Blender's own `layout.row()`/`.column()`/`.operator()`
    # chaining, so building this doesn't feel like a separate system to
    # learn. (The free-function + parent=/.add() form still works
    # everywhere too, see draw_handler's module docstring.)
    #
    # Nested `.row()`/`.column()` default to position=(0, 0) and
    # padding=0 (unlike root containers), so buttons stay inside the
    # panel instead of inheriting the root 20px viewport inset.
    #
    # `panel` itself is left at its default size=None: it has exactly one
    # child (`content`, a TOP_LEFT-anchored Column), so Box.measure()
    # hugs it to exactly content's own auto-computed size + padding —
    # no need to hand-sum the 6 rows' heights here, and nothing to keep
    # in sync if a row below changes size.
    panel = draw_handler.box(
        fill=(0.05, 0.05, 0.05, 0.75), stroke=(1, 1, 1, 1), stroke_width=1,
        position=(215, 50), align=draw_handler.Align.TOP_LEFT,
        padding=_PANEL_PADDING, corner_radius=8,
    )
    content = panel.column(gap=8, align=draw_handler.Align.TOP_LEFT)

    # Row 0: title text + a small "x" close button pushed to the far
    # right — the row's one deliberate use of an explicit size +
    # main_align="space_between" (see the module-level comment above).
    title_row = content.row(size=(_CONTENT_WIDTH, 24), main_align="space_between")
    title_row.button(
        "UI Toolkit Demo", size=(200, 24), align=draw_handler.Align.CENTER,
        fill=None, stroke=None,
    )
    title_row.button(
        "x", size=(20, 20), align=draw_handler.Align.CENTER,
        idle=draw_handler.Style(fill=(0.75, 0.2, 0.2, 0.9), stroke=(1, 1, 1, 0.5)),
        hover=draw_handler.Style(fill=(0.95, 0.3, 0.3, 1.0), stroke=(1, 1, 1, 0.9)),
        active=draw_handler.Style(fill=(0.55, 0.1, 0.1, 1.0), stroke=(1, 1, 1, 1.0)),
        on_click=_stop_demo,
    )

    # Row 1: a single button, sized to hug the row to the full content
    # width all on its own.
    row_a = content.row()
    row_a.button(
        "button A", size=(_CONTENT_WIDTH, 30), align=draw_handler.Align.CENTER,
        fill=(0.2, 0.55, 0.95, 1.0), stroke=(1, 1, 1, 0.5),
        on_click=lambda: _on_toolbar_click("button A"),
    )

    # Row 2: two buttons splitting that same width evenly.
    bc_gap = 8
    bc_width = (_CONTENT_WIDTH - bc_gap) / 2.0
    row_bc = content.row(gap=bc_gap)
    for label in ("button B", "button C"):
        row_bc.button(
            label, size=(bc_width, 30), align=draw_handler.Align.CENTER,
            fill=(0.2, 0.55, 0.95, 1.0), stroke=(1, 1, 1, 0.5),
            on_click=lambda label=label: _on_toolbar_click(label),
        )

    # Rows 3-5: a short axis label ("X"/"Y"/"Z") next to a same-axis-
    # colored button filling the rest of the row — a common Blender-panel
    # shape (label, then a wide control beside it), using Blender's own
    # X/Y/Z axis color convention (red/green/blue).
    axis_label_w, axis_gap = 20, 10
    axis_colors = {
        "X": (0.8, 0.25, 0.25, 1.0),
        "Y": (0.35, 0.7, 0.35, 1.0),
        "Z": (0.3, 0.45, 0.85, 1.0),
    }
    for axis, color in axis_colors.items():
        axis_row = content.row(gap=axis_gap)
        axis_row.button(
            axis, size=(axis_label_w, 26), align=draw_handler.Align.CENTER,
            fill=None, stroke=None,
        )
        axis_row.button(
            f"button {axis}", size=(_CONTENT_WIDTH - axis_label_w - axis_gap, 26),
            align=draw_handler.Align.CENTER, fill=color, stroke=(1, 1, 1, 0.5),
            on_click=lambda axis=axis: _on_toolbar_click(f"button {axis}"),
        )

    return panel


def _start_demo():
    global _demo_box
    if _demo_box is None:
        _demo_box = _build_demo_overlay()


class DUCKX_OT_toggle_ui_demo(bpy.types.Operator):
    bl_idname = "duckx_tools.toggle_ui_demo"
    bl_label = "Toggle UI Toolkit Demo"
    bl_description = (
        "Show/hide a demo overlay panel built with func_core.draw_handler's "
        "Box/Button toolkit \u2014 hover and click the buttons in the 3D View"
    )

    def execute(self, context):
        if _demo_box is not None:
            _stop_demo()
            self.report({'INFO'}, "UI Toolkit demo closed")
        else:
            _start_demo()
            self.report({'INFO'}, "UI Toolkit demo opened \u2014 try it in the 3D View")
        return {'FINISHED'}


def draw_section(self, context, layout, props):
    running = _demo_box is not None
    layout.operator(
        DUCKX_OT_toggle_ui_demo.bl_idname,
        text="Hide UI Toolkit Demo" if running else "Show UI Toolkit Demo",
        icon='CANCEL' if running else 'WINDOW',
        depress=running,
    )


def register():
    registry.register_panel_section("UI Toolkit Demo", draw_section, tab="SETTING")


def unregister():
    # Make sure the overlay (and its input modal) don't outlive the addon.
    _stop_demo()
    registry.unregister_panel_section("UI Toolkit Demo")
