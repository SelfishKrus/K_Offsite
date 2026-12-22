"""Blender preview icon manager loading official 64x64 Minecraft block & item icons."""

from __future__ import annotations

import bpy.utils.previews

from .asset_sync import ICONS_DIR, icon_path_for_block
from .mcpack import sanitize_slug

_PREVIEW_COLL: bpy.utils.previews.ImagePreviewCollection | None = None


def ensure_previews() -> bpy.utils.previews.ImagePreviewCollection:
    """Lazily initialize the ImagePreviewCollection and load all PNG icons in assets/icons/."""
    global _PREVIEW_COLL
    if _PREVIEW_COLL is None:
        _PREVIEW_COLL = bpy.utils.previews.new()
        if ICONS_DIR.is_dir():
            for png in sorted(ICONS_DIR.glob("*.png")):
                key = png.stem
                if key not in _PREVIEW_COLL:
                    _PREVIEW_COLL.load(key, str(png), "IMAGE")
    return _PREVIEW_COLL


def get_icon_id(block_id: str) -> int:
    """Return the Blender preview icon_id for a Bedrock block_id (loading dynamically if newly created)."""
    pcoll = ensure_previews()
    key = sanitize_slug(block_id)
    if key not in pcoll:
        png = icon_path_for_block(block_id)
        if png.is_file():
            pcoll.load(key, str(png), "IMAGE")
        else:
            return 0
    return int(pcoll[key].icon_id)


def reload_icons() -> None:
    """Clear and reload all icon previews (used after adding custom blocks)."""
    clear_icons()
    ensure_previews()


def clear_icons() -> None:
    """Release the preview collection cleanly on add-on unregister."""
    global _PREVIEW_COLL
    if _PREVIEW_COLL is not None:
        bpy.utils.previews.remove(_PREVIEW_COLL)
        _PREVIEW_COLL = None
