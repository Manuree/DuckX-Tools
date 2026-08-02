# dev_run.py — วางไว้ในโปรเจกต์ แล้วเรียกด้วย: blender.exe --python dev_run.py
import bpy, os, sys, traceback
from pathlib import Path

ADDON_DIR = Path(__file__).parent.resolve()   # โฟลเดอร์ addon (มี __init__.py)
MODULE_NAME = ADDON_DIR.name                   # "DuckX-Tools"

addons_root = Path(bpy.utils.user_resource("SCRIPTS", path="addons"))
addons_root.mkdir(parents=True, exist_ok=True)
link_path = addons_root / MODULE_NAME

if str(addons_root) not in sys.path:
    sys.path.append(str(addons_root))

if not link_path.exists():
    if sys.platform == "win32":
        import _winapi
        _winapi.CreateJunction(str(ADDON_DIR), str(link_path))
    else:
        os.symlink(str(ADDON_DIR), str(link_path), target_is_directory=True)
    print(f"[dev_run] linked {ADDON_DIR} -> {link_path}")

bpy.ops.preferences.addon_refresh()
try:
    bpy.ops.preferences.addon_enable(module=MODULE_NAME)
    print(f"[dev_run] '{MODULE_NAME}' enabled OK")
except Exception:
    print(f"[dev_run] '{MODULE_NAME}' FAILED to enable:")
    traceback.print_exc()

# --- Live reload ----------------------------------------------------------
# Touch .reload_trigger (e.g. via `.\dev.ps1 reload`) to trigger a full
# script reload in this already-running Blender, no restart needed.
RELOAD_FLAG = ADDON_DIR / ".reload_trigger"
_last_mtime = RELOAD_FLAG.stat().st_mtime if RELOAD_FLAG.exists() else 0.0

def _watch_reload():
    global _last_mtime
    try:
        if RELOAD_FLAG.exists():
            mtime = RELOAD_FLAG.stat().st_mtime
            if mtime != _last_mtime:
                _last_mtime = mtime
                print("[dev_run] reload triggered...")
                try:
                    bpy.ops.preferences.addon_disable(module=MODULE_NAME)
                except Exception:
                    traceback.print_exc()
                # bpy.ops.script.reload() does NOT re-import already-cached
                # submodules (ui.py, properties.py, icons.py, ...), so purge
                # them from sys.modules to force a fresh import from disk.
                for name in list(sys.modules):
                    if name == MODULE_NAME or name.startswith(MODULE_NAME + "."):
                        del sys.modules[name]
                bpy.ops.preferences.addon_refresh()
                try:
                    bpy.ops.preferences.addon_enable(module=MODULE_NAME)
                    print(f"[dev_run] '{MODULE_NAME}' reloaded OK")
                except Exception:
                    print(f"[dev_run] '{MODULE_NAME}' FAILED to reload:")
                    traceback.print_exc()
    except Exception:
        traceback.print_exc()
    return 1.0  # re-check every second

if not bpy.app.background:
    bpy.app.timers.register(_watch_reload, persistent=True)
    print(f"[dev_run] watching {RELOAD_FLAG} for reload triggers")
