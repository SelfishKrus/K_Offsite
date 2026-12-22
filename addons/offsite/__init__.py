"""Offsite — Blender Extension for Minecraft Bedrock block construction & Realm Behavior Pack export."""

from __future__ import annotations


def register() -> None:
    import bpy
    from bpy.props import PointerProperty

    from . import operators, ui

    for cls in ui.CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Scene.offsite = PointerProperty(type=ui.OffsiteSceneSettings)
    for cls in operators.CLASSES:
        bpy.utils.register_class(cls)


def unregister() -> None:
    import bpy

    from . import operators, ui

    for cls in reversed(operators.CLASSES):
        bpy.utils.unregister_class(cls)
    if hasattr(bpy.types.Scene, "offsite"):
        del bpy.types.Scene.offsite
    for cls in reversed(ui.CLASSES):
        bpy.utils.unregister_class(cls)
