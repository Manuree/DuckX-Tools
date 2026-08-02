"""Central orchestrator for DuckX Tools.

This module is the single place that wires everything together, but it
never needs to know *what* features exist. Every feature file dropped
into ``operators/`` (operator, panel, property group, menu, ...) is
discovered and registered automatically by ``core.auto_load`` — adding
or removing a feature never requires touching this file.
"""

import bpy
from bpy.types import Panel, Menu

from . import icons as icons_pkg
from .icons import icons
from . import properties
from .core import auto_load, registry

# Discover every module under operators/ as soon as the addon loads, so
# contributed classes/props are known before register() runs.
auto_load.init()


class VIEW3D_PT_Duckx_MainPanel(Panel):
    bl_idname = "VIEW3D_PT_Duckx_Main_panel"
    bl_label = " Tools"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "🦆"
    bl_order = 0

    def draw_header(self, context):
        layout = self.layout
        row = layout.row(align=True)
        row.scale_x = 0.885
        row.label(text="", **icons("duckx", "logo_D"))
        row.label(text="", **icons("duckx", "logo_U"))
        row.label(text="", **icons("duckx", "logo_C"))
        row.label(text="", **icons("duckx", "logo_K"))
        row.label(text="", **icons("duckx", "logo_X"))

    def draw(self, context):
        scene = context.scene
        props = scene.duckx_tools
        active_object = context.active_object
        layout = self.layout

        for section in registry.iter_always_sections():
            registry.draw_section(self, context, layout, section, props)

        row = layout.row(align=True)
        row.alignment = "CENTER"
        row.prop(props, "tabs_menu", text="", expand=True)
        row.scale_x = 2

        for section in registry.iter_sections(props.tabs_menu):
            registry.draw_section(self, context, layout, section, props)


class DuckXMenu(Menu):
    bl_idname = "OBJECT_MT_duckx_tools"
    bl_label = "DuckX Tools"

    def draw(self, context):
        # Plug-ins contribute via registry.register_menu_section / footer.
        # Draw order: custom index → uncustomized → footers (e.g. Console).
        self.layout.operator_context = "INVOKE_REGION_WIN"
        for section in registry.iter_menu_sections():
            section["draw_func"](self, context)
        for draw_fn in registry.iter_menu_footers():
            draw_fn(self, context)


# Fixed core UI shell — not a plug-in, so it is registered explicitly here.
_shell_classes = (VIEW3D_PT_Duckx_MainPanel, DuckXMenu, registry.DUCKX_OT_ExpandPanel)


def register():
    icons_pkg.register()
    # PropertyGroups from operators/ must exist before Duckx_Properties is
    # registered, so contributed props can use CollectionProperty(type=...).
    auto_load.register_classes()
    properties.register()
    # Shell (incl. DuckXMenu) must exist before plug-in register() callbacks
    # run, so operators can safely register menu sections against it.
    for cls in _shell_classes:
        bpy.utils.register_class(cls)
    auto_load.register_modules()


def unregister():
    auto_load.unregister_modules()
    for cls in reversed(_shell_classes):
        bpy.utils.unregister_class(cls)

    # Duckx_Properties before the nested PropertyGroups it may reference.
    properties.unregister()
    auto_load.unregister_classes()
    icons_pkg.unregister()
    registry.reset()
