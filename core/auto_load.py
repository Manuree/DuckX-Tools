"""Generic plug-and-play discovery/registration engine.

Recursively imports every submodule under a target package (``operators``
by default) and auto-registers any Blender class it finds, in a
dependency-safe order (nested ``PropertyGroup``s referenced through
``PointerProperty``/``CollectionProperty`` are registered before the
classes that use them).

A feature file dropped into ``operators/`` may optionally define:

- ``props``: a ``dict[str, bpy.props.*]`` merged into the addon's root
  property group (see ``properties.py``), so it can add a field to
  ``context.scene.duckx_tools`` without touching ``properties.py``.
- ``register()`` / ``unregister()``: called after all classes are
  registered / before any class is unregistered. Use this for anything
  plain class-registration cannot express: attaching a PropertyGroup to
  a datablock, appending to an existing Blender menu, keymaps,
  handlers, contributing a sidebar panel section via
  ``core.registry``, etc.

No other file needs to know a new module under ``operators/`` exists.
"""

import bpy
import importlib
import pkgutil

_DEFAULT_PACKAGE = "operators"

_ALLOWED_BASES = (
    bpy.types.Operator,
    bpy.types.Panel,
    bpy.types.Menu,
    bpy.types.UIList,
    bpy.types.PropertyGroup,
    bpy.types.AddonPreferences,
    bpy.types.Header,
    bpy.types.GizmoGroup,
    bpy.types.Gizmo,
)

_modules = []
_ordered_classes = []
_contributed_props = {}
_initialized = False


def init(package_name: str = _DEFAULT_PACKAGE) -> None:
    """Discover every submodule/class under ``package_name`` (once)."""
    global _modules, _ordered_classes, _contributed_props, _initialized

    _modules = _iter_submodules(package_name)
    classes = _collect_classes(_modules)
    _ordered_classes = _order_classes_by_dependency(classes)
    _contributed_props = _collect_props(_modules)
    _initialized = True


def get_contributed_props() -> dict:
    """Merged ``props`` dicts contributed by every discovered module."""
    return dict(_contributed_props)


def register_classes() -> None:
    """Register every discovered Blender class (dependency-ordered).

    Call this *before* ``properties.register()`` so contributed
    ``CollectionProperty(type=SomeGroup)`` / ``PointerProperty(type=...)``
    entries can reference PropertyGroups defined under ``operators/``.
    """
    if not _initialized:
        init()

    for cls in _ordered_classes:
        bpy.utils.register_class(cls)


def register_modules() -> None:
    """Call each plug-in's ``register()`` (panel sections, keymaps, …).

    Requires ``register_classes()`` (and usually the shell / ``duckx_tools``)
    to have already run.
    """
    if not _initialized:
        init()

    for module in _modules:
        callback = getattr(module, "register", None)
        if callable(callback):
            try:
                callback()
            except Exception as e:
                print(f"[DuckX Tools] {module.__name__}.register() failed: {e}")


def unregister_modules() -> None:
    """Call each plug-in's ``unregister()`` while shell/classes still exist."""
    for module in reversed(_modules):
        callback = getattr(module, "unregister", None)
        if callable(callback):
            try:
                callback()
            except Exception as e:
                print(f"[DuckX Tools] {module.__name__}.unregister() failed: {e}")


def unregister_classes() -> None:
    """Unregister every discovered Blender class (reverse dependency order)."""
    for cls in reversed(_ordered_classes):
        try:
            bpy.utils.unregister_class(cls)
        except Exception as e:
            print(f"[DuckX Tools] failed to unregister {cls}: {e}")


def register() -> None:
    """Convenience: classes then module callbacks (standalone use)."""
    register_classes()
    register_modules()


def unregister() -> None:
    """Convenience: module callbacks then classes (standalone use)."""
    unregister_modules()
    unregister_classes()


def _iter_submodules(package_name):
    addon_package = __package__.rsplit(".", 1)[0]
    full_name = f"{addon_package}.{package_name}"

    try:
        package = importlib.import_module(full_name)
    except Exception as e:
        print(f"[DuckX Tools] could not import plug-in package '{full_name}': {e}")
        return []

    modules = [package]
    for _, modname, _ in pkgutil.walk_packages(package.__path__, prefix=package.__name__ + "."):
        try:
            modules.append(importlib.import_module(modname))
        except Exception as e:
            print(f"[DuckX Tools] skipped import of '{modname}': {e}")

    return modules


def _collect_classes(modules):
    classes = []
    for module in modules:
        for name in dir(module):
            if name.startswith("_"):
                continue
            obj = getattr(module, name)
            if not isinstance(obj, type):
                continue
            if obj.__module__ != module.__name__:
                continue  # skip classes merely imported/re-exported here
            if not issubclass(obj, _ALLOWED_BASES):
                continue
            classes.append(obj)
    return classes


def _collect_props(modules):
    merged = {}
    for module in modules:
        contributed = getattr(module, "props", None)
        if not isinstance(contributed, dict) or not contributed:
            continue
        for key in contributed:
            if key in merged:
                print(f"[DuckX Tools] duplicate contributed prop '{key}' from {module.__name__} overrides a previous definition")
        merged.update(contributed)
    return merged


def _extract_prop_dependency(annotation_value):
    """If ``annotation_value`` is a PointerProperty/CollectionProperty
    definition, return the class it points to, else ``None``.

    Supports both legacy ``('POINTER', {'type': X})`` tuples and Blender
    4+/5 ``_PropertyDeferred`` objects (``.keywords['type']``).
    """
    keywords = None
    if isinstance(annotation_value, tuple) and len(annotation_value) == 2 and isinstance(annotation_value[1], dict):
        keywords = annotation_value[1]
    else:
        keywords = getattr(annotation_value, "keywords", None)
        if not isinstance(keywords, dict):
            return None
    return keywords.get("type")


def _order_classes_by_dependency(classes):
    classes = list(dict.fromkeys(classes))  # de-dupe, keep discovery order
    class_set = set(classes)

    dependencies = {}
    for cls in classes:
        deps = set()
        for value in cls.__dict__.get("__annotations__", {}).values():
            dep_cls = _extract_prop_dependency(value)
            if dep_cls in class_set and dep_cls is not cls:
                deps.add(dep_cls)
        dependencies[cls] = deps

    ordered = []
    visited = set()
    visiting = set()

    def visit(cls):
        if cls in visited:
            return
        if cls in visiting:
            print(f"[DuckX Tools] circular property dependency detected involving {cls}, skipping ordering for it")
            return
        visiting.add(cls)
        for dep in dependencies[cls]:
            visit(dep)
        visiting.discard(cls)
        visited.add(cls)
        ordered.append(cls)

    for cls in classes:
        visit(cls)

    return ordered
