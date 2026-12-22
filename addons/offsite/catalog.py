"""Curated Minecraft Bedrock 1.21+ block catalog, official texture maps, and bidirectional state schemas."""

from __future__ import annotations

import math
from dataclasses import dataclass

from .nbt_le import TagByte, TagCompound, TagInt, TagString, clone_nbt_compound

# (id, label, description, blender_icon, number)
CATEGORIES: list[tuple[str, str, str, str, int]] = [
    ("ALL", "All", "Show all blocks", "MESH_GRID", 0),
    ("STONE", "Stone", "Stone, brick, deepslate, and terrain", "MESH_CUBE", 1),
    ("WOOD", "Wood", "Planks, logs, and pillars", "OUTLINER_OB_CURVES", 2),
    ("STAIRS", "Stairs", "Directional stair blocks", "MOD_ARRAY", 3),
    ("SLABS", "Slabs", "Half-height slab blocks", "MESH_PLANE", 4),
    ("GLASS_LIGHT", "Light", "Glass, panes, lanterns, and lights", "LIGHT_SUN", 5),
    ("COLOR", "Color", "Concrete, terracotta, and wool", "COLOR", 6),
    ("CONTAINER", "Utility", "Chests, barrels, furnaces, hoppers, and utility blocks", "PACKAGE", 7),
    ("DECOR", "Decor", "Nature, leaves, fences, metals, and decor", "ASSET_MANAGER", 8),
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
    ("BARREL", "Barrel (facing_direction + open_bit)", "Bedrock 6-way barrel orientation"),
    ("DISPENSER", "Dispenser / Dropper (facing_direction + triggered_bit)", "Bedrock 6-way dispenser/dropper"),
    ("HOPPER", "Hopper (facing_direction + toggle_bit)", "Bedrock hopper funnel direction"),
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
    def top_bottom_side(cls, top: str, bottom: str, side: str, item_icon: str | None = None) -> "FaceTextures":
        return cls(top, bottom, side, side, side, side, item_icon=item_icon)

    @classmethod
    def front_south(
        cls,
        top: str,
        bottom: str,
        side: str,
        front: str,
        item_icon: str | None = None,
    ) -> "FaceTextures":
        return cls(top, bottom, side, front, side, side, item_icon=item_icon)

    def unique_keys(self) -> set[str]:
        keys = {self.top, self.bottom, self.north, self.south, self.east, self.west}
        if self.item_icon:
            keys.add(self.item_icon)
        return keys


# Maps canonical texture key -> Mojang/bedrock-samples resource_pack relative path (without extension)
OFFICIAL_TEXTURE_PATHS: dict[str, str] = {
    "amethyst_block": "textures/blocks/amethyst_block",
    "azalea_leaves": "textures/blocks/azalea_leaves",
    "bamboo_planks": "textures/blocks/bamboo_planks",
    "barrel_bottom": "textures/blocks/barrel_bottom",
    "barrel_side": "textures/blocks/barrel_side",
    "barrel_top": "textures/blocks/barrel_top",
    "bedrock": "textures/blocks/bedrock",
    "blast_furnace_front_off": "textures/blocks/blast_furnace_front_off",
    "blast_furnace_side": "textures/blocks/blast_furnace_side",
    "blast_furnace_top": "textures/blocks/blast_furnace_top",
    "bookshelf": "textures/blocks/bookshelf",
    "brick": "textures/blocks/brick",
    "calcite": "textures/blocks/calcite",
    "cherry_planks": "textures/blocks/cherry_planks",
    "chest_front": "textures/blocks/chest_front",
    "chest_side": "textures/blocks/chest_side",
    "chest_top": "textures/blocks/chest_top",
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
    "crafting_table_front": "textures/blocks/crafting_table_front",
    "crafting_table_side": "textures/blocks/crafting_table_side",
    "crafting_table_top": "textures/blocks/crafting_table_top",
    "deepslate_bricks": "textures/blocks/deepslate/deepslate_bricks",
    "deepslate_tiles": "textures/blocks/deepslate/deepslate_tiles",
    "diamond_block": "textures/blocks/diamond_block",
    "dirt": "textures/blocks/dirt",
    "dispenser_front_horizontal": "textures/blocks/dispenser_front_horizontal",
    "dropper_front_horizontal": "textures/blocks/dropper_front_horizontal",
    "emerald_block": "textures/blocks/emerald_block",
    "furnace_front_off": "textures/blocks/furnace_front_off",
    "furnace_side": "textures/blocks/furnace_side",
    "furnace_top": "textures/blocks/furnace_top",
    "glass": "textures/blocks/glass",
    "glass_pane_top": "textures/blocks/glass_pane_top",
    "glass_white": "textures/blocks/glass_white",
    "glowstone": "textures/blocks/glowstone",
    "gold_block": "textures/blocks/gold_block",
    "grass_carried": "textures/blocks/grass_carried",
    "grass_side_carried": "textures/blocks/grass_side_carried",
    "gravel": "textures/blocks/gravel",
    "hardened_clay_stained_white": "textures/blocks/hardened_clay_stained_white",
    "hopper_inside": "textures/blocks/hopper_inside",
    "hopper_outside": "textures/blocks/hopper_outside",
    "hopper_top": "textures/blocks/hopper_top",
    "iron_block": "textures/blocks/iron_block",
    "item_hopper": "textures/items/hopper",
    "item_lantern": "textures/items/lantern",
    "item_soul_lantern": "textures/items/soul_lantern",
    "lantern": "textures/blocks/lantern",
    "leaves_oak_carried": "textures/blocks/leaves_oak_carried",
    "log_big_oak": "textures/blocks/log_big_oak",
    "log_big_oak_top": "textures/blocks/log_big_oak_top",
    "log_oak": "textures/blocks/log_oak",
    "log_oak_top": "textures/blocks/log_oak_top",
    "log_spruce": "textures/blocks/log_spruce",
    "log_spruce_top": "textures/blocks/log_spruce_top",
    "obsidian": "textures/blocks/obsidian",
    "ochre_froglight_side": "textures/blocks/ochre_froglight_side",
    "ochre_froglight_top": "textures/blocks/ochre_froglight_top",
    "planks_big_oak": "textures/blocks/planks_big_oak",
    "planks_birch": "textures/blocks/planks_birch",
    "planks_oak": "textures/blocks/planks_oak",
    "planks_spruce": "textures/blocks/planks_spruce",
    "polished_deepslate": "textures/blocks/deepslate/polished_deepslate",
    "pumpkin_face_off": "textures/blocks/pumpkin_face_off",
    "pumpkin_side": "textures/blocks/pumpkin_side",
    "pumpkin_top": "textures/blocks/pumpkin_top",
    "quartz_block_lines": "textures/blocks/quartz_block_lines",
    "quartz_block_lines_top": "textures/blocks/quartz_block_lines_top",
    "quartz_block_side": "textures/blocks/quartz_block_side",
    "quartz_block_top": "textures/blocks/quartz_block_top",
    "sand": "textures/blocks/sand",
    "sandstone_bottom": "textures/blocks/sandstone_bottom",
    "sandstone_normal": "textures/blocks/sandstone_normal",
    "sandstone_top": "textures/blocks/sandstone_top",
    "sea_lantern": "textures/blocks/sea_lantern",
    "shroomlight": "textures/blocks/shroomlight",
    "shulker_top_undyed": "textures/blocks/shulker_top_undyed",
    "smoker_bottom": "textures/blocks/smoker_bottom",
    "smoker_front_off": "textures/blocks/smoker_front_off",
    "smoker_side": "textures/blocks/smoker_side",
    "smoker_top": "textures/blocks/smoker_top",
    "soul_lantern": "textures/blocks/soul_lantern",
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
    "trapped_chest_front": "textures/blocks/trapped_chest_front",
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
_FS = FaceTextures.front_south

CATALOG: list[BlockDef] = [
    # --- Stone, Masonry & Terrain ---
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
    BlockDef("minecraft:sand", "Sand", "STONE", "CUBE", "NONE", (0.86, 0.81, 0.63, 1.0), _U("sand")),
    BlockDef("minecraft:gravel", "Gravel", "STONE", "CUBE", "NONE", (0.51, 0.49, 0.49, 1.0), _U("gravel")),
    BlockDef("minecraft:obsidian", "Obsidian", "STONE", "CUBE", "NONE", (0.08, 0.06, 0.14, 1.0), _U("obsidian")),
    BlockDef("minecraft:bedrock", "Bedrock", "STONE", "CUBE", "NONE", (0.31, 0.31, 0.31, 1.0), _U("bedrock")),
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
    # --- Containers & Utility ---
    BlockDef("minecraft:chest", "Chest", "CONTAINER", "CUBE", "CARDINAL", (0.64, 0.45, 0.18, 1.0), _FS("chest_top", "chest_top", "chest_side", "chest_front")),
    BlockDef("minecraft:trapped_chest", "Trapped Chest", "CONTAINER", "CUBE", "CARDINAL", (0.66, 0.42, 0.17, 1.0), _FS("chest_top", "chest_top", "chest_side", "trapped_chest_front")),
    BlockDef("minecraft:barrel", "Barrel", "CONTAINER", "CUBE", "BARREL", (0.53, 0.39, 0.23, 1.0), _TBS("barrel_top", "barrel_bottom", "barrel_side")),
    BlockDef("minecraft:undyed_shulker_box", "Shulker Box", "CONTAINER", "CUBE", "NONE", (0.58, 0.41, 0.58, 1.0), _U("shulker_top_undyed")),
    BlockDef("minecraft:furnace", "Furnace", "CONTAINER", "CUBE", "CARDINAL", (0.46, 0.46, 0.46, 1.0), _FS("furnace_top", "furnace_top", "furnace_side", "furnace_front_off")),
    BlockDef("minecraft:blast_furnace", "Blast Furnace", "CONTAINER", "CUBE", "CARDINAL", (0.37, 0.37, 0.39, 1.0), _FS("blast_furnace_top", "blast_furnace_top", "blast_furnace_side", "blast_furnace_front_off")),
    BlockDef("minecraft:smoker", "Smoker", "CONTAINER", "CUBE", "CARDINAL", (0.41, 0.36, 0.31, 1.0), _FS("smoker_top", "smoker_bottom", "smoker_side", "smoker_front_off")),
    BlockDef("minecraft:dispenser", "Dispenser", "CONTAINER", "CUBE", "DISPENSER", (0.47, 0.47, 0.47, 1.0), _FS("furnace_top", "furnace_top", "furnace_side", "dispenser_front_horizontal")),
    BlockDef("minecraft:dropper", "Dropper", "CONTAINER", "CUBE", "DISPENSER", (0.47, 0.47, 0.47, 1.0), _FS("furnace_top", "furnace_top", "furnace_side", "dropper_front_horizontal")),
    BlockDef("minecraft:hopper", "Hopper", "CONTAINER", "CUBE", "HOPPER", (0.32, 0.32, 0.34, 1.0), _TBS("hopper_top", "hopper_inside", "hopper_outside", item_icon="item_hopper")),
    BlockDef("minecraft:crafting_table", "Crafting Table", "CONTAINER", "CUBE", "NONE", (0.58, 0.40, 0.23, 1.0), _FS("crafting_table_top", "planks_oak", "crafting_table_side", "crafting_table_front")),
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
    BlockDef("minecraft:amethyst_block", "Amethyst Block", "DECOR", "CUBE", "NONE", (0.54, 0.38, 0.77, 1.0), _U("amethyst_block")),
    BlockDef("minecraft:emerald_block", "Emerald Block", "DECOR", "CUBE", "NONE", (0.17, 0.78, 0.36, 1.0), _U("emerald_block")),
    BlockDef("minecraft:diamond_block", "Diamond Block", "DECOR", "CUBE", "NONE", (0.39, 0.89, 0.88, 1.0), _U("diamond_block")),
    BlockDef("minecraft:carved_pumpkin", "Carved Pumpkin", "DECOR", "CUBE", "CARDINAL", (0.79, 0.45, 0.09, 1.0), _FS("pumpkin_top", "pumpkin_top", "pumpkin_side", "pumpkin_face_off")),
]

BLOCKS_BY_ID: dict[str, int] = {block.block_id: idx for idx, block in enumerate(CATALOG)}

_STAIR_WEIRDO_DIRECTION = {
    0: 3,  # North (+Y in Blender, -Z in MC)
    1: 0,  # East  (+X in Blender, +X in MC)
    2: 2,  # South (-Y in Blender, +Z in MC)
    3: 1,  # West  (-X in Blender, -X in MC)
}
_WEIRDO_TO_FACING = {v: k for k, v in _STAIR_WEIRDO_DIRECTION.items()}

_CARDINAL_NAMES = {0: "north", 1: "east", 2: "south", 3: "west"}
_CARDINAL_TO_FACING = {v: k for k, v in _CARDINAL_NAMES.items()}

_PILLAR_AXES = {0: "y", 1: "x", 2: "z"}
_PILLAR_TO_AXIS = {v: k for k, v in _PILLAR_AXES.items()}

_YAW_RADIANS = {
    0: 0.0,
    1: -math.pi * 0.5,
    2: math.pi,
    3: math.pi * 0.5,
}

# For front-south cubes (chest, furnace, carved_pumpkin: default unrotated front is -Y = South -> facing 2)
_FRONT_SOUTH_YAW = {
    2: 0.0,            # South (-Y)
    1: math.pi * 0.5,  # East  (+X)
    0: math.pi,        # North (+Y)
    3: -math.pi * 0.5, # West  (-X)
}


def build_bedrock_states(
    state_schema: str,
    facing: int = 0,
    vertical_half: int = 0,
    pillar_axis: int = 0,
    six_dir: int = 1,
) -> TagCompound:
    """Build the exact Bedrock 1.21+ NBT block state compound for a block schema."""
    facing_norm = int(facing) % 4
    half_norm = 1 if int(vertical_half) else 0
    axis_norm = int(pillar_axis) % 3
    dir6 = max(0, min(5, int(six_dir)))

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
        return TagCompound({"minecraft:vertical_half": TagString("top" if half_norm else "bottom")})
    if state_schema == "PILLAR":
        return TagCompound({"pillar_axis": TagString(_PILLAR_AXES[axis_norm])})
    if state_schema == "CARDINAL":
        return TagCompound({"minecraft:cardinal_direction": TagString(_CARDINAL_NAMES[facing_norm])})
    if state_schema == "BARREL":
        return TagCompound({"facing_direction": TagInt(dir6), "open_bit": TagByte(0)})
    if state_schema == "DISPENSER":
        return TagCompound({"facing_direction": TagInt(dir6), "triggered_bit": TagByte(0)})
    if state_schema == "HOPPER":
        hopper_dir = 0 if dir6 == 1 else dir6  # Hoppers cannot point up
        return TagCompound({"facing_direction": TagInt(hopper_dir), "toggle_bit": TagByte(0)})
    if state_schema == "LANTERN":
        return TagCompound({"hanging": TagByte(half_norm)})
    if state_schema == "TORCH":
        return TagCompound({"torch_facing_direction": TagString("top")})
    if state_schema == "LEAVES":
        return TagCompound({"persistent_bit": TagByte(1), "update_bit": TagByte(0)})
    raise ValueError(f"Unsupported Bedrock block state schema: {state_schema!r}")


def compute_instance_euler(
    shape: str,
    facing: int = 0,
    vertical_half: int = 0,
    pillar_axis: int = 0,
    state_schema: str = "NONE",
    six_dir: int = 1,
) -> tuple[float, float, float]:
    """Compute Blender XYZ Euler radians matching Bedrock block orientation inside [-0.5, 0.5]^3."""
    facing_norm = int(facing) % 4
    half_norm = 1 if int(vertical_half) else 0
    axis_norm = int(pillar_axis) % 3
    yaw = _YAW_RADIANS[facing_norm]

    if shape == "STAIR":
        return (0.0, math.pi if half_norm else 0.0, yaw)
    if shape == "SLAB":
        return (0.0, math.pi if half_norm else 0.0, 0.0)
    if shape == "PILLAR":
        if axis_norm == 1:
            return (0.0, math.pi * 0.5, 0.0)
        if axis_norm == 2:
            return (-math.pi * 0.5, 0.0, 0.0)
        return (0.0, 0.0, 0.0)
    if shape == "PANE":
        return (0.0, 0.0, yaw)
    if shape == "LANTERN":
        return (0.0, math.pi if half_norm else 0.0, 0.0)
    if state_schema == "CARDINAL":
        return (0.0, 0.0, _FRONT_SOUTH_YAW[facing_norm])
    if state_schema == "BARREL":
        # Barrel lid is +Z by default (six_dir=1=up)
        barrel_eulers = {
            0: (math.pi, 0.0, 0.0),         # down (-Z)
            1: (0.0, 0.0, 0.0),             # up (+Z)
            2: (-math.pi * 0.5, 0.0, 0.0),  # north (+Y)
            3: (math.pi * 0.5, 0.0, 0.0),   # south (-Y)
            4: (0.0, -math.pi * 0.5, 0.0),  # west (-X)
            5: (0.0, math.pi * 0.5, 0.0),   # east (+X)
        }
        return barrel_eulers.get(six_dir, (0.0, 0.0, 0.0))
    if state_schema == "DISPENSER":
        # Dispenser/Dropper mouth is -Y by default (six_dir=3=south)
        disp_eulers = {
            0: (-math.pi * 0.5, 0.0, 0.0),  # down (-Z)
            1: (math.pi * 0.5, 0.0, 0.0),   # up (+Z)
            2: (0.0, 0.0, math.pi),         # north (+Y)
            3: (0.0, 0.0, 0.0),             # south (-Y)
            4: (0.0, 0.0, -math.pi * 0.5),  # west (-X)
            5: (0.0, 0.0, math.pi * 0.5),   # east (+X)
        }
        return disp_eulers.get(six_dir, (0.0, 0.0, 0.0))
    return (0.0, 0.0, 0.0)


def bedrock_states_to_blender_euler(
    shape: str,
    state_schema: str,
    states: TagCompound,
) -> tuple[float, float, float]:
    """Convert imported Bedrock NBT block states into Blender XYZ Euler radians."""
    facing = 2  # Default South for front-facing blocks
    half = 0
    axis = 0
    six_dir = 1 if state_schema == "BARREL" else (0 if state_schema == "HOPPER" else 3)

    if "weirdo_direction" in states and isinstance(states["weirdo_direction"], TagInt):
        facing = _WEIRDO_TO_FACING.get(states["weirdo_direction"].value, 0)
    if "upside_down_bit" in states and isinstance(states["upside_down_bit"], TagByte):
        half = 1 if states["upside_down_bit"].value else 0
    if "minecraft:vertical_half" in states and isinstance(states["minecraft:vertical_half"], TagString):
        half = 1 if states["minecraft:vertical_half"].value == "top" else 0
    if "pillar_axis" in states and isinstance(states["pillar_axis"], TagString):
        axis = _PILLAR_TO_AXIS.get(states["pillar_axis"].value, 0)
    if "minecraft:cardinal_direction" in states and isinstance(states["minecraft:cardinal_direction"], TagString):
        facing = _CARDINAL_TO_FACING.get(states["minecraft:cardinal_direction"].value, 2)
    if "facing_direction" in states and isinstance(states["facing_direction"], TagInt):
        six_dir = states["facing_direction"].value
        fdir_to_card = {2: 0, 5: 1, 3: 2, 4: 3}
        if six_dir in fdir_to_card:
            facing = fdir_to_card[six_dir]
    if "hanging" in states and isinstance(states["hanging"], TagByte):
        half = 1 if states["hanging"].value else 0

    return compute_instance_euler(
        shape=shape,
        facing=facing,
        vertical_half=half,
        pillar_axis=axis,
        state_schema=state_schema,
        six_dir=six_dir,
    )


def update_raw_states_with_orientation(
    raw_states: TagCompound,
    facing: int,
    vertical_half: int,
    pillar_axis: int,
    six_dir: int,
) -> TagCompound:
    """Clone raw imported Bedrock states and update only directional keys after a Blender rotation."""
    updated = clone_nbt_compound(raw_states)
    facing_norm = int(facing) % 4
    half_norm = 1 if int(vertical_half) else 0
    axis_norm = int(pillar_axis) % 3
    dir6 = max(0, min(5, int(six_dir)))

    if "weirdo_direction" in updated:
        updated["weirdo_direction"] = TagInt(_STAIR_WEIRDO_DIRECTION[facing_norm])
    if "upside_down_bit" in updated:
        updated["upside_down_bit"] = TagByte(half_norm)
    if "minecraft:vertical_half" in updated:
        updated["minecraft:vertical_half"] = TagString("top" if half_norm else "bottom")
    if "pillar_axis" in updated:
        updated["pillar_axis"] = TagString(_PILLAR_AXES[axis_norm])
    if "minecraft:cardinal_direction" in updated:
        updated["minecraft:cardinal_direction"] = TagString(_CARDINAL_NAMES[facing_norm])
    if "facing_direction" in updated:
        updated["facing_direction"] = TagInt(dir6)
    if "hanging" in updated:
        updated["hanging"] = TagByte(half_norm)
    return updated


def nearest_catalog_block(rgba: tuple[float, float, float, float]) -> int:
    """Find the closest opaque full-cube catalog block index by RGB distance."""
    r, g, b = float(rgba[0]), float(rgba[1]), float(rgba[2])
    best_idx = 0
    best_dist = float("inf")
    for idx, block in enumerate(CATALOG):
        if block.shape != "CUBE" or block.emission > 0.0 or block.alpha_mode != "OPAQUE":
            continue
        if block.category == "CONTAINER":
            continue
        br, bg, bb = block.color[0], block.color[1], block.color[2]
        dist = (r - br) ** 2 + (g - bg) ** 2 + (b - bb) ** 2
        if dist < best_dist:
            best_dist = dist
            best_idx = idx
    return best_idx
