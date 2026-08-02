import bpy
from bpy.types import Scene, PropertyGroup
from bpy.props import EnumProperty, PointerProperty

from .core import auto_load

TAB_ITEMS = [
    ('MESH', "Mesh", "Tools for mesh", 'FACE_MAPS', 1),
    ('UV', "UV", "Tools for UV", 'UV', 2),
    ('NODES', "Nodes", "Tools for Nodes", 'NODETREE', 3),
    ('UTIL', "Utility", "Utility Tools", 'CONSOLE', 4),
    ('VIEW', "View", "Tools for view and display", 'WORKSPACE', 5),
    ('FILE_RENDER', "File and Render", "Tools for File and Render", 'OUTPUT', 6),
    ('SETTING', "Setting", "Addon setting", 'PREFERENCES', 7),
]


class Duckx_Properties(PropertyGroup):
    tabs_menu: EnumProperty(name="Tabs", items=TAB_ITEMS)


classes = [Duckx_Properties]


def register():
    # Merge in any `props = {...}` dicts contributed by modules under
    # operators/, so a plug-in can add a field to
    # context.scene.duckx_tools without editing this file.
    contributed = auto_load.get_contributed_props()
    if contributed:
        Duckx_Properties.__annotations__.update(contributed)

    for cls in classes:
        bpy.utils.register_class(cls)

    Scene.duckx_tools = PointerProperty(type=Duckx_Properties)


def unregister():
    del Scene.duckx_tools

    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
