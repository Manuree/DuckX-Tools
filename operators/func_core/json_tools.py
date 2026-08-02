"""Read/write JSON files next to the add-on root."""

import json
import os
from typing import Any, Dict, Optional


def get_addon_root() -> str:
    """Return the add-on package root (parent of ``operators/``)."""
    return os.path.dirname(os.path.dirname(os.path.dirname(__file__)))


def read_json(filename: str, default: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Load ``filename`` from the add-on root. Returns ``default`` (or ``{}``) on miss/error."""
    fallback = default if default is not None else {}
    path = os.path.join(get_addon_root(), filename)
    if not os.path.exists(path):
        return fallback
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else fallback
    except Exception:
        return fallback


def write_json(filename: str, data: Dict[str, Any]) -> bool:
    """Atomically write ``data`` to ``filename`` under the add-on root."""
    path = os.path.join(get_addon_root(), filename)
    tmp_path = path + ".tmp"
    try:
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=4)
        os.replace(tmp_path, path)
        return True
    except Exception:
        try:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
        except Exception:
            pass
        return False
