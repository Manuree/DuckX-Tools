"""DuckXMenu section order (SETTING tab) persisted as ``menu_order.json``."""

from bpy.props import EnumProperty, StringProperty
from bpy.types import Operator

from ..core import registry
from ..icons import icons
from .func_core import json_tools

MENU_ORDER_FILE = "menu_order.json"


def load_menu_order():
    data = json_tools.read_json(MENU_ORDER_FILE, default={"order": []})
    order = data.get("order", [])
    if not isinstance(order, list):
        order = []
    registry.set_menu_order(order)


def save_menu_order() -> bool:
    return json_tools.write_json(
        MENU_ORDER_FILE,
        {"order": registry.get_menu_order()},
    )


class DUCKX_OT_MenuOrderMove(Operator):
    bl_idname = "duckx_tools.menu_order_move"
    bl_label = "Move Menu Section"
    bl_description = "Move this DuckXMenu section up or down"
    bl_options = {"INTERNAL"}

    section_id: StringProperty(options={"SKIP_SAVE", "HIDDEN"})
    direction: EnumProperty(
        items=(
            ("UP", "Up", ""),
            ("DOWN", "Down", ""),
        ),
        options={"SKIP_SAVE", "HIDDEN"},
    )

    def execute(self, context):
        delta = -1 if self.direction == "UP" else 1
        if not registry.move_menu_section(self.section_id, delta):
            return {"CANCELLED"}
        if not save_menu_order():
            self.report({"WARNING"}, f"Could not write {MENU_ORDER_FILE}")
        return {"FINISHED"}


class DUCKX_OT_MenuOrderReset(Operator):
    bl_idname = "duckx_tools.menu_order_reset"
    bl_label = "Reset Menu Order"
    bl_description = "Clear custom DuckXMenu order and use each section's default"
    bl_options = {"INTERNAL"}

    def execute(self, context):
        registry.set_menu_order([])
        if not save_menu_order():
            self.report({"WARNING"}, f"Could not write {MENU_ORDER_FILE}")
            return {"CANCELLED"}
        self.report({"INFO"}, "DuckXMenu order reset to defaults")
        return {"FINISHED"}


_SPACE_SUFFIX = {
    "VIEW_3D": "3D",
    "IMAGE_EDITOR": "UV",
}


def _section_label(section) -> str:
    label = section["label"]
    suffix = _SPACE_SUFFIX.get(section.get("space"))
    return f"{label}  ({suffix})" if suffix else label


def _draw_zone_header(layout, text):
    row = layout.row()
    row.scale_y = 0.7
    row.active = False
    row.label(text=text)


def _header_info(context) -> str:
    return str(len(registry.list_menu_section_rows()))


def draw_menu_order(self, context, layout, properties):
    rows = registry.list_menu_section_rows()
    if not rows:
        layout.label(text="No menu items registered")
        return

    last_zone = None
    for index, (section, zone) in enumerate(rows):
        if zone != last_zone:
            _draw_zone_header(
                layout,
                "Custom order" if zone == "custom" else "Default (new)",
            )
            last_zone = zone

        row = layout.row(align=True)
        row.label(text=_section_label(section))

        up_row = row.row(align=True)
        up_row.enabled = index > 0
        up = up_row.operator(
            DUCKX_OT_MenuOrderMove.bl_idname,
            text="",
            icon="TRIA_UP",
        )
        up.section_id = section["id"]
        up.direction = "UP"

        down_row = row.row(align=True)
        down_row.enabled = index < len(rows) - 1
        down = down_row.operator(
            DUCKX_OT_MenuOrderMove.bl_idname,
            text="",
            icon="TRIA_DOWN",
        )
        down.section_id = section["id"]
        down.direction = "DOWN"

    layout.separator()
    _draw_zone_header(layout, "Fixed footer")
    row = layout.row(align=True)
    row.active = False
    row.label(text="Console", **icons("blender", "CONSOLE"))

    layout.separator()
    layout.operator(
        DUCKX_OT_MenuOrderReset.bl_idname,
        text="Reset Order",
        icon="LOOP_BACK",
    )


def register():
    load_menu_order()
    registry.register_panel_section(
        "Menu Order",
        draw_menu_order,
        tab="SETTING",
        expandable=True,
        order=35,
        header_info=_header_info,
    )


def unregister():
    registry.unregister_panel_section("Menu Order")
