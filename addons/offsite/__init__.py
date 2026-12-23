"""Offsite — Blender Extension for Minecraft Bedrock block construction & Realm Behavior Pack export."""

from __future__ import annotations


def register() -> None:
    import bpy
    from bpy.props import PointerProperty

    from . import glass_logic, icons, operators, rail_logic, scene_grid, ui

    icons.ensure_previews()
    for cls in ui.CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Object.offsite_block = PointerProperty(type=ui.OffsiteObjectProps)
    bpy.types.Scene.offsite = PointerProperty(type=ui.OffsiteSceneSettings)
    for cls in operators.CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.VIEW3D_MT_add.append(ui.draw_shift_a_menu)
    rail_logic.register_handlers()
    operators.register_keymaps()
    try:
        scene_grid.ensure_glass_backface_culling(getattr(bpy, "context", None))
    except Exception:
        pass
    try:
        glass_logic.upgrade_existing_scene_glass(getattr(bpy, "context", None))
    except Exception:
        pass


def unregister() -> None:
    import bpy

    from . import glass_logic, icons, operators, rail_logic, ui

    operators.unregister_keymaps()
    rail_logic.unregister_handlers()
    glass_logic.clear_glass_snapshot()
    try:
        bpy.types.VIEW3D_MT_add.remove(ui.draw_shift_a_menu)
    except ValueError:
        pass
    for cls in reversed(operators.CLASSES):
        bpy.utils.unregister_class(cls)
    if hasattr(bpy.types.Scene, "offsite"):
        del bpy.types.Scene.offsite
    if hasattr(bpy.types.Object, "offsite_block"):
        del bpy.types.Object.offsite_block
    for cls in reversed(ui.CLASSES):
        bpy.utils.unregister_class(cls)
    icons.clear_icons()
