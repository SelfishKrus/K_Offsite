"""Curated Minecraft Bedrock 1.21+ block catalog, state schemas, and Blender transform helpers."""

from __future__ import annotations

import math
from dataclasses import dataclass

from .nbt_le import TagByte, TagCompound, TagInt, TagString

CATEGORIES: list[tuple[str, str, str]] = [
    ("ALL", "All", "Show all built-in blocks"),
    ("STONE", "Stone & Masonry", "Stone, brick, deepslate, and quartz blocks"),
    ("WOOD", "Wood & Pillars", "Planks, logs, and pillar blocks"),
    ("STAIRS", "Stairs", "Directional stair blocks"),
    ("SLABS", "Slabs", "Top and bottom half-slab blocks"),
    ("GLASS_LIGHT", "Glass & Light", "Glass, panes, lanterns, and light blocks"),
    ("COLOR", "Concrete & Wool", "Colored concrete, terracotta, and wool"),
    ("DECOR", "Nature & Decor", "Terrain, leaves, fences, metals, and decor"),
]

FACING_ITEMS: list[tuple[str, str, str]] = [
    ("0", "North (+Y / -Z)", "Face North (Blender +Y, Minecraft -Z)"),
    ("1", "East (+X)", "Face East (Blender +X, Minecraft +X)"),
    ("2", "South (-Y / +Z)", "Face South (Blender -Y, Minecraft +Z)"),
    ("3", "West (-X)", "Face West (Blender -X, Minecraft -X)"),
]

HALF_ITEMS: list[tuple[str, str, str]] = [
    ("0", "Bottom", "Lower half / upright stair / standing lantern"),
    ("1", "Top", "Upper half / upside-down stair / hanging lantern"),
]

PILLAR_AXIS_ITEMS: list[tuple[str, str, str]] = [
    ("0", "Y (Vertical)", "Vertical pillar (Minecraft Y / Blender Z)"),
    ("1", "X (East-West)", "Horizontal East-West pillar (Minecraft X / Blender X)"),
    ("2", "Z (North-South)", "Horizontal North-South pillar (Minecraft Z / Blender Y)"),
]

SHAPE_ITEMS: list[tuple[str, str, str]] = [
    ("CUBE", "Full Cube", "Standard 1x1x1 block"),
    ("STAIR", "Stair", "Directional stair block"),
    ("SLAB", "Slab", "Half-height slab"),
    ("PILLAR", "Pillar / Log", "Axis-aligned pillar or log"),
    ("GLASS", "Glass Cube", "Translucent full block"),
    ("PANE", "Thin Pane", "Thin glass pane panel"),
    ("FENCE", "Fence / Wall Post", "Vertical post geometry"),
    ("LANTERN", "Lantern", "Standing or hanging lantern"),
    ("TORCH", "Torch", "Floor torch"),
]

STATE_SCHEMA_ITEMS: list[tuple[str, str, str]] = [
    ("NONE", "None (Simple Block)", "No block states"),
    ("STAIR", "Stair (weirdo_direction + upside_down_bit)", "Bedrock stair orientation"),
    ("SLAB", "Slab (minecraft:vertical_half)", "Bedrock bottom/top slab"),
    ("PILLAR", "Pillar (pillar_axis)", "Bedrock x/y/z pillar axis"),
    ("CARDINAL", "Cardinal (minecraft:cardinal_direction)", "Bedrock north/east/south/west facing"),
    ("LANTERN", "Lantern (hanging)", "Bedrock standing/hanging lantern"),
    ("TORCH", "Torch (torch_facing_direction=top)", "Bedrock floor torch"),
    ("LEAVES", "Leaves (persistent_bit=1)", "Non-decaying player-placed leaves"),
]


@dataclass(frozen=True)
class BlockDef:
    block_id: str
    label: str
    category: str
    shape: str
    state_schema: str
    color: tuple[float, float, float, float]
    accent_color: tuple[float, float, float, float] | None = None
    emission: float = 0.0


