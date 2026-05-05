import os
import bpy
import bpy.utils.previews as previews

# Prevent preview collection from being cleared on script reload
preview_collections = globals().get("preview_collections", {})

AVAILABLE_ICONS = set(bpy.types.UILayout.bl_rna.functions["prop"]
                      .parameters["icon"].enum_items.keys())

def bl_icons(icon_name: str):
    return icon_name if icon_name in AVAILABLE_ICONS else "CONSOLE"

def get_builtin_icon_id(icon_name):
    try:
        return bpy.types.UILayout.bl_rna.functions['prop'].parameters['icon'].enum_items[icon_name].value
    except:
        return 0

def iconLib(name="duckx_icon"):
    pcoll = preview_collections.get("main")
    if not pcoll:
        print(f"DuckX Tools: pcoll 'main' not found when requesting {name}")
        return get_builtin_icon_id('ERROR')
    if name not in pcoll:
        print(f"DuckX Tools: icon '{name}' not found in pcoll")
        return get_builtin_icon_id('ERROR')
        
    icon_id = pcoll[name].icon_id
    if icon_id == 0:
        print(f"DuckX Tools: icon '{name}' has icon_id 0 (failed to load texture)")
        return get_builtin_icon_id('ERROR')
        
    return icon_id

def register():
    # ถ้ามี "main" อยู่แล้ว ให้ลบตัวเก่าก่อน (กันรั่วเวลา re-register)
    old = preview_collections.get("main")
    if old:
        try:
            previews.remove(old)
        except Exception:
            pass
        preview_collections.pop("main", None)

    pcoll = previews.new()
    try:
        # ใช้ abspath ป้องกันปัญหา path ชี้ไปที่ __pycache__
        current_dir = os.path.abspath(os.path.dirname(__file__))
        icon_path = os.path.join(current_dir, "icons")
        if os.path.isdir(icon_path):
            for entry in os.scandir(icon_path):
                if entry.is_file() and entry.name.lower().endswith(".png"):
                    name = os.path.splitext(entry.name)[0]
                    pcoll.load(name, entry.path, 'IMAGE')

        preview_collections["main"] = pcoll

    except Exception as e:
        # ถ้ามีปัญหา ให้ remove ทิ้งทันที กัน memory leak
        previews.remove(pcoll)
        print(f"DuckX Tools Icon Load Error: {e}")

def unregister():
    # ถอดถอนทุก collection ที่เราสร้างไว้
    for key, pcoll in list(preview_collections.items()):
        try:
            previews.remove(pcoll)
        except Exception:
            pass
    preview_collections.clear()
