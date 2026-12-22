"""Curated Minecraft Bedrock 1.21+ block catalog, official texture maps, and state schemas."""

from __future__ import annotations

import math
from dataclasses import dataclass

from .nbt_le import TagByte, TagCompound, TagInt, TagString

# (id, label, description, blender_icon)
CATEGORIES: list[tuple[str, str, str, str, int]] = [
    ("ALL", "All", "Show all blocks", "MESH_GRID", 0),
    ("STONE", "Stone", "Stone, brick, deepslate, and quartz", "MESH_CUBE", 1),
    ("WOOD", "Wood", "Planks, logs, and pillars", "OUTLINER_OB_CURVES", 2),
    ("STAIRS", "Stairs", "Directional stair blocks", "MOD_ARRAY", 3),
    ("SLABS", "Slabs", "Half-height slab blocks", "MESH_PLANE", 4),
    ("GLASS_LIGHT", "Light", "Glass, panes, lanterns, and lights", "LIGHT_SUN", 5),
    ("COLOR", "Color", "Concrete, terracotta, and wool", "COLOR", 6),
    ("DECOR", "Decor", "Nature, leaves, fences, metals, and decor", "ASSET_MANAGER", 7),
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
class FaceTextures:
    """Official Bedrock resource_pack texture keys for each face of a block."""

    top: str
    bottom: str
    north: str
    south: str
    east: str
    west: str
    item_icon: str | None = None

    @classmethod
    def uniform(cls, tex: str, item_icon: str | None = None) -> "FaceTextures":
        return cls(tex, tex, tex, tex, tex, tex, item_icon=item_icon)

    @classmethod
    def column(cls, top_bottom: str, side: str, item_icon: str | None = None) -> "FaceTextures":
        return cls(top_bottom, top_bottom, side, side, side, side, item_icon=item_icon)

    @classmethod
    def top_bottom_side(cls, top: str, bottom: str, side: str) -> "FaceTextures":
        return cls(top, bottom, side, side, side, side)

    def unique_keys(self) -> set[str]:
        keys = {self.top, self.bottom, self.north, self.south, self.east, self.west}
        if self.item_icon:
            keys.add(self.item_icon)
        return keys


# Maps canonical texture key -> Mojang/bedrock-samples resource_pack relative path (without extension)
OFFICIAL_TEXTURE_PATHS: dict[str, str] = {
    "azalea_leaves": "textures/blocks/azalea_leaves",
    "bamboo_planks": "textures/blocks/bamboo_planks",
    "bookshelf": "textures/blocks/bookshelf",
    "brick": "textures/blocks/brick",
    "calcite": "textures/blocks/calcite",
    "cherry_planks": "textures/blocks/cherry_planks",
    "cobblestone": "textures/blocks/cobblestone",
    "cobblestone_mossy": "textures/blocks/cobblestone_mossy",
    "concrete_black": "textures/blocks/concrete_black",
    "concrete_blue": "textures/blocks/concrete_blue",
    "concrete_cyan": "textures/blocks/concrete_cyan",
    "concrete_gray": "textures/blocks/concrete_gray",
    "concrete_lime": "textures/blocks/concrete_lime",
    "concrete_orange": "textures/blocks/concrete_orange",
    "concrete_red": "textures/blocks/concrete_red",
    "concrete_silver": "textures/blocks/concrete_silver",
    "concrete_white": "textures/blocks/concrete_white",
    "concrete_yellow": "textures/blocks/concrete_yellow",
    "copper_block": "textures/blocks/copper_block",
    "deepslate_bricks": "textures/blocks/deepslate/deepslate_bricks",
    "deepslate_tiles": "textures/blocks/deepslate/deepslate_tiles",
    "polished_deepslate": "textures/blocks/deepslate/polished_deepslate",
    "dirt": "textures/blocks/dirt",
    "glass": "textures/blocks/glass",
    "glass_pane_top": "textures/blocks/glass_pane_top",
    "glass_white": "textures/blocks/glass_white",
    "glowstone": "textures/blocks/glowstone",
    "gold_block": "textures/blocks/gold_block",
    "grass_carried": "textures/blocks/grass_carried",
    "grass_side_carried": "textures/blocks/grass_side_carried",
    "hardened_clay_stained_white": "textures/blocks/hardened_clay_stained_white",
    "iron_block": "textures/blocks/iron_block",
    "lantern": "textures/blocks/lantern",
    "item_lantern": "textures/items/lantern",
    "leaves_oak_carried": "textures/blocks/leaves_oak_carried",
    "log_big_oak": "textures/blocks/log_big_oak",
    "log_big_oak_top": "textures/blocks/log_big_oak_top",
    "log_oak": "textures/blocks/log_oak",
    "log_oak_top": "textures/blocks/log_oak_top",
    "log_spruce": "textures/blocks/log_spruce",
    "log_spruce_top": "textures/blocks/log_spruce_top",
    "ochre_froglight_side": "textures/blocks/ochre_froglight_side",
    "ochre_froglight_top": "textures/blocks/ochre_froglight_top",
    "planks_big_oak": "textures/blocks/planks_big_oak",
    "planks_birch": "textures/blocks/planks_birch",
    "planks_oak": "textures/blocks/planks_oak",
    "planks_spruce": "textures/blocks/planks_spruce",
    "pumpkin_face_off": "textures/blocks/pumpkin_face_off",
    "pumpkin_side": "textures/blocks/pumpkin_side",
    "pumpkin_top": "textures/blocks/pumpkin_top",
    "quartz_block_lines": "textures/blocks/quartz_block_lines",
    "quartz_block_lines_top": "textures/blocks/quartz_block_lines_top",
    "quartz_block_side": "textures/blocks/quartz_block_side",
    "quartz_block_top": "textures/blocks/quartz_block_top",
    "sandstone_bottom": "textures/blocks/sandstone_bottom",
    "sandstone_normal": "textures/blocks/sandstone_normal",
    "sandstone_top": "textures/blocks/sandstone_top",
    "sea_lantern": "textures/blocks/sea_lantern",
    "shroomlight": "textures/blocks/shroomlight",
    "soul_lantern": "textures/blocks/soul_lantern",
    "item_soul_lantern": "textures/items/soul_lantern",
    "stone": "textures/blocks/stone",
    "stone_slab_side": "textures/blocks/stone_slab_side",
    "stone_slab_top": "textures/blocks/stone_slab_top",
    "stonebrick": "textures/blocks/stonebrick",
    "stonebrick_carved": "textures/blocks/stonebrick_carved",
    "stonebrick_cracked": "textures/blocks/stonebrick_cracked",
    "stonebrick_mossy": "textures/blocks/stonebrick_mossy",
    "stripped_oak_log": "textures/blocks/stripped_oak_log",
    "stripped_oak_log_top": "textures/blocks/stripped_oak_log_top",
    "stripped_spruce_log": "textures/blocks/stripped_spruce_log",
    "stripped_spruce_log_top": "textures/blocks/stripped_spruce_log_top",
    "tinted_glass": "textures/blocks/tinted_glass",
    "torch_on": "textures/blocks/torch_on",
    "tuff_bricks": "textures/blocks/tuff_bricks",
    "wool_colored_blue": "textures/blocks/wool_colored_blue",
    "wool_colored_red": "textures/blocks/wool_colored_red",
    "wool_colored_white": "textures/blocks/wool_colored_white",
}


@dataclass(frozen=True)
class BlockDef:
    block_id: str
    label: str
    category: str
    shape: str
    state_schema: str
    color: tuple[float, float, float, float]
    textures: FaceTextures
    emission: float = 0.0
    alpha_mode: str = "OPAQUE"  # OPAQUE, CUTOUT, BLEND


_U = FaceTextures.uniform
_COL = FaceTextures.column
_TBS = FaceTextures.top_bottom_side

CATALOG: list[BlockDef] = [
    # --- Stone & Masonry ---
    BlockDef("minecraft:stone", "Stone", "STONE", "CUBE", "NONE", (0.49, 0.49, 0.49, 1.0), _U("stone")),
    BlockDef("minecraft:cobblestone", "Cobblestone", "STONE", "CUBE", "NONE", (0.45, 0.45, 0.45, 1.0), _U("cobblestone")),
    BlockDef("minecraft:mossy_cobblestone", "Mossy Cobblestone", "STONE", "CUBE", "NONE", (0.41, 0.48, 0.36, 1.0), _U("cobblestone_mossy")),
    BlockDef("minecraft:smooth_stone", "Smooth Stone", "STONE", "CUBE", "NONE", (0.62, 0.62, 0.62, 1.0), _U("stone_slab_top")),
    BlockDef("minecraft:stone_bricks", "Stone Bricks", "STONE", "CUBE", "NONE", (0.48, 0.48, 0.48, 1.0), _U("stonebrick")),
    BlockDef("minecraft:mossy_stone_bricks", "Mossy Stone Bricks", "STONE", "CUBE", "NONE", (0.44, 0.49, 0.40, 1.0), _U("stonebrick_mossy")),
    BlockDef("minecraft:cracked_stone_bricks", "Cracked Stone Bricks", "STONE", "CUBE", "NONE", (0.45, 0.45, 0.46, 1.0), _U("stonebrick_cracked")),
    BlockDef("minecraft:chiseled_stone_bricks", "Chiseled Stone Bricks", "STONE", "CUBE", "NONE", (0.46, 0.46, 0.47, 1.0), _U("stonebrick_carved")),
    BlockDef("minecraft:deepslate_bricks", "Deepslate Bricks", "STONE", "CUBE", "NONE", (0.27, 0.27, 0.29, 1.0), _U("deepslate_bricks")),
    BlockDef("minecraft:deepslate_tiles", "Deepslate Tiles", "STONE", "CUBE", "NONE", (0.22, 0.22, 0.24, 1.0), _U("deepslate_tiles")),
    BlockDef("minecraft:polished_deepslate", "Polished Deepslate", "STONE", "CUBE", "NONE", (0.29, 0.29, 0.31, 1.0), _U("polished_deepslate")),
    BlockDef("minecraft:brick_block", "Bricks", "STONE", "CUBE", "NONE", (0.59, 0.35, 0.29, 1.0), _U("brick")),
    BlockDef("minecraft:sandstone", "Sandstone", "STONE", "CUBE", "NONE", (0.85, 0.80, 0.62, 1.0), _TBS("sandstone_top", "sandstone_bottom", "sandstone_normal")),
    BlockDef("minecraft:quartz_block", "Quartz Block", "STONE", "CUBE", "NONE", (0.93, 0.91, 0.87, 1.0), _COL("quartz_block_top", "quartz_block_side")),
    BlockDef("minecraft:calcite", "Calcite", "STONE", "CUBE", "NONE", (0.88, 0.88, 0.86, 1.0), _U("calcite")),
    BlockDef("minecraft:tuff_bricks", "Tuff Bricks", "STONE", "CUBE", "NONE", (0.39, 0.40, 0.37, 1.0), _U("tuff_bricks")),
    # --- Wood & Pillars ---
    BlockDef("minecraft:oak_planks", "Oak Planks", "WOOD", "CUBE", "NONE", (0.64, 0.51, 0.31, 1.0), _U("planks_oak")),
    BlockDef("minecraft:spruce_planks", "Spruce Planks", "WOOD", "CUBE", "NONE", (0.45, 0.33, 0.19, 1.0), _U("planks_spruce")),
    BlockDef("minecraft:birch_planks", "Birch Planks", "WOOD", "CUBE", "NONE", (0.76, 0.69, 0.47, 1.0), _U("planks_birch")),
    BlockDef("minecraft:dark_oak_planks", "Dark Oak Planks", "WOOD", "CUBE", "NONE", (0.26, 0.17, 0.08, 1.0), _U("planks_big_oak")),
    BlockDef("minecraft:cherry_planks", "Cherry Planks", "WOOD", "CUBE", "NONE", (0.88, 0.69, 0.67, 1.0), _U("cherry_planks")),
    BlockDef("minecraft:bamboo_planks", "Bamboo Planks", "WOOD", "CUBE", "NONE", (0.76, 0.67, 0.31, 1.0), _U("bamboo_planks")),
    BlockDef("minecraft:oak_log", "Oak Log", "WOOD", "PILLAR", "PILLAR", (0.42, 0.33, 0.20, 1.0), _COL("log_oak_top", "log_oak")),
    BlockDef("minecraft:spruce_log", "Spruce Log", "WOOD", "PILLAR", "PILLAR", (0.23, 0.15, 0.07, 1.0), _COL("log_spruce_top", "log_spruce")),
    BlockDef("minecraft:dark_oak_log", "Dark Oak Log", "WOOD", "PILLAR", "PILLAR", (0.24, 0.18, 0.10, 1.0), _COL("log_big_oak_top", "log_big_oak")),
    BlockDef("minecraft:stripped_oak_log", "Stripped Oak Log", "WOOD", "PILLAR", "PILLAR", (0.69, 0.56, 0.34, 1.0), _COL("stripped_oak_log_top", "stripped_oak_log")),
    BlockDef("minecraft:stripped_spruce_log", "Stripped Spruce Log", "WOOD", "PILLAR", "PILLAR", (0.45, 0.35, 0.20, 1.0), _COL("stripped_spruce_log_top", "stripped_spruce_log")),
    BlockDef("minecraft:quartz_pillar", "Quartz Pillar", "WOOD", "PILLAR", "PILLAR", (0.92, 0.90, 0.86, 1.0), _COL("quartz_block_lines_top", "quartz_block_lines")),
    # --- Stairs ---
    BlockDef("minecraft:oak_stairs", "Oak Stairs", "STAIRS", "STAIR", "STAIR", (0.64, 0.51, 0.31, 1.0), _U("planks_oak")),
    BlockDef("minecraft:spruce_stairs", "Spruce Stairs", "STAIRS", "STAIR", "STAIR", (0.45, 0.33, 0.19, 1.0), _U("planks_spruce")),
    BlockDef("minecraft:dark_oak_stairs", "Dark Oak Stairs", "STAIRS", "STAIR", "STAIR", (0.26, 0.17, 0.08, 1.0), _U("planks_big_oak")),
    BlockDef("minecraft:stone_brick_stairs", "Stone Brick Stairs", "STAIRS", "STAIR", "STAIR", (0.48, 0.48, 0.48, 1.0), _U("stonebrick")),
    BlockDef("minecraft:deepslate_tile_stairs", "Deepslate Tile Stairs", "STAIRS", "STAIR", "STAIR", (0.22, 0.22, 0.24, 1.0), _U("deepslate_tiles")),
    BlockDef("minecraft:brick_stairs", "Brick Stairs", "STAIRS", "STAIR", "STAIR", (0.59, 0.35, 0.29, 1.0), _U("brick")),
    BlockDef("minecraft:quartz_stairs", "Quartz Stairs", "STAIRS", "STAIR", "STAIR", (0.93, 0.91, 0.87, 1.0), _COL("quartz_block_top", "quartz_block_side")),
    BlockDef("minecraft:sandstone_stairs", "Sandstone Stairs", "STAIRS", "STAIR", "STAIR", (0.85, 0.80, 0.62, 1.0), _TBS("sandstone_top", "sandstone_bottom", "sandstone_normal")),
    # --- Slabs ---
    BlockDef("minecraft:oak_slab", "Oak Slab", "SLABS", "SLAB", "SLAB", (0.64, 0.51, 0.31, 1.0), _U("planks_oak")),
    BlockDef("minecraft:spruce_slab", "Spruce Slab", "SLABS", "SLAB", "SLAB", (0.45, 0.33, 0.19, 1.0), _U("planks_spruce")),
    BlockDef("minecraft:dark_oak_slab", "Dark Oak Slab", "SLABS", "SLAB", "SLAB", (0.26, 0.17, 0.08, 1.0), _U("planks_big_oak")),
    BlockDef("minecraft:stone_brick_slab", "Stone Brick Slab", "SLABS", "SLAB", "SLAB", (0.48, 0.48, 0.48, 1.0), _U("stonebrick")),
    BlockDef("minecraft:cobblestone_slab", "Cobblestone Slab", "SLABS", "SLAB", "SLAB", (0.45, 0.45, 0.45, 1.0), _U("cobblestone")),
    BlockDef("minecraft:smooth_stone_slab", "Smooth Stone Slab", "SLABS", "SLAB", "SLAB", (0.62, 0.62, 0.62, 1.0), _COL("stone_slab_top", "stone_slab_side")),
    BlockDef("minecraft:deepslate_tile_slab", "Deepslate Tile Slab", "SLABS", "SLAB", "SLAB", (0.22, 0.22, 0.24, 1.0), _U("deepslate_tiles")),
    BlockDef("minecraft:quartz_slab", "Quartz Slab", "SLABS", "SLAB", "SLAB", (0.93, 0.91, 0.87, 1.0), _COL("quartz_block_top", "quartz_block_side")),
    # --- Glass & Lighting ---
    BlockDef("minecraft:glass", "Glass", "GLASS_LIGHT", "GLASS", "NONE", (0.76, 0.90, 0.96, 0.35), _U("glass"), alpha_mode="CUTOUT"),
    BlockDef("minecraft:tinted_glass", "Tinted Glass", "GLASS_LIGHT", "GLASS", "NONE", (0.20, 0.18, 0.24, 0.55), _U("tinted_glass"), alpha_mode="BLEND"),
    BlockDef("minecraft:white_stained_glass", "White Stained Glass", "GLASS_LIGHT", "GLASS", "NONE", (0.95, 0.95, 0.96, 0.45), _U("glass_white"), alpha_mode="BLEND"),
    BlockDef("minecraft:glass_pane", "Glass Pane", "GLASS_LIGHT", "PANE", "NONE", (0.76, 0.90, 0.96, 0.40), FaceTextures("glass_pane_top", "glass_pane_top", "glass", "glass", "glass_pane_top", "glass_pane_top", item_icon="glass"), alpha_mode="CUTOUT"),
    BlockDef("minecraft:sea_lantern", "Sea Lantern", "GLASS_LIGHT", "CUBE", "NONE", (0.70, 0.88, 0.86, 1.0), _U("sea_lantern"), emission=1.2),
    BlockDef("minecraft:glowstone", "Glowstone", "GLASS_LIGHT", "CUBE", "NONE", (0.91, 0.77, 0.42, 1.0), _U("glowstone"), emission=1.2),
    BlockDef("minecraft:shroomlight", "Shroomlight", "GLASS_LIGHT", "CUBE", "NONE", (0.95, 0.60, 0.28, 1.0), _U("shroomlight"), emission=1.0),
    BlockDef("minecraft:ochre_froglight", "Ochre Froglight", "GLASS_LIGHT", "CUBE", "NONE", (0.97, 0.92, 0.72, 1.0), _COL("ochre_froglight_top", "ochre_froglight_side"), emission=1.2),
    BlockDef("minecraft:lantern", "Lantern", "GLASS_LIGHT", "LANTERN", "LANTERN", (0.24, 0.25, 0.29, 1.0), _U("lantern", item_icon="item_lantern"), emission=1.2, alpha_mode="CUTOUT"),
    BlockDef("minecraft:soul_lantern", "Soul Lantern", "GLASS_LIGHT", "LANTERN", "LANTERN", (0.22, 0.24, 0.28, 1.0), _U("soul_lantern", item_icon="item_soul_lantern"), emission=1.2, alpha_mode="CUTOUT"),
    BlockDef("minecraft:torch", "Torch", "GLASS_LIGHT", "TORCH", "TORCH", (0.48, 0.36, 0.21, 1.0), _U("torch_on", item_icon="torch_on"), emission=1.5, alpha_mode="CUTOUT"),
    # --- Concrete & Wool ---
    BlockDef("minecraft:white_concrete", "White Concrete", "COLOR", "CUBE", "NONE", (0.81, 0.83, 0.84, 1.0), _U("concrete_white")),
    BlockDef("minecraft:light_gray_concrete", "Light Gray Concrete", "COLOR", "CUBE", "NONE", (0.49, 0.49, 0.46, 1.0), _U("concrete_silver")),
    BlockDef("minecraft:gray_concrete", "Gray Concrete", "COLOR", "CUBE", "NONE", (0.21, 0.23, 0.24, 1.0), _U("concrete_gray")),
    BlockDef("minecraft:black_concrete", "Black Concrete", "COLOR", "CUBE", "NONE", (0.04, 0.05, 0.06, 1.0), _U("concrete_black")),
    BlockDef("minecraft:red_concrete", "Red Concrete", "COLOR", "CUBE", "NONE", (0.56, 0.13, 0.13, 1.0), _U("concrete_red")),
    BlockDef("minecraft:orange_concrete", "Orange Concrete", "COLOR", "CUBE", "NONE", (0.88, 0.38, 0.01, 1.0), _U("concrete_orange")),
    BlockDef("minecraft:yellow_concrete", "Yellow Concrete", "COLOR", "CUBE", "NONE", (0.94, 0.69, 0.08, 1.0), _U("concrete_yellow")),
    BlockDef("minecraft:lime_concrete", "Lime Concrete", "COLOR", "CUBE", "NONE", (0.37, 0.66, 0.09, 1.0), _U("concrete_lime")),
    BlockDef("minecraft:cyan_concrete", "Cyan Concrete", "COLOR", "CUBE", "NONE", (0.08, 0.47, 0.53, 1.0), _U("concrete_cyan")),
    BlockDef("minecraft:blue_concrete", "Blue Concrete", "COLOR", "CUBE", "NONE", (0.17, 0.18, 0.56, 1.0), _U("concrete_blue")),
    BlockDef("minecraft:white_terracotta", "White Terracotta", "COLOR", "CUBE", "NONE", (0.82, 0.69, 0.63, 1.0), _U("hardened_clay_stained_white")),
    BlockDef("minecraft:white_wool", "White Wool", "COLOR", "CUBE", "NONE", (0.91, 0.92, 0.92, 1.0), _U("wool_colored_white")),
    BlockDef("minecraft:red_wool", "Red Wool", "COLOR", "CUBE", "NONE", (0.63, 0.15, 0.13, 1.0), _U("wool_colored_red")),
    BlockDef("minecraft:blue_wool", "Blue Wool", "COLOR", "CUBE", "NONE", (0.21, 0.22, 0.62, 1.0), _U("wool_colored_blue")),
    # --- Nature & Decor ---
    BlockDef("minecraft:grass_block", "Grass Block", "DECOR", "CUBE", "NONE", (0.36, 0.62, 0.22, 1.0), _TBS("grass_carried", "dirt", "grass_side_carried")),
    BlockDef("minecraft:dirt", "Dirt", "DECOR", "CUBE", "NONE", (0.52, 0.37, 0.25, 1.0), _U("dirt")),
    BlockDef("minecraft:oak_leaves", "Oak Leaves", "DECOR", "CUBE", "LEAVES", (0.27, 0.50, 0.17, 1.0), _U("leaves_oak_carried"), alpha_mode="CUTOUT"),
    BlockDef("minecraft:azalea_leaves", "Azalea Leaves", "DECOR", "CUBE", "LEAVES", (0.34, 0.54, 0.22, 1.0), _U("azalea_leaves"), alpha_mode="CUTOUT"),
    BlockDef("minecraft:oak_fence", "Oak Fence", "DECOR", "FENCE", "NONE", (0.64, 0.51, 0.31, 1.0), _U("planks_oak")),
    BlockDef("minecraft:cobblestone_wall", "Cobblestone Wall", "DECOR", "FENCE", "NONE", (0.45, 0.45, 0.45, 1.0), _U("cobblestone")),
    BlockDef("minecraft:bookshelf", "Bookshelf", "DECOR", "CUBE", "NONE", (0.48, 0.34, 0.20, 1.0), _COL("planks_oak", "bookshelf")),
    BlockDef("minecraft:iron_block", "Iron Block", "DECOR", "CUBE", "NONE", (0.85, 0.85, 0.86, 1.0), _U("iron_block")),
    BlockDef("minecraft:gold_block", "Gold Block", "DECOR", "CUBE", "NONE", (0.96, 0.81, 0.23, 1.0), _U("gold_block")),
    BlockDef("minecraft:copper_block", "Copper Block", "DECOR", "CUBE", "NONE", (0.75, 0.42, 0.30, 1.0), _U("copper_block")),
    BlockDef("minecraft:carved_pumpkin", "Carved Pumpkin", "DECOR", "CUBE", "CARDINAL", (0.79, 0.45, 0.09, 1.0), FaceTextures("pumpkin_top", "pumpkin_top", "pumpkin_side", "pumpkin_face_off", "pumpkin_side", "pumpkin_side")),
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
    if shape == "PANE":
        return (0.0, 0.0, yaw)
    if shape == "LANTERN":
        return (0.0, math.pi if half_norm else 0.0, 0.0)
    return (0.0, 0.0, 0.0)


def nearest_catalog_block(rgba: tuple[float, float, float, float]) -> int:
    """Find the closest opaque full-cube catalog block index by RGB distance."""
    r, g, b = float(rgba[0]), float(rgba[1]), float(rgba[2])
    best_idx = 0
    best_dist = float("inf")
    for idx, block in enumerate(CATALOG):
        if block.shape != "CUBE" or block.emission > 0.0 or block.alpha_mode != "OPAQUE":
            continue
        br, bg, bb = block.color[0], block.color[1], block.color[2]
        dist = (r - br) ** 2 + (g - bg) ** 2 + (b - bb) ** 2
        if dist < best_dist:
            best_dist = dist
            best_idx = idx
    return best_idx