CATALOG: list[BlockDef] = [
    # --- Stone & Masonry ---
    BlockDef("minecraft:stone", "Stone", "STONE", "CUBE", "NONE", (0.49, 0.49, 0.49, 1.0)),
    BlockDef("minecraft:cobblestone", "Cobblestone", "STONE", "CUBE", "NONE", (0.45, 0.45, 0.45, 1.0)),
    BlockDef("minecraft:mossy_cobblestone", "Mossy Cobblestone", "STONE", "CUBE", "NONE", (0.41, 0.48, 0.36, 1.0)),
    BlockDef("minecraft:smooth_stone", "Smooth Stone", "STONE", "CUBE", "NONE", (0.62, 0.62, 0.62, 1.0)),
    BlockDef("minecraft:stone_bricks", "Stone Bricks", "STONE", "CUBE", "NONE", (0.48, 0.48, 0.48, 1.0)),
    BlockDef("minecraft:mossy_stone_bricks", "Mossy Stone Bricks", "STONE", "CUBE", "NONE", (0.44, 0.49, 0.40, 1.0)),
    BlockDef("minecraft:cracked_stone_bricks", "Cracked Stone Bricks", "STONE", "CUBE", "NONE", (0.45, 0.45, 0.46, 1.0)),
    BlockDef("minecraft:chiseled_stone_bricks", "Chiseled Stone Bricks", "STONE", "CUBE", "NONE", (0.46, 0.46, 0.47, 1.0)),
    BlockDef("minecraft:deepslate_bricks", "Deepslate Bricks", "STONE", "CUBE", "NONE", (0.27, 0.27, 0.29, 1.0)),
    BlockDef("minecraft:deepslate_tiles", "Deepslate Tiles", "STONE", "CUBE", "NONE", (0.22, 0.22, 0.24, 1.0)),
    BlockDef("minecraft:polished_deepslate", "Polished Deepslate", "STONE", "CUBE", "NONE", (0.29, 0.29, 0.31, 1.0)),
    BlockDef("minecraft:brick_block", "Bricks", "STONE", "CUBE", "NONE", (0.59, 0.35, 0.29, 1.0)),
    BlockDef("minecraft:sandstone", "Sandstone", "STONE", "CUBE", "NONE", (0.85, 0.80, 0.62, 1.0)),
    BlockDef("minecraft:quartz_block", "Quartz Block", "STONE", "CUBE", "NONE", (0.93, 0.91, 0.87, 1.0)),
    BlockDef("minecraft:calcite", "Calcite", "STONE", "CUBE", "NONE", (0.88, 0.88, 0.86, 1.0)),
    BlockDef("minecraft:tuff_bricks", "Tuff Bricks", "STONE", "CUBE", "NONE", (0.39, 0.40, 0.37, 1.0)),
    # --- Wood & Pillars ---
    BlockDef("minecraft:oak_planks", "Oak Planks", "WOOD", "CUBE", "NONE", (0.64, 0.51, 0.31, 1.0)),
    BlockDef("minecraft:spruce_planks", "Spruce Planks", "WOOD", "CUBE", "NONE", (0.45, 0.33, 0.19, 1.0)),
    BlockDef("minecraft:birch_planks", "Birch Planks", "WOOD", "CUBE", "NONE", (0.76, 0.69, 0.47, 1.0)),
    BlockDef("minecraft:dark_oak_planks", "Dark Oak Planks", "WOOD", "CUBE", "NONE", (0.26, 0.17, 0.08, 1.0)),
    BlockDef("minecraft:cherry_planks", "Cherry Planks", "WOOD", "CUBE", "NONE", (0.88, 0.69, 0.67, 1.0)),
    BlockDef("minecraft:bamboo_planks", "Bamboo Planks", "WOOD", "CUBE", "NONE", (0.76, 0.67, 0.31, 1.0)),
    BlockDef("minecraft:oak_log", "Oak Log", "WOOD", "PILLAR", "PILLAR", (0.42, 0.33, 0.20, 1.0), (0.67, 0.54, 0.34, 1.0)),
    BlockDef("minecraft:spruce_log", "Spruce Log", "WOOD", "PILLAR", "PILLAR", (0.23, 0.15, 0.07, 1.0), (0.47, 0.35, 0.21, 1.0)),
    BlockDef("minecraft:dark_oak_log", "Dark Oak Log", "WOOD", "PILLAR", "PILLAR", (0.24, 0.18, 0.10, 1.0), (0.33, 0.23, 0.13, 1.0)),
    BlockDef("minecraft:stripped_oak_log", "Stripped Oak Log", "WOOD", "PILLAR", "PILLAR", (0.69, 0.56, 0.34, 1.0), (0.62, 0.49, 0.29, 1.0)),
    BlockDef("minecraft:stripped_spruce_log", "Stripped Spruce Log", "WOOD", "PILLAR", "PILLAR", (0.45, 0.35, 0.20, 1.0), (0.40, 0.30, 0.17, 1.0)),
    BlockDef("minecraft:quartz_pillar", "Quartz Pillar", "WOOD", "PILLAR", "PILLAR", (0.92, 0.90, 0.86, 1.0), (0.86, 0.84, 0.79, 1.0)),
    # --- Stairs ---
    BlockDef("minecraft:oak_stairs", "Oak Stairs", "STAIRS", "STAIR", "STAIR", (0.64, 0.51, 0.31, 1.0)),
    BlockDef("minecraft:spruce_stairs", "Spruce Stairs", "STAIRS", "STAIR", "STAIR", (0.45, 0.33, 0.19, 1.0)),
    BlockDef("minecraft:dark_oak_stairs", "Dark Oak Stairs", "STAIRS", "STAIR", "STAIR", (0.26, 0.17, 0.08, 1.0)),
    BlockDef("minecraft:stone_brick_stairs", "Stone Brick Stairs", "STAIRS", "STAIR", "STAIR", (0.48, 0.48, 0.48, 1.0)),
    BlockDef("minecraft:deepslate_tile_stairs", "Deepslate Tile Stairs", "STAIRS", "STAIR", "STAIR", (0.22, 0.22, 0.24, 1.0)),
    BlockDef("minecraft:brick_stairs", "Brick Stairs", "STAIRS", "STAIR", "STAIR", (0.59, 0.35, 0.29, 1.0)),
    BlockDef("minecraft:quartz_stairs", "Quartz Stairs", "STAIRS", "STAIR", "STAIR", (0.93, 0.91, 0.87, 1.0)),
    BlockDef("minecraft:sandstone_stairs", "Sandstone Stairs", "STAIRS", "STAIR", "STAIR", (0.85, 0.80, 0.62, 1.0)),
    # --- Slabs ---
    BlockDef("minecraft:oak_slab", "Oak Slab", "SLABS", "SLAB", "SLAB", (0.64, 0.51, 0.31, 1.0)),
    BlockDef("minecraft:spruce_slab", "Spruce Slab", "SLABS", "SLAB", "SLAB", (0.45, 0.33, 0.19, 1.0)),
    BlockDef("minecraft:dark_oak_slab", "Dark Oak Slab", "SLABS", "SLAB", "SLAB", (0.26, 0.17, 0.08, 1.0)),
    BlockDef("minecraft:stone_brick_slab", "Stone Brick Slab", "SLABS", "SLAB", "SLAB", (0.48, 0.48, 0.48, 1.0)),
    BlockDef("minecraft:cobblestone_slab", "Cobblestone Slab", "SLABS", "SLAB", "SLAB", (0.45, 0.45, 0.45, 1.0)),
    BlockDef("minecraft:smooth_stone_slab", "Smooth Stone Slab", "SLABS", "SLAB", "SLAB", (0.62, 0.62, 0.62, 1.0)),
    BlockDef("minecraft:deepslate_tile_slab", "Deepslate Tile Slab", "SLABS", "SLAB", "SLAB", (0.22, 0.22, 0.24, 1.0)),
    BlockDef("minecraft:quartz_slab", "Quartz Slab", "SLABS", "SLAB", "SLAB", (0.93, 0.91, 0.87, 1.0)),
    # --- Glass & Lighting ---
    BlockDef("minecraft:glass", "Glass", "GLASS_LIGHT", "GLASS", "NONE", (0.76, 0.90, 0.96, 0.35)),
    BlockDef("minecraft:tinted_glass", "Tinted Glass", "GLASS_LIGHT", "GLASS", "NONE", (0.20, 0.18, 0.24, 0.55)),
    BlockDef("minecraft:white_stained_glass", "White Stained Glass", "GLASS_LIGHT", "GLASS", "NONE", (0.95, 0.95, 0.96, 0.45)),
    BlockDef("minecraft:glass_pane", "Glass Pane", "GLASS_LIGHT", "PANE", "NONE", (0.76, 0.90, 0.96, 0.40)),
    BlockDef("minecraft:sea_lantern", "Sea Lantern", "GLASS_LIGHT", "CUBE", "NONE", (0.70, 0.88, 0.86, 1.0), emission=2.0),
    BlockDef("minecraft:glowstone", "Glowstone", "GLASS_LIGHT", "CUBE", "NONE", (0.91, 0.77, 0.42, 1.0), emission=2.0),
    BlockDef("minecraft:shroomlight", "Shroomlight", "GLASS_LIGHT", "CUBE", "NONE", (0.95, 0.60, 0.28, 1.0), emission=1.8),
    BlockDef("minecraft:ochre_froglight", "Ochre Froglight", "GLASS_LIGHT", "CUBE", "NONE", (0.97, 0.92, 0.72, 1.0), emission=2.0),
    BlockDef("minecraft:lantern", "Lantern", "GLASS_LIGHT", "LANTERN", "LANTERN", (0.24, 0.25, 0.29, 1.0), (0.98, 0.76, 0.32, 1.0), emission=2.5),
    BlockDef("minecraft:soul_lantern", "Soul Lantern", "GLASS_LIGHT", "LANTERN", "LANTERN", (0.22, 0.24, 0.28, 1.0), (0.34, 0.87, 0.93, 1.0), emission=2.5),
    BlockDef("minecraft:torch", "Torch", "GLASS_LIGHT", "TORCH", "TORCH", (0.48, 0.36, 0.21, 1.0), (1.0, 0.78, 0.25, 1.0), emission=3.0),
    # --- Concrete & Wool ---
    BlockDef("minecraft:white_concrete", "White Concrete", "COLOR", "CUBE", "NONE", (0.81, 0.83, 0.84, 1.0)),
    BlockDef("minecraft:light_gray_concrete", "Light Gray Concrete", "COLOR", "CUBE", "NONE", (0.49, 0.49, 0.46, 1.0)),
    BlockDef("minecraft:gray_concrete", "Gray Concrete", "COLOR", "CUBE", "NONE", (0.21, 0.23, 0.24, 1.0)),
    BlockDef("minecraft:black_concrete", "Black Concrete", "COLOR", "CUBE", "NONE", (0.04, 0.05, 0.06, 1.0)),
    BlockDef("minecraft:red_concrete", "Red Concrete", "COLOR", "CUBE", "NONE", (0.56, 0.13, 0.13, 1.0)),
    BlockDef("minecraft:orange_concrete", "Orange Concrete", "COLOR", "CUBE", "NONE", (0.88, 0.38, 0.01, 1.0)),
    BlockDef("minecraft:yellow_concrete", "Yellow Concrete", "COLOR", "CUBE", "NONE", (0.94, 0.69, 0.08, 1.0)),
    BlockDef("minecraft:lime_concrete", "Lime Concrete", "COLOR", "CUBE", "NONE", (0.37, 0.66, 0.09, 1.0)),
    BlockDef("minecraft:cyan_concrete", "Cyan Concrete", "COLOR", "CUBE", "NONE", (0.08, 0.47, 0.53, 1.0)),
    BlockDef("minecraft:blue_concrete", "Blue Concrete", "COLOR", "CUBE", "NONE", (0.17, 0.18, 0.56, 1.0)),
    BlockDef("minecraft:white_terracotta", "White Terracotta", "COLOR", "CUBE", "NONE", (0.82, 0.69, 0.63, 1.0)),
    BlockDef("minecraft:white_wool", "White Wool", "COLOR", "CUBE", "NONE", (0.91, 0.92, 0.92, 1.0)),
    BlockDef("minecraft:red_wool", "Red Wool", "COLOR", "CUBE", "NONE", (0.63, 0.15, 0.13, 1.0)),
    BlockDef("minecraft:blue_wool", "Blue Wool", "COLOR", "CUBE", "NONE", (0.21, 0.22, 0.62, 1.0)),
    # --- Nature & Decor ---
    BlockDef("minecraft:grass_block", "Grass Block", "DECOR", "CUBE", "NONE", (0.52, 0.37, 0.25, 1.0), (0.36, 0.62, 0.22, 1.0)),
    BlockDef("minecraft:dirt", "Dirt", "DECOR", "CUBE", "NONE", (0.52, 0.37, 0.25, 1.0)),
    BlockDef("minecraft:oak_leaves", "Oak Leaves", "DECOR", "CUBE", "LEAVES", (0.27, 0.50, 0.17, 1.0)),
    BlockDef("minecraft:azalea_leaves", "Azalea Leaves", "DECOR", "CUBE", "LEAVES", (0.34, 0.54, 0.22, 1.0)),
    BlockDef("minecraft:oak_fence", "Oak Fence", "DECOR", "FENCE", "NONE", (0.64, 0.51, 0.31, 1.0)),
    BlockDef("minecraft:cobblestone_wall", "Cobblestone Wall", "DECOR", "FENCE", "NONE", (0.45, 0.45, 0.45, 1.0)),
    BlockDef("minecraft:bookshelf", "Bookshelf", "DECOR", "CUBE", "NONE", (0.48, 0.34, 0.20, 1.0), (0.64, 0.51, 0.31, 1.0)),
    BlockDef("minecraft:iron_block", "Iron Block", "DECOR", "CUBE", "NONE", (0.85, 0.85, 0.86, 1.0)),
    BlockDef("minecraft:gold_block", "Gold Block", "DECOR", "CUBE", "NONE", (0.96, 0.81, 0.23, 1.0)),
    BlockDef("minecraft:copper_block", "Copper Block", "DECOR", "CUBE", "NONE", (0.75, 0.42, 0.30, 1.0)),
    BlockDef("minecraft:carved_pumpkin", "Carved Pumpkin", "DECOR", "CUBE", "CARDINAL", (0.79, 0.45, 0.09, 1.0), (0.28, 0.14, 0.03, 1.0)),
]

