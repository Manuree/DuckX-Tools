"""Shared helper modules reused by feature files under ``operators/``.

Plain Python modules (no Blender classes) are imported by
``core.auto_load`` as it walks the ``operators`` package, but nothing
gets registered from them since they define no registrable classes —
they simply become normal importable modules.

Prefer explicit imports from the feature files that need them, e.g.::

    from .func_core import uv_tools
    uv_tools.rotate_selected_uv_island(90)

rather than wildcard-importing everything into this namespace.
"""
