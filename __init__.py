bl_info = {
        "name": "DuckX Tools",
        "description": "My awesome add-on.",
        "author": "Kanong Manuree",
        "version": (2, 0),
        "blender": (3, 5, 0),
        "location": "View3D",
        "warning": "", # used for warning icon and text in add-ons panel
        "wiki_url": "",
        "tracker_url": "",
        "support": "COMMUNITY",
        "category": "Object"
        }

from . import main


def register():
    main.register()

def unregister():
    main.unregister()

if __name__ == '__main__':
     register()