BLOCKS_BY_ID: dict[str, int] = {block.block_id: idx for idx, block in enumerate(CATALOG)}

_STAIR_WEIRDO_DIRECTION = {
    0: 3,  # North (+Y in Blender, -Z in MC)
    1: 0,  # East  (+X in Blender, +X in MC)
    2: 2,  # South (-Y in Blender, +Z in MC)
    3: 1,  # West  (-X in Blender, -X in MC)
}

_CARDINAL_NAMES = {
    0: "north",
    1: "east",
    2: "south",
    3: "west",
}

_PILLAR_AXES = {
    0: "y",
    1: "x",
    2: "z",
}

_YAW_RADIANS = {
    0: 0.0,
    1: -math.pi * 0.5,
    2: math.pi,
    3: math.pi * 0.5,
}


def build_bedrock_states(
    state_schema: str,
    facing: int = 0,
    vertical_half: int = 0,
    pillar_axis: int = 0,
) -> TagCompound:
    """Build the exact Bedrock 1.21+ NBT block state compound for a block schema."""
    facing_norm = int(facing) % 4
    half_norm = 1 if int(vertical_half) else 0
    axis_norm = int(pillar_axis) % 3

    if state_schema == "NONE":
        return TagCompound({})
    if state_schema == "STAIR":
        return TagCompound(
            {
                "upside_down_bit": TagByte(half_norm),
                "weirdo_direction": TagInt(_STAIR_WEIRDO_DIRECTION[facing_norm]),
            }
        )
    if state_schema == "SLAB":
        return TagCompound(
            {
                "minecraft:vertical_half": TagString("top" if half_norm else "bottom"),
            }
        )
    if state_schema == "PILLAR":
        return TagCompound(
            {
                "pillar_axis": TagString(_PILLAR_AXES[axis_norm]),
            }
        )
    if state_schema == "CARDINAL":
        return TagCompound(
            {
                "minecraft:cardinal_direction": TagString(_CARDINAL_NAMES[facing_norm]),
            }
        )
    if state_schema == "LANTERN":
        return TagCompound(
            {
                "hanging": TagByte(half_norm),
            }
        )
    if state_schema == "TORCH":
        return TagCompound(
            {
                "torch_facing_direction": TagString("top"),
            }
        )
    if state_schema == "LEAVES":
        return TagCompound(
            {
                "persistent_bit": TagByte(1),
                "update_bit": TagByte(0),
            }
        )
    raise ValueError(f"Unsupported Bedrock block state schema: {state_schema!r}")


def compute_instance_euler(
    shape: str,
    facing: int = 0,
    vertical_half: int = 0,
    pillar_axis: int = 0,
) -> tuple[float, float, float]:
    """Compute Blender XYZ Euler radians matching Bedrock block orientation inside [-0.5, 0.5]^3."""
    facing_norm = int(facing) % 4
    half_norm = 1 if int(vertical_half) else 0
    axis_norm = int(pillar_axis) % 3
    yaw = _YAW_RADIANS[facing_norm]

    if shape == "STAIR":
        ry = math.pi if half_norm else 0.0
        return (0.0, ry, yaw)
    if shape == "SLAB":
        ry = math.pi if half_norm else 0.0
        return (0.0, ry, 0.0)
    if shape == "PILLAR":
        if axis_norm == 1:  # Minecraft X (East-West) -> Blender X
            return (0.0, math.pi * 0.5, 0.0)
        if axis_norm == 2:  # Minecraft Z (North-South) -> Blender Y
            return (-math.pi * 0.5, 0.0, 0.0)
        return (0.0, 0.0, 0.0)
    if shape in ("PANE", "CUBE"):
        return (0.0, 0.0, yaw if shape == "PANE" else 0.0)
    if shape == "LANTERN":
        return (0.0, math.pi if half_norm else 0.0, 0.0)
    return (0.0, 0.0, 0.0)


def nearest_catalog_block(rgba: tuple[float, float, float, float]) -> int:
    """Find the closest opaque full-cube catalog block index by RGB distance."""
    r, g, b = float(rgba[0]), float(rgba[1]), float(rgba[2])
    best_idx = 0
    best_dist = float("inf")
    for idx, block in enumerate(CATALOG):
        if block.shape != "CUBE" or block.emission > 0.0:
            continue
        br, bg, bb = block.color[0], block.color[1], block.color[2]
        dist = (r - br) ** 2 + (g - bg) ** 2 + (b - bb) ** 2
        if dist < best_dist:
            best_dist = dist
            best_idx = idx
    return best_idx
