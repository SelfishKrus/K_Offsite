"""Complete Minecraft Bedrock 1.26.70 architecture block catalog, official texture maps, and state schemas."""

from __future__ import annotations

import math
from dataclasses import dataclass

from .nbt_le import TagByte, TagCompound, TagInt, TagString, clone_nbt_compound

# (id, label, description, blender_icon, number)
CATEGORIES: list[tuple[str, str, str, str, int]] = [
    ("ALL", "All", "Show all architecture blocks", "MESH_GRID", 0),
    ("STONE", "Stone", "Stone, brick, deepslate, tuff, copper, metals, and masonry", "MESH_CUBE", 1),
    ("WOOD", "Wood", "All 13 wood planks, logs, stripped logs, and hyphae", "OUTLINER_OB_CURVES", 2),
    ("STAIRS", "Stairs", "All architectural stair blocks", "MOD_ARRAY", 3),
    ("SLABS", "Slabs", "All architectural half-height slabs", "MESH_PLANE", 4),
    ("WALL_FENCE", "Walls", "Walls, fences, gates, trapdoors, metal bars, and chains", "MOD_BUILD", 5),
    ("GLASS_LIGHT", "Light", "Glass, stained glass, panes, bulbs, lanterns, and torches", "LIGHT_SUN", 6),
    ("COLOR", "Color", "All 16 concretes, terracottas, glazed terracottas, and wools", "COLOR", 7),
    ("CONTAINER", "Utility", "Chests, barrels, furnaces, hoppers, workstations, and rails", "PACKAGE", 8),
    ("DECOR", "Decor", "Landscaping, leaves, foliage, and natural accents", "ASSET_MANAGER", 9),
]

SHAPE_ITEMS: list[tuple[str, str, str]] = [
    ("CUBE", "Full Cube", "Standard 1x1x1 block"),
    ("STAIR", "Stair", "Directional stair block"),
    ("SLAB", "Slab", "Half-height slab"),
    ("PILLAR", "Pillar / Log", "Axis-aligned pillar or log"),
    ("GLASS", "Glass Cube", "Translucent full block"),
    ("PANE", "Thin Pane / Bars", "Thin glass pane or metal bars"),
    ("FENCE", "Fence", "Wooden/brick fence post and rails"),
    ("WALL", "Wall", "Stone or brick wall post and wings"),
    ("FENCE_GATE", "Fence Gate", "Directional fence gate"),
    ("TRAPDOOR", "Trapdoor", "Floor, ceiling, or vertical shutter trapdoor"),
    ("CHAIN", "Chain", "Axis-aligned iron or copper chain"),
    ("ROD", "Rod", "Directional architectural rod"),
    ("LANTERN", "Lantern", "Standing or hanging lantern"),
    ("TORCH", "Torch", "Floor torch"),
    ("RAIL", "Rail Track", "Flat, 45-degree sloped, or curved railroad track"),
]

STATE_SCHEMA_ITEMS: list[tuple[str, str, str]] = [
    ("NONE", "None (Simple Block)", "No block states"),
    ("STAIR", "Stair (weirdo_direction + upside_down_bit)", "Bedrock stair orientation"),
    ("SLAB", "Slab (minecraft:vertical_half)", "Bedrock bottom/top slab"),
    ("PILLAR", "Pillar (pillar_axis)", "Bedrock x/y/z pillar axis"),
    ("CARDINAL", "Cardinal (minecraft:cardinal_direction)", "Bedrock north/east/south/west facing"),
    ("WALL", "Wall (wall_post_bit + connections)", "Bedrock stone/brick wall connections"),
    ("FENCE_GATE", "Fence Gate (cardinal + open_bit)", "Bedrock fence gate orientation"),
    ("TRAPDOOR", "Trapdoor (direction + open + upside_down)", "Bedrock floor/ceiling/shutter trapdoor"),
    ("GLAZED", "Glazed Terracotta (facing_direction 2..5)", "Bedrock glazed terracotta pattern facing"),
    ("FACING6", "6-Way Rod (facing_direction 0..5)", "Bedrock 6-way facing direction"),
    ("BULB", "Copper Bulb (lit + powered_bit)", "Bedrock copper bulb state"),
    ("BARREL", "Barrel (facing_direction + open_bit)", "Bedrock 6-way barrel orientation"),
    ("DISPENSER", "Dispenser / Dropper (facing_direction + triggered_bit)", "Bedrock 6-way dispenser/dropper"),
    ("HOPPER", "Hopper (facing_direction + toggle_bit)", "Bedrock hopper funnel direction"),
    ("LANTERN", "Lantern (hanging)", "Bedrock standing/hanging lantern"),
    ("TORCH", "Torch (torch_facing_direction=top)", "Bedrock floor torch"),
    ("LEAVES", "Leaves (persistent_bit=1)", "Non-decaying player-placed leaves"),
    ("RAIL_CURVE", "Rail (rail_direction 0..9)", "Bedrock curvable & sloped railroad track"),
    ("RAIL_STRAIGHT", "Special Rail (rail_direction 0..5 + rail_data_bit)", "Bedrock powered/detector/activator rail"),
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
    'acacia_trapdoor': 'textures/blocks/acacia_trapdoor',
    'amethyst_block': 'textures/blocks/amethyst_block',
    'azalea_leaves': 'textures/blocks/azalea_leaves',
    'azalea_leaves_flowers': 'textures/blocks/azalea_leaves_flowers',
    'bamboo_block': 'textures/blocks/bamboo_block',
    'bamboo_block_top': 'textures/blocks/bamboo_block_top',
    'bamboo_fence': 'textures/blocks/bamboo_fence',
    'bamboo_fence_gate': 'textures/blocks/bamboo_fence_gate',
    'bamboo_mosaic': 'textures/blocks/bamboo_mosaic',
    'bamboo_planks': 'textures/blocks/bamboo_planks',
    'bamboo_trapdoor': 'textures/blocks/bamboo_trapdoor',
    'barrel_bottom': 'textures/blocks/barrel_bottom',
    'barrel_side': 'textures/blocks/barrel_side',
    'barrel_top': 'textures/blocks/barrel_top',
    'basalt_side': 'textures/blocks/basalt_side',
    'basalt_top': 'textures/blocks/basalt_top',
    'bedrock': 'textures/blocks/bedrock',
    'birch_trapdoor': 'textures/blocks/birch_trapdoor',
    'blackstone': 'textures/blocks/blackstone',
    'blackstone_top': 'textures/blocks/blackstone_top',
    'blast_furnace_front_off': 'textures/blocks/blast_furnace_front_off',
    'blast_furnace_side': 'textures/blocks/blast_furnace_side',
    'blast_furnace_top': 'textures/blocks/blast_furnace_top',
    'blue_ice': 'textures/blocks/blue_ice',
    'bone_block_side': 'textures/blocks/bone_block_side',
    'bone_block_top': 'textures/blocks/bone_block_top',
    'bookshelf': 'textures/blocks/bookshelf',
    'brick': 'textures/blocks/brick',
    'calcite': 'textures/blocks/calcite',
    'calcite_pillar_side': 'textures/blocks/calcite_pillar_side',
    'calcite_pillar_top': 'textures/blocks/calcite_pillar_top',
    'cartography_table_side1': 'textures/blocks/cartography_table_side1',
    'cartography_table_side2': 'textures/blocks/cartography_table_side2',
    'cartography_table_side3': 'textures/blocks/cartography_table_side3',
    'cartography_table_top': 'textures/blocks/cartography_table_top',
    'chain1': 'textures/blocks/chain1',
    'chain2': 'textures/blocks/chain2',
    'cherry_leaves': 'textures/blocks/cherry_leaves',
    'cherry_log_side': 'textures/blocks/cherry_log_side',
    'cherry_log_top': 'textures/blocks/cherry_log_top',
    'cherry_planks': 'textures/blocks/cherry_planks',
    'cherry_trapdoor': 'textures/blocks/cherry_trapdoor',
    'chest_front': 'textures/blocks/chest_front',
    'chest_side': 'textures/blocks/chest_side',
    'chest_top': 'textures/blocks/chest_top',
    'chiseled_bookshelf_empty': 'textures/blocks/chiseled_bookshelf_empty',
    'chiseled_bookshelf_side': 'textures/blocks/chiseled_bookshelf_side',
    'chiseled_bookshelf_top': 'textures/blocks/chiseled_bookshelf_top',
    'chiseled_cinnabar': 'textures/blocks/chiseled_cinnabar',
    'chiseled_copper': 'textures/blocks/chiseled_copper',
    'chiseled_deepslate': 'textures/blocks/deepslate/chiseled_deepslate',
    'chiseled_nether_bricks': 'textures/blocks/chiseled_nether_bricks',
    'chiseled_polished_blackstone': 'textures/blocks/chiseled_polished_blackstone',
    'chiseled_resin_bricks': 'textures/blocks/chiseled_resin_bricks',
    'chiseled_sulfur': 'textures/blocks/chiseled_sulfur',
    'chiseled_tuff': 'textures/blocks/chiseled_tuff',
    'chiseled_tuff_bricks': 'textures/blocks/chiseled_tuff_bricks',
    'chiseled_tuff_bricks_top': 'textures/blocks/chiseled_tuff_bricks_top',
    'chiseled_tuff_top': 'textures/blocks/chiseled_tuff_top',
    'cinnabar': 'textures/blocks/cinnabar',
    'cinnabar_bricks': 'textures/blocks/cinnabar_bricks',
    'clay': 'textures/blocks/clay',
    'coal_block': 'textures/blocks/coal_block',
    'coarse_dirt': 'textures/blocks/coarse_dirt',
    'cobbled_deepslate': 'textures/blocks/deepslate/cobbled_deepslate',
    'cobblestone': 'textures/blocks/cobblestone',
    'cobblestone_mossy': 'textures/blocks/cobblestone_mossy',
    'concrete_black': 'textures/blocks/concrete_black',
    'concrete_blue': 'textures/blocks/concrete_blue',
    'concrete_brown': 'textures/blocks/concrete_brown',
    'concrete_cyan': 'textures/blocks/concrete_cyan',
    'concrete_gray': 'textures/blocks/concrete_gray',
    'concrete_green': 'textures/blocks/concrete_green',
    'concrete_light_blue': 'textures/blocks/concrete_light_blue',
    'concrete_lime': 'textures/blocks/concrete_lime',
    'concrete_magenta': 'textures/blocks/concrete_magenta',
    'concrete_orange': 'textures/blocks/concrete_orange',
    'concrete_pink': 'textures/blocks/concrete_pink',
    'concrete_purple': 'textures/blocks/concrete_purple',
    'concrete_red': 'textures/blocks/concrete_red',
    'concrete_silver': 'textures/blocks/concrete_silver',
    'concrete_white': 'textures/blocks/concrete_white',
    'concrete_yellow': 'textures/blocks/concrete_yellow',
    'copper_bars': 'textures/blocks/copper_bars',
    'copper_block': 'textures/blocks/copper_block',
    'copper_bulb': 'textures/blocks/copper_bulb',
    'copper_chain1': 'textures/blocks/copper_chain1',
    'copper_chain2': 'textures/blocks/copper_chain2',
    'copper_grate': 'textures/blocks/copper_grate',
    'copper_lantern': 'textures/blocks/copper_lantern',
    'copper_torch': 'textures/blocks/copper_torch',
    'copper_trapdoor': 'textures/blocks/copper_trapdoor',
    'cracked_deepslate_bricks': 'textures/blocks/deepslate/cracked_deepslate_bricks',
    'cracked_deepslate_tiles': 'textures/blocks/deepslate/cracked_deepslate_tiles',
    'cracked_nether_bricks': 'textures/blocks/cracked_nether_bricks',
    'cracked_polished_blackstone_bricks': 'textures/blocks/cracked_polished_blackstone_bricks',
    'crafting_table_front': 'textures/blocks/crafting_table_front',
    'crafting_table_side': 'textures/blocks/crafting_table_side',
    'crafting_table_top': 'textures/blocks/crafting_table_top',
    'crimson_log_side': 'textures/blocks/huge_fungus/crimson_log_side',
    'crimson_log_top': 'textures/blocks/huge_fungus/crimson_log_top',
    'crimson_planks': 'textures/blocks/huge_fungus/crimson_planks',
    'crimson_trapdoor': 'textures/blocks/huge_fungus/crimson_trapdoor',
    'crying_obsidian': 'textures/blocks/crying_obsidian',
    'cut_copper': 'textures/blocks/cut_copper',
    'dark_oak_trapdoor': 'textures/blocks/dark_oak_trapdoor',
    'deepslate': 'textures/blocks/deepslate/deepslate',
    'deepslate_bricks': 'textures/blocks/deepslate/deepslate_bricks',
    'deepslate_tiles': 'textures/blocks/deepslate/deepslate_tiles',
    'deepslate_top': 'textures/blocks/deepslate/deepslate_top',
    'diamond_block': 'textures/blocks/diamond_block',
    'dirt': 'textures/blocks/dirt',
    'dirt_podzol_side': 'textures/blocks/dirt_podzol_side',
    'dirt_podzol_top': 'textures/blocks/dirt_podzol_top',
    'dirt_with_roots': 'textures/blocks/dirt_with_roots',
    'dispenser_front_horizontal': 'textures/blocks/dispenser_front_horizontal',
    'dispenser_front_vertical': 'textures/blocks/dispenser_front_vertical',
    'dried_kelp_side_a': 'textures/blocks/dried_kelp_side_a',
    'dried_kelp_side_b': 'textures/blocks/dried_kelp_side_b',
    'dried_kelp_top': 'textures/blocks/dried_kelp_top',
    'dripstone_block': 'textures/blocks/dripstone_block',
    'dropper_front_horizontal': 'textures/blocks/dropper_front_horizontal',
    'dropper_front_vertical': 'textures/blocks/dropper_front_vertical',
    'emerald_block': 'textures/blocks/emerald_block',
    'end_bricks': 'textures/blocks/end_bricks',
    'end_rod': 'textures/blocks/end_rod',
    'end_stone': 'textures/blocks/end_stone',
    'ender_chest_front': 'textures/blocks/ender_chest_front',
    'ender_chest_side': 'textures/blocks/ender_chest_side',
    'ender_chest_top': 'textures/blocks/ender_chest_top',
    'exposed_chiseled_copper': 'textures/blocks/exposed_chiseled_copper',
    'exposed_copper': 'textures/blocks/exposed_copper',
    'exposed_copper_bars': 'textures/blocks/exposed_copper_bars',
    'exposed_copper_bulb': 'textures/blocks/exposed_copper_bulb',
    'exposed_copper_chain1': 'textures/blocks/exposed_copper_chain1',
    'exposed_copper_chain2': 'textures/blocks/exposed_copper_chain2',
    'exposed_copper_grate': 'textures/blocks/exposed_copper_grate',
    'exposed_copper_lantern': 'textures/blocks/exposed_copper_lantern',
    'exposed_copper_trapdoor': 'textures/blocks/exposed_copper_trapdoor',
    'exposed_cut_copper': 'textures/blocks/exposed_cut_copper',
    'fletcher_table_side1': 'textures/blocks/fletcher_table_side1',
    'fletcher_table_side2': 'textures/blocks/fletcher_table_side2',
    'fletcher_table_top': 'textures/blocks/fletcher_table_top',
    'furnace_front_off': 'textures/blocks/furnace_front_off',
    'furnace_side': 'textures/blocks/furnace_side',
    'furnace_top': 'textures/blocks/furnace_top',
    'gilded_blackstone': 'textures/blocks/gilded_blackstone',
    'glass': 'textures/blocks/glass',
    'glass_black': 'textures/blocks/glass_black',
    'glass_blue': 'textures/blocks/glass_blue',
    'glass_brown': 'textures/blocks/glass_brown',
    'glass_cyan': 'textures/blocks/glass_cyan',
    'glass_gray': 'textures/blocks/glass_gray',
    'glass_green': 'textures/blocks/glass_green',
    'glass_light_blue': 'textures/blocks/glass_light_blue',
    'glass_lime': 'textures/blocks/glass_lime',
    'glass_magenta': 'textures/blocks/glass_magenta',
    'glass_orange': 'textures/blocks/glass_orange',
    'glass_pane_top': 'textures/blocks/glass_pane_top',
    'glass_pane_top_black': 'textures/blocks/glass_pane_top_black',
    'glass_pane_top_blue': 'textures/blocks/glass_pane_top_blue',
    'glass_pane_top_brown': 'textures/blocks/glass_pane_top_brown',
    'glass_pane_top_cyan': 'textures/blocks/glass_pane_top_cyan',
    'glass_pane_top_gray': 'textures/blocks/glass_pane_top_gray',
    'glass_pane_top_green': 'textures/blocks/glass_pane_top_green',
    'glass_pane_top_light_blue': 'textures/blocks/glass_pane_top_light_blue',
    'glass_pane_top_lime': 'textures/blocks/glass_pane_top_lime',
    'glass_pane_top_magenta': 'textures/blocks/glass_pane_top_magenta',
    'glass_pane_top_orange': 'textures/blocks/glass_pane_top_orange',
    'glass_pane_top_pink': 'textures/blocks/glass_pane_top_pink',
    'glass_pane_top_purple': 'textures/blocks/glass_pane_top_purple',
    'glass_pane_top_red': 'textures/blocks/glass_pane_top_red',
    'glass_pane_top_silver': 'textures/blocks/glass_pane_top_silver',
    'glass_pane_top_white': 'textures/blocks/glass_pane_top_white',
    'glass_pane_top_yellow': 'textures/blocks/glass_pane_top_yellow',
    'glass_pink': 'textures/blocks/glass_pink',
    'glass_purple': 'textures/blocks/glass_purple',
    'glass_red': 'textures/blocks/glass_red',
    'glass_silver': 'textures/blocks/glass_silver',
    'glass_white': 'textures/blocks/glass_white',
    'glass_yellow': 'textures/blocks/glass_yellow',
    'glazed_terracotta_black': 'textures/blocks/glazed_terracotta_black',
    'glazed_terracotta_blue': 'textures/blocks/glazed_terracotta_blue',
    'glazed_terracotta_brown': 'textures/blocks/glazed_terracotta_brown',
    'glazed_terracotta_cyan': 'textures/blocks/glazed_terracotta_cyan',
    'glazed_terracotta_gray': 'textures/blocks/glazed_terracotta_gray',
    'glazed_terracotta_green': 'textures/blocks/glazed_terracotta_green',
    'glazed_terracotta_light_blue': 'textures/blocks/glazed_terracotta_light_blue',
    'glazed_terracotta_lime': 'textures/blocks/glazed_terracotta_lime',
    'glazed_terracotta_magenta': 'textures/blocks/glazed_terracotta_magenta',
    'glazed_terracotta_orange': 'textures/blocks/glazed_terracotta_orange',
    'glazed_terracotta_pink': 'textures/blocks/glazed_terracotta_pink',
    'glazed_terracotta_purple': 'textures/blocks/glazed_terracotta_purple',
    'glazed_terracotta_red': 'textures/blocks/glazed_terracotta_red',
    'glazed_terracotta_white': 'textures/blocks/glazed_terracotta_white',
    'glazed_terracotta_yellow': 'textures/blocks/glazed_terracotta_yellow',
    'glowstone': 'textures/blocks/glowstone',
    'gold_block': 'textures/blocks/gold_block',
    'grass_carried': 'textures/blocks/grass_carried',
    'grass_side_carried': 'textures/blocks/grass_side_carried',
    'gravel': 'textures/blocks/gravel',
    'hardened_clay': 'textures/blocks/hardened_clay',
    'hardened_clay_stained_black': 'textures/blocks/hardened_clay_stained_black',
    'hardened_clay_stained_blue': 'textures/blocks/hardened_clay_stained_blue',
    'hardened_clay_stained_brown': 'textures/blocks/hardened_clay_stained_brown',
    'hardened_clay_stained_cyan': 'textures/blocks/hardened_clay_stained_cyan',
    'hardened_clay_stained_gray': 'textures/blocks/hardened_clay_stained_gray',
    'hardened_clay_stained_green': 'textures/blocks/hardened_clay_stained_green',
    'hardened_clay_stained_light_blue': 'textures/blocks/hardened_clay_stained_light_blue',
    'hardened_clay_stained_lime': 'textures/blocks/hardened_clay_stained_lime',
    'hardened_clay_stained_magenta': 'textures/blocks/hardened_clay_stained_magenta',
    'hardened_clay_stained_orange': 'textures/blocks/hardened_clay_stained_orange',
    'hardened_clay_stained_pink': 'textures/blocks/hardened_clay_stained_pink',
    'hardened_clay_stained_purple': 'textures/blocks/hardened_clay_stained_purple',
    'hardened_clay_stained_red': 'textures/blocks/hardened_clay_stained_red',
    'hardened_clay_stained_silver': 'textures/blocks/hardened_clay_stained_silver',
    'hardened_clay_stained_white': 'textures/blocks/hardened_clay_stained_white',
    'hardened_clay_stained_yellow': 'textures/blocks/hardened_clay_stained_yellow',
    'hay_block_side': 'textures/blocks/hay_block_side',
    'hay_block_top': 'textures/blocks/hay_block_top',
    'hopper_inside': 'textures/blocks/hopper_inside',
    'hopper_outside': 'textures/blocks/hopper_outside',
    'hopper_top': 'textures/blocks/hopper_top',
    'ice_packed': 'textures/blocks/ice_packed',
    'iron_bars': 'textures/blocks/iron_bars',
    'iron_block': 'textures/blocks/iron_block',
    'iron_trapdoor': 'textures/blocks/iron_trapdoor',
    'item_chain': 'textures/items/chain',
    'item_copper_chain': 'textures/items/copper_chain',
    'item_copper_lantern': 'textures/items/copper_lantern',
    'item_exposed_copper_chain': 'textures/items/exposed_copper_chain',
    'item_exposed_copper_lantern': 'textures/items/exposed_copper_lantern',
    'item_hopper': 'textures/items/hopper',
    'item_lantern': 'textures/items/lantern',
    'item_oxidized_copper_chain': 'textures/items/oxidized_copper_chain',
    'item_oxidized_copper_lantern': 'textures/items/oxidized_copper_lantern',
    'item_soul_lantern': 'textures/items/soul_lantern',
    'item_weathered_copper_chain': 'textures/items/weathered_copper_chain',
    'item_weathered_copper_lantern': 'textures/items/weathered_copper_lantern',
    'jungle_trapdoor': 'textures/blocks/jungle_trapdoor',
    'lantern': 'textures/blocks/lantern',
    'lapis_block': 'textures/blocks/lapis_block',
    'leaves_acacia_carried': 'textures/blocks/leaves_acacia_carried',
    'leaves_big_oak_carried': 'textures/blocks/leaves_big_oak_carried',
    'leaves_birch_carried': 'textures/blocks/leaves_birch_carried',
    'leaves_jungle_carried': 'textures/blocks/leaves_jungle_carried',
    'leaves_oak_carried': 'textures/blocks/leaves_oak_carried',
    'leaves_spruce_carried': 'textures/blocks/leaves_spruce_carried',
    'log_acacia': 'textures/blocks/log_acacia',
    'log_acacia_top': 'textures/blocks/log_acacia_top',
    'log_big_oak': 'textures/blocks/log_big_oak',
    'log_big_oak_top': 'textures/blocks/log_big_oak_top',
    'log_birch': 'textures/blocks/log_birch',
    'log_birch_top': 'textures/blocks/log_birch_top',
    'log_jungle': 'textures/blocks/log_jungle',
    'log_jungle_top': 'textures/blocks/log_jungle_top',
    'log_oak': 'textures/blocks/log_oak',
    'log_oak_top': 'textures/blocks/log_oak_top',
    'log_spruce': 'textures/blocks/log_spruce',
    'log_spruce_top': 'textures/blocks/log_spruce_top',
    'loom_bottom': 'textures/blocks/loom_bottom',
    'loom_front': 'textures/blocks/loom_front',
    'loom_side': 'textures/blocks/loom_side',
    'loom_top': 'textures/blocks/loom_top',
    'magma': 'textures/blocks/magma',
    'mangrove_leaves_carried': 'textures/blocks/mangrove_leaves_carried',
    'mangrove_log_side': 'textures/blocks/mangrove_log_side',
    'mangrove_log_top': 'textures/blocks/mangrove_log_top',
    'mangrove_planks': 'textures/blocks/mangrove_planks',
    'mangrove_trapdoor': 'textures/blocks/mangrove_trapdoor',
    'melon_side': 'textures/blocks/melon_side',
    'melon_top': 'textures/blocks/melon_top',
    'moss_block': 'textures/blocks/moss_block',
    'mud': 'textures/blocks/mud',
    'mud_bricks': 'textures/blocks/mud_bricks',
    'mycelium_side': 'textures/blocks/mycelium_side',
    'mycelium_top': 'textures/blocks/mycelium_top',
    'nether_brick': 'textures/blocks/nether_brick',
    'netherite_block': 'textures/blocks/netherite_block',
    'netherrack': 'textures/blocks/netherrack',
    'obsidian': 'textures/blocks/obsidian',
    'ochre_froglight_side': 'textures/blocks/ochre_froglight_side',
    'ochre_froglight_top': 'textures/blocks/ochre_froglight_top',
    'oxidized_chiseled_copper': 'textures/blocks/oxidized_chiseled_copper',
    'oxidized_copper': 'textures/blocks/oxidized_copper',
    'oxidized_copper_bars': 'textures/blocks/oxidized_copper_bars',
    'oxidized_copper_bulb': 'textures/blocks/oxidized_copper_bulb',
    'oxidized_copper_chain1': 'textures/blocks/oxidized_copper_chain1',
    'oxidized_copper_chain2': 'textures/blocks/oxidized_copper_chain2',
    'oxidized_copper_grate': 'textures/blocks/oxidized_copper_grate',
    'oxidized_copper_lantern': 'textures/blocks/oxidized_copper_lantern',
    'oxidized_copper_trapdoor': 'textures/blocks/oxidized_copper_trapdoor',
    'oxidized_cut_copper': 'textures/blocks/oxidized_cut_copper',
    'packed_ice_bricks': 'textures/blocks/packed_ice_bricks',
    'packed_mud': 'textures/blocks/packed_mud',
    'pale_moss_block': 'textures/blocks/pale_moss_block',
    'pale_oak_leaves': 'textures/blocks/pale_oak_leaves',
    'pale_oak_log_side': 'textures/blocks/pale_oak_log_side',
    'pale_oak_log_top': 'textures/blocks/pale_oak_log_top',
    'pale_oak_planks': 'textures/blocks/pale_oak_planks',
    'pale_oak_trapdoor': 'textures/blocks/pale_oak_trapdoor',
    'pearlescent_froglight_side': 'textures/blocks/pearlescent_froglight_side',
    'pearlescent_froglight_top': 'textures/blocks/pearlescent_froglight_top',
    'planks_acacia': 'textures/blocks/planks_acacia',
    'planks_big_oak': 'textures/blocks/planks_big_oak',
    'planks_birch': 'textures/blocks/planks_birch',
    'planks_jungle': 'textures/blocks/planks_jungle',
    'planks_oak': 'textures/blocks/planks_oak',
    'planks_spruce': 'textures/blocks/planks_spruce',
    'polished_basalt_side': 'textures/blocks/polished_basalt_side',
    'polished_basalt_top': 'textures/blocks/polished_basalt_top',
    'polished_blackstone': 'textures/blocks/polished_blackstone',
    'polished_blackstone_bricks': 'textures/blocks/polished_blackstone_bricks',
    'polished_calcite': 'textures/blocks/polished_calcite',
    'polished_calcite_bricks': 'textures/blocks/polished_calcite_bricks',
    'polished_calcite_slab_side': 'textures/blocks/polished_calcite_slab_side',
    'polished_cinnabar': 'textures/blocks/polished_cinnabar',
    'polished_deepslate': 'textures/blocks/deepslate/polished_deepslate',
    'polished_sulfur': 'textures/blocks/polished_sulfur',
    'polished_tuff': 'textures/blocks/polished_tuff',
    'poplar_log_side': 'textures/blocks/poplar_log_side',
    'poplar_log_top': 'textures/blocks/poplar_log_top',
    'poplar_planks': 'textures/blocks/poplar_planks',
    'poplar_trapdoor': 'textures/blocks/poplar_trapdoor',
    'prismarine_bricks': 'textures/blocks/prismarine_bricks',
    'prismarine_dark': 'textures/blocks/prismarine_dark',
    'prismarine_rough': 'textures/blocks/prismarine_rough',
    'pumpkin_face_off': 'textures/blocks/pumpkin_face_off',
    'pumpkin_side': 'textures/blocks/pumpkin_side',
    'pumpkin_top': 'textures/blocks/pumpkin_top',
    'purpur_block': 'textures/blocks/purpur_block',
    'purpur_pillar': 'textures/blocks/purpur_pillar',
    'purpur_pillar_top': 'textures/blocks/purpur_pillar_top',
    'quartz_block_bottom': 'textures/blocks/quartz_block_bottom',
    'quartz_block_chiseled': 'textures/blocks/quartz_block_chiseled',
    'quartz_block_chiseled_top': 'textures/blocks/quartz_block_chiseled_top',
    'quartz_block_lines': 'textures/blocks/quartz_block_lines',
    'quartz_block_lines_top': 'textures/blocks/quartz_block_lines_top',
    'quartz_block_side': 'textures/blocks/quartz_block_side',
    'quartz_block_top': 'textures/blocks/quartz_block_top',
    'quartz_bricks': 'textures/blocks/quartz_bricks',
    'rail_activator': 'textures/blocks/rail_activator',
    'rail_activator_powered': 'textures/blocks/rail_activator_powered',
    'rail_detector': 'textures/blocks/rail_detector',
    'rail_detector_powered': 'textures/blocks/rail_detector_powered',
    'rail_golden': 'textures/blocks/rail_golden',
    'rail_golden_powered': 'textures/blocks/rail_golden_powered',
    'rail_normal': 'textures/blocks/rail_normal',
    'rail_normal_turned': 'textures/blocks/rail_normal_turned',
    'red_nether_brick': 'textures/blocks/red_nether_brick',
    'red_sand': 'textures/blocks/red_sand',
    'red_sandstone_bottom': 'textures/blocks/red_sandstone_bottom',
    'red_sandstone_carved': 'textures/blocks/red_sandstone_carved',
    'red_sandstone_normal': 'textures/blocks/red_sandstone_normal',
    'red_sandstone_smooth': 'textures/blocks/red_sandstone_smooth',
    'red_sandstone_top': 'textures/blocks/red_sandstone_top',
    'redstone_block': 'textures/blocks/redstone_block',
    'redstone_lamp_off': 'textures/blocks/redstone_lamp_off',
    'redstone_torch_on': 'textures/blocks/redstone_torch_on',
    'resin_block': 'textures/blocks/resin_block',
    'resin_bricks': 'textures/blocks/resin_bricks',
    'sand': 'textures/blocks/sand',
    'sandstone_bottom': 'textures/blocks/sandstone_bottom',
    'sandstone_carved': 'textures/blocks/sandstone_carved',
    'sandstone_normal': 'textures/blocks/sandstone_normal',
    'sandstone_smooth': 'textures/blocks/sandstone_smooth',
    'sandstone_top': 'textures/blocks/sandstone_top',
    'sea_lantern': 'textures/blocks/sea_lantern',
    'shroomlight': 'textures/blocks/shroomlight',
    'shulker_top_undyed': 'textures/blocks/shulker_top_undyed',
    'smithing_table_bottom': 'textures/blocks/smithing_table_bottom',
    'smithing_table_front': 'textures/blocks/smithing_table_front',
    'smithing_table_side': 'textures/blocks/smithing_table_side',
    'smithing_table_top': 'textures/blocks/smithing_table_top',
    'smoker_bottom': 'textures/blocks/smoker_bottom',
    'smoker_front_off': 'textures/blocks/smoker_front_off',
    'smoker_side': 'textures/blocks/smoker_side',
    'smoker_top': 'textures/blocks/smoker_top',
    'smooth_basalt': 'textures/blocks/smooth_basalt',
    'snow': 'textures/blocks/snow',
    'snow_bricks': 'textures/blocks/snow_bricks',
    'soul_lantern': 'textures/blocks/soul_lantern',
    'soul_sand': 'textures/blocks/soul_sand',
    'soul_soil': 'textures/blocks/soul_soil',
    'soul_torch': 'textures/blocks/soul_torch',
    'sponge': 'textures/blocks/sponge',
    'spruce_trapdoor': 'textures/blocks/spruce_trapdoor',
    'stone': 'textures/blocks/stone',
    'stone_andesite': 'textures/blocks/stone_andesite',
    'stone_andesite_smooth': 'textures/blocks/stone_andesite_smooth',
    'stone_diorite': 'textures/blocks/stone_diorite',
    'stone_diorite_smooth': 'textures/blocks/stone_diorite_smooth',
    'stone_granite': 'textures/blocks/stone_granite',
    'stone_granite_smooth': 'textures/blocks/stone_granite_smooth',
    'stone_slab_side': 'textures/blocks/stone_slab_side',
    'stone_slab_top': 'textures/blocks/stone_slab_top',
    'stonebrick': 'textures/blocks/stonebrick',
    'stonebrick_carved': 'textures/blocks/stonebrick_carved',
    'stonebrick_cracked': 'textures/blocks/stonebrick_cracked',
    'stonebrick_mossy': 'textures/blocks/stonebrick_mossy',
    'stripped_acacia_log': 'textures/blocks/stripped_acacia_log',
    'stripped_acacia_log_top': 'textures/blocks/stripped_acacia_log_top',
    'stripped_bamboo_block': 'textures/blocks/stripped_bamboo_block',
    'stripped_bamboo_block_top': 'textures/blocks/stripped_bamboo_block_top',
    'stripped_birch_log': 'textures/blocks/stripped_birch_log',
    'stripped_birch_log_top': 'textures/blocks/stripped_birch_log_top',
    'stripped_cherry_log_side': 'textures/blocks/stripped_cherry_log_side',
    'stripped_cherry_log_top': 'textures/blocks/stripped_cherry_log_top',
    'stripped_crimson_stem_side': 'textures/blocks/huge_fungus/stripped_crimson_stem_side',
    'stripped_crimson_stem_top': 'textures/blocks/huge_fungus/stripped_crimson_stem_top',
    'stripped_dark_oak_log': 'textures/blocks/stripped_dark_oak_log',
    'stripped_dark_oak_log_top': 'textures/blocks/stripped_dark_oak_log_top',
    'stripped_jungle_log': 'textures/blocks/stripped_jungle_log',
    'stripped_jungle_log_top': 'textures/blocks/stripped_jungle_log_top',
    'stripped_mangrove_log_side': 'textures/blocks/stripped_mangrove_log_side',
    'stripped_mangrove_log_top': 'textures/blocks/stripped_mangrove_log_top',
    'stripped_oak_log': 'textures/blocks/stripped_oak_log',
    'stripped_oak_log_top': 'textures/blocks/stripped_oak_log_top',
    'stripped_pale_oak_log_side': 'textures/blocks/stripped_pale_oak_log_side',
    'stripped_pale_oak_log_top': 'textures/blocks/stripped_pale_oak_log_top',
    'stripped_poplar_log_side': 'textures/blocks/stripped_poplar_log_side',
    'stripped_poplar_log_top': 'textures/blocks/stripped_poplar_log_top',
    'stripped_spruce_log': 'textures/blocks/stripped_spruce_log',
    'stripped_spruce_log_top': 'textures/blocks/stripped_spruce_log_top',
    'stripped_warped_stem_side': 'textures/blocks/huge_fungus/stripped_warped_stem_side',
    'stripped_warped_stem_top': 'textures/blocks/huge_fungus/stripped_warped_stem_top',
    'sulfur': 'textures/blocks/sulfur',
    'sulfur_bricks': 'textures/blocks/sulfur_bricks',
    'tinted_glass': 'textures/blocks/tinted_glass',
    'torch_on': 'textures/blocks/torch_on',
    'trapdoor': 'textures/blocks/trapdoor',
    'trapped_chest_front': 'textures/blocks/trapped_chest_front',
    'tuff': 'textures/blocks/tuff',
    'tuff_bricks': 'textures/blocks/tuff_bricks',
    'verdant_froglight_side': 'textures/blocks/verdant_froglight_side',
    'verdant_froglight_top': 'textures/blocks/verdant_froglight_top',
    'warped_planks': 'textures/blocks/huge_fungus/warped_planks',
    'warped_stem_side': 'textures/blocks/huge_fungus/warped_stem_side',
    'warped_stem_top': 'textures/blocks/huge_fungus/warped_stem_top',
    'warped_trapdoor': 'textures/blocks/huge_fungus/warped_trapdoor',
    'weathered_chiseled_copper': 'textures/blocks/weathered_chiseled_copper',
    'weathered_copper': 'textures/blocks/weathered_copper',
    'weathered_copper_bars': 'textures/blocks/weathered_copper_bars',
    'weathered_copper_bulb': 'textures/blocks/weathered_copper_bulb',
    'weathered_copper_chain1': 'textures/blocks/weathered_copper_chain1',
    'weathered_copper_chain2': 'textures/blocks/weathered_copper_chain2',
    'weathered_copper_grate': 'textures/blocks/weathered_copper_grate',
    'weathered_copper_lantern': 'textures/blocks/weathered_copper_lantern',
    'weathered_copper_trapdoor': 'textures/blocks/weathered_copper_trapdoor',
    'weathered_cut_copper': 'textures/blocks/weathered_cut_copper',
    'wool_colored_black': 'textures/blocks/wool_colored_black',
    'wool_colored_blue': 'textures/blocks/wool_colored_blue',
    'wool_colored_brown': 'textures/blocks/wool_colored_brown',
    'wool_colored_cyan': 'textures/blocks/wool_colored_cyan',
    'wool_colored_gray': 'textures/blocks/wool_colored_gray',
    'wool_colored_green': 'textures/blocks/wool_colored_green',
    'wool_colored_light_blue': 'textures/blocks/wool_colored_light_blue',
    'wool_colored_lime': 'textures/blocks/wool_colored_lime',
    'wool_colored_magenta': 'textures/blocks/wool_colored_magenta',
    'wool_colored_orange': 'textures/blocks/wool_colored_orange',
    'wool_colored_pink': 'textures/blocks/wool_colored_pink',
    'wool_colored_purple': 'textures/blocks/wool_colored_purple',
    'wool_colored_red': 'textures/blocks/wool_colored_red',
    'wool_colored_silver': 'textures/blocks/wool_colored_silver',
    'wool_colored_white': 'textures/blocks/wool_colored_white',
    'wool_colored_yellow': 'textures/blocks/wool_colored_yellow',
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
    # --- STONE ---
    BlockDef('minecraft:stone', 'Stone', 'STONE', 'CUBE', 'NONE', (0.492, 0.492, 0.492, 1.0), _U('stone')),
    BlockDef('minecraft:cobblestone', 'Cobblestone', 'STONE', 'CUBE', 'NONE', (0.501, 0.499, 0.5, 1.0), _U('cobblestone')),
    BlockDef('minecraft:mossy_cobblestone', 'Mossy Cobblestone', 'STONE', 'CUBE', 'NONE', (0.432, 0.465, 0.372, 1.0), _U('cobblestone_mossy')),
    BlockDef('minecraft:smooth_stone', 'Smooth Stone', 'STONE', 'CUBE', 'NONE', (0.622, 0.622, 0.622, 1.0), _U('stone_slab_top')),
    BlockDef('minecraft:stone_bricks', 'Stone Bricks', 'STONE', 'CUBE', 'NONE', (0.48, 0.478, 0.48, 1.0), _U('stonebrick')),
    BlockDef('minecraft:mossy_stone_bricks', 'Mossy Stone Bricks', 'STONE', 'CUBE', 'NONE', (0.453, 0.475, 0.412, 1.0), _U('stonebrick_mossy')),
    BlockDef('minecraft:cracked_stone_bricks', 'Cracked Stone Bricks', 'STONE', 'CUBE', 'NONE', (0.464, 0.461, 0.464, 1.0), _U('stonebrick_cracked')),
    BlockDef('minecraft:chiseled_stone_bricks', 'Chiseled Stone Bricks', 'STONE', 'CUBE', 'NONE', (0.47, 0.466, 0.47, 1.0), _U('stonebrick_carved')),
    BlockDef('minecraft:granite', 'Granite', 'STONE', 'CUBE', 'NONE', (0.586, 0.405, 0.337, 1.0), _U('stone_granite')),
    BlockDef('minecraft:polished_granite', 'Polished Granite', 'STONE', 'CUBE', 'NONE', (0.604, 0.419, 0.35, 1.0), _U('stone_granite_smooth')),
    BlockDef('minecraft:diorite', 'Diorite', 'STONE', 'CUBE', 'NONE', (0.74, 0.739, 0.741, 1.0), _U('stone_diorite')),
    BlockDef('minecraft:polished_diorite', 'Polished Diorite', 'STONE', 'CUBE', 'NONE', (0.757, 0.757, 0.763, 1.0), _U('stone_diorite_smooth')),
    BlockDef('minecraft:andesite', 'Andesite', 'STONE', 'CUBE', 'NONE', (0.534, 0.534, 0.536, 1.0), _U('stone_andesite')),
    BlockDef('minecraft:polished_andesite', 'Polished Andesite', 'STONE', 'CUBE', 'NONE', (0.519, 0.528, 0.525, 1.0), _U('stone_andesite_smooth')),
    BlockDef('minecraft:calcite', 'Calcite', 'STONE', 'CUBE', 'NONE', (0.876, 0.88, 0.865, 1.0), _U('calcite')),
    BlockDef('minecraft:polished_calcite', 'Polished Calcite', 'STONE', 'CUBE', 'NONE', (0.853, 0.856, 0.851, 1.0), _U('polished_calcite')),
    BlockDef('minecraft:polished_calcite_bricks', 'Polished Calcite Bricks', 'STONE', 'CUBE', 'NONE', (0.833, 0.836, 0.835, 1.0), _U('polished_calcite_bricks')),
    BlockDef('minecraft:tuff', 'Tuff', 'STONE', 'CUBE', 'NONE', (0.424, 0.428, 0.402, 1.0), _U('tuff')),
    BlockDef('minecraft:polished_tuff', 'Polished Tuff', 'STONE', 'CUBE', 'NONE', (0.383, 0.408, 0.392, 1.0), _U('polished_tuff')),
    BlockDef('minecraft:tuff_bricks', 'Tuff Bricks', 'STONE', 'CUBE', 'NONE', (0.385, 0.402, 0.374, 1.0), _U('tuff_bricks')),
    BlockDef('minecraft:chiseled_tuff', 'Chiseled Tuff', 'STONE', 'CUBE', 'NONE', (0.35, 0.37, 0.34, 1.0), _COL('chiseled_tuff_top', 'chiseled_tuff')),
    BlockDef('minecraft:chiseled_tuff_bricks', 'Chiseled Tuff Bricks', 'STONE', 'CUBE', 'NONE', (0.388, 0.405, 0.375, 1.0), _COL('chiseled_tuff_bricks_top', 'chiseled_tuff_bricks')),
    BlockDef('minecraft:deepslate', 'Deepslate', 'STONE', 'PILLAR', 'PILLAR', (0.314, 0.314, 0.324, 1.0), _COL('deepslate_top', 'deepslate')),
    BlockDef('minecraft:cobbled_deepslate', 'Cobbled Deepslate', 'STONE', 'CUBE', 'NONE', (0.303, 0.303, 0.316, 1.0), _U('cobbled_deepslate')),
    BlockDef('minecraft:polished_deepslate', 'Polished Deepslate', 'STONE', 'CUBE', 'NONE', (0.284, 0.285, 0.287, 1.0), _U('polished_deepslate')),
    BlockDef('minecraft:deepslate_bricks', 'Deepslate Bricks', 'STONE', 'CUBE', 'NONE', (0.278, 0.278, 0.28, 1.0), _U('deepslate_bricks')),
    BlockDef('minecraft:cracked_deepslate_bricks', 'Cracked Deepslate Bricks', 'STONE', 'CUBE', 'NONE', (0.255, 0.255, 0.256, 1.0), _U('cracked_deepslate_bricks')),
    BlockDef('minecraft:deepslate_tiles', 'Deepslate Tiles', 'STONE', 'CUBE', 'NONE', (0.215, 0.215, 0.216, 1.0), _U('deepslate_tiles')),
    BlockDef('minecraft:cracked_deepslate_tiles', 'Cracked Deepslate Tiles', 'STONE', 'CUBE', 'NONE', (0.206, 0.206, 0.207, 1.0), _U('cracked_deepslate_tiles')),
    BlockDef('minecraft:chiseled_deepslate', 'Chiseled Deepslate', 'STONE', 'CUBE', 'NONE', (0.213, 0.213, 0.215, 1.0), _U('chiseled_deepslate')),
    BlockDef('minecraft:blackstone', 'Blackstone', 'STONE', 'CUBE', 'NONE', (0.166, 0.139, 0.16, 1.0), _COL('blackstone_top', 'blackstone')),
    BlockDef('minecraft:polished_blackstone', 'Polished Blackstone', 'STONE', 'CUBE', 'NONE', (0.209, 0.191, 0.223, 1.0), _U('polished_blackstone')),
    BlockDef('minecraft:chiseled_polished_blackstone', 'Chiseled Polished Blackstone', 'STONE', 'CUBE', 'NONE', (0.212, 0.191, 0.223, 1.0), _U('chiseled_polished_blackstone')),
    BlockDef('minecraft:polished_blackstone_bricks', 'Polished Blackstone Bricks', 'STONE', 'CUBE', 'NONE', (0.189, 0.167, 0.195, 1.0), _U('polished_blackstone_bricks')),
    BlockDef('minecraft:cracked_polished_blackstone_bricks', 'Cracked Polished Blackstone Bricks', 'STONE', 'CUBE', 'NONE', (0.173, 0.148, 0.172, 1.0), _U('cracked_polished_blackstone_bricks')),
    BlockDef('minecraft:gilded_blackstone', 'Gilded Blackstone', 'STONE', 'CUBE', 'NONE', (0.218, 0.168, 0.15, 1.0), _U('gilded_blackstone')),
    BlockDef('minecraft:smooth_basalt', 'Smooth Basalt', 'STONE', 'CUBE', 'NONE', (0.285, 0.284, 0.307, 1.0), _U('smooth_basalt')),
    BlockDef('minecraft:brick_block', 'Bricks', 'STONE', 'CUBE', 'NONE', (0.592, 0.383, 0.326, 1.0), _U('brick')),
    BlockDef('minecraft:packed_mud', 'Packed Mud', 'STONE', 'CUBE', 'NONE', (0.559, 0.419, 0.313, 1.0), _U('packed_mud')),
    BlockDef('minecraft:mud_bricks', 'Mud Bricks', 'STONE', 'CUBE', 'NONE', (0.538, 0.407, 0.31, 1.0), _U('mud_bricks')),
    BlockDef('minecraft:resin_bricks', 'Resin Bricks', 'STONE', 'CUBE', 'NONE', (0.807, 0.347, 0.095, 1.0), _U('resin_bricks')),
    BlockDef('minecraft:chiseled_resin_bricks', 'Chiseled Resin Bricks', 'STONE', 'CUBE', 'NONE', (0.787, 0.33, 0.097, 1.0), _U('chiseled_resin_bricks')),
    BlockDef('minecraft:resin_block', 'Resin Block', 'STONE', 'CUBE', 'NONE', (0.852, 0.389, 0.1, 1.0), _U('resin_block')),
    BlockDef('minecraft:cinnabar', 'Cinnabar', 'STONE', 'CUBE', 'NONE', (0.595, 0.324, 0.307, 1.0), _U('cinnabar')),
    BlockDef('minecraft:polished_cinnabar', 'Polished Cinnabar', 'STONE', 'CUBE', 'NONE', (0.598, 0.226, 0.216, 1.0), _U('polished_cinnabar')),
    BlockDef('minecraft:cinnabar_bricks', 'Cinnabar Bricks', 'STONE', 'CUBE', 'NONE', (0.581, 0.218, 0.21, 1.0), _U('cinnabar_bricks')),
    BlockDef('minecraft:chiseled_cinnabar', 'Chiseled Cinnabar', 'STONE', 'CUBE', 'NONE', (0.575, 0.217, 0.216, 1.0), _U('chiseled_cinnabar')),
    BlockDef('minecraft:sulfur', 'Sulfur', 'STONE', 'CUBE', 'NONE', (0.744, 0.688, 0.4, 1.0), _U('sulfur')),
    BlockDef('minecraft:polished_sulfur', 'Polished Sulfur', 'STONE', 'CUBE', 'NONE', (0.737, 0.668, 0.358, 1.0), _U('polished_sulfur')),
    BlockDef('minecraft:sulfur_bricks', 'Sulfur Bricks', 'STONE', 'CUBE', 'NONE', (0.732, 0.657, 0.358, 1.0), _U('sulfur_bricks')),
    BlockDef('minecraft:chiseled_sulfur', 'Chiseled Sulfur', 'STONE', 'CUBE', 'NONE', (0.734, 0.665, 0.359, 1.0), _U('chiseled_sulfur')),
    BlockDef('minecraft:sandstone', 'Sandstone', 'STONE', 'CUBE', 'NONE', (0.849, 0.797, 0.611, 1.0), _TBS('sandstone_top', 'sandstone_bottom', 'sandstone_normal')),
    BlockDef('minecraft:smooth_sandstone', 'Smooth Sandstone', 'STONE', 'CUBE', 'NONE', (0.878, 0.84, 0.668, 1.0), _U('sandstone_top')),
    BlockDef('minecraft:cut_sandstone', 'Cut Sandstone', 'STONE', 'CUBE', 'NONE', (0.854, 0.81, 0.627, 1.0), _COL('sandstone_top', 'sandstone_smooth')),
    BlockDef('minecraft:chiseled_sandstone', 'Chiseled Sandstone', 'STONE', 'CUBE', 'NONE', (0.848, 0.796, 0.609, 1.0), _COL('sandstone_top', 'sandstone_carved')),
    BlockDef('minecraft:red_sandstone', 'Red Sandstone', 'STONE', 'CUBE', 'NONE', (0.732, 0.39, 0.114, 1.0), _TBS('red_sandstone_top', 'red_sandstone_bottom', 'red_sandstone_normal')),
    BlockDef('minecraft:smooth_red_sandstone', 'Smooth Red Sandstone', 'STONE', 'CUBE', 'NONE', (0.711, 0.384, 0.123, 1.0), _U('red_sandstone_top')),
    BlockDef('minecraft:cut_red_sandstone', 'Cut Red Sandstone', 'STONE', 'CUBE', 'NONE', (0.742, 0.399, 0.125, 1.0), _COL('red_sandstone_top', 'red_sandstone_smooth')),
    BlockDef('minecraft:chiseled_red_sandstone', 'Chiseled Red Sandstone', 'STONE', 'CUBE', 'NONE', (0.718, 0.38, 0.108, 1.0), _COL('red_sandstone_top', 'red_sandstone_carved')),
    BlockDef('minecraft:quartz_block', 'Quartz Block', 'STONE', 'PILLAR', 'PILLAR', (0.925, 0.902, 0.874, 1.0), _COL('quartz_block_top', 'quartz_block_side')),
    BlockDef('minecraft:smooth_quartz', 'Smooth Quartz', 'STONE', 'PILLAR', 'PILLAR', (0.929, 0.903, 0.878, 1.0), _U('quartz_block_bottom')),
    BlockDef('minecraft:quartz_bricks', 'Quartz Bricks', 'STONE', 'CUBE', 'NONE', (0.92, 0.899, 0.87, 1.0), _U('quartz_bricks')),
    BlockDef('minecraft:chiseled_quartz_block', 'Chiseled Quartz', 'STONE', 'PILLAR', 'PILLAR', (0.909, 0.89, 0.855, 1.0), _COL('quartz_block_chiseled_top', 'quartz_block_chiseled')),
    BlockDef('minecraft:prismarine', 'Prismarine', 'STONE', 'CUBE', 'NONE', (0.386, 0.636, 0.572, 1.0), _U('prismarine_rough')),
    BlockDef('minecraft:prismarine_bricks', 'Prismarine Bricks', 'STONE', 'CUBE', 'NONE', (0.389, 0.673, 0.621, 1.0), _U('prismarine_bricks')),
    BlockDef('minecraft:dark_prismarine', 'Dark Prismarine', 'STONE', 'CUBE', 'NONE', (0.203, 0.359, 0.298, 1.0), _U('prismarine_dark')),
    BlockDef('minecraft:nether_brick', 'Nether Bricks', 'STONE', 'CUBE', 'NONE', (0.174, 0.086, 0.102, 1.0), _U('nether_brick')),
    BlockDef('minecraft:cracked_nether_bricks', 'Cracked Nether Bricks', 'STONE', 'CUBE', 'NONE', (0.158, 0.079, 0.094, 1.0), _U('cracked_nether_bricks')),
    BlockDef('minecraft:chiseled_nether_bricks', 'Chiseled Nether Bricks', 'STONE', 'CUBE', 'NONE', (0.18, 0.09, 0.107, 1.0), _U('chiseled_nether_bricks')),
    BlockDef('minecraft:red_nether_brick', 'Red Nether Bricks', 'STONE', 'CUBE', 'NONE', (0.273, 0.028, 0.035, 1.0), _U('red_nether_brick')),
    BlockDef('minecraft:end_stone', 'End Stone', 'STONE', 'CUBE', 'NONE', (0.861, 0.874, 0.621, 1.0), _U('end_stone')),
    BlockDef('minecraft:end_bricks', 'End Stone Bricks', 'STONE', 'CUBE', 'NONE', (0.857, 0.879, 0.636, 1.0), _U('end_bricks')),
    BlockDef('minecraft:purpur_block', 'Purpur Block', 'STONE', 'PILLAR', 'PILLAR', (0.666, 0.494, 0.665, 1.0), _U('purpur_block')),
    BlockDef('minecraft:packed_ice', 'Packed Ice', 'STONE', 'CUBE', 'NONE', (0.555, 0.706, 0.982, 1.0), _U('ice_packed')),
    BlockDef('minecraft:blue_ice', 'Blue Ice', 'STONE', 'CUBE', 'NONE', (0.455, 0.657, 0.992, 1.0), _U('blue_ice')),
    BlockDef('minecraft:packed_ice_bricks', 'Packed Ice Bricks', 'STONE', 'CUBE', 'NONE', (0.522, 0.649, 0.931, 1.0), _U('packed_ice_bricks')),
    BlockDef('minecraft:snow', 'Snow', 'STONE', 'CUBE', 'NONE', (0.977, 0.997, 0.997, 1.0), _U('snow')),
    BlockDef('minecraft:snow_bricks', 'Snow Bricks', 'STONE', 'CUBE', 'NONE', (0.935, 0.976, 0.975, 1.0), _U('snow_bricks')),
    BlockDef('minecraft:copper_block', 'Copper Block', 'STONE', 'CUBE', 'NONE', (0.755, 0.422, 0.313, 1.0), _U('copper_block')),
    BlockDef('minecraft:exposed_copper', 'Exposed Copper', 'STONE', 'CUBE', 'NONE', (0.632, 0.493, 0.408, 1.0), _U('exposed_copper')),
    BlockDef('minecraft:weathered_copper', 'Weathered Copper', 'STONE', 'CUBE', 'NONE', (0.425, 0.6, 0.433, 1.0), _U('weathered_copper')),
    BlockDef('minecraft:oxidized_copper', 'Oxidized Copper', 'STONE', 'CUBE', 'NONE', (0.323, 0.638, 0.521, 1.0), _U('oxidized_copper')),
    BlockDef('minecraft:cut_copper', 'Cut Copper', 'STONE', 'CUBE', 'NONE', (0.75, 0.419, 0.316, 1.0), _U('cut_copper')),
    BlockDef('minecraft:exposed_cut_copper', 'Exposed Cut Copper', 'STONE', 'CUBE', 'NONE', (0.607, 0.477, 0.397, 1.0), _U('exposed_cut_copper')),
    BlockDef('minecraft:weathered_cut_copper', 'Weathered Cut Copper', 'STONE', 'CUBE', 'NONE', (0.429, 0.57, 0.422, 1.0), _U('weathered_cut_copper')),
    BlockDef('minecraft:oxidized_cut_copper', 'Oxidized Cut Copper', 'STONE', 'CUBE', 'NONE', (0.313, 0.602, 0.496, 1.0), _U('oxidized_cut_copper')),
    BlockDef('minecraft:chiseled_copper', 'Chiseled Copper', 'STONE', 'CUBE', 'NONE', (0.722, 0.395, 0.29, 1.0), _U('chiseled_copper')),
    BlockDef('minecraft:exposed_chiseled_copper', 'Exposed Chiseled Copper', 'STONE', 'CUBE', 'NONE', (0.606, 0.468, 0.395, 1.0), _U('exposed_chiseled_copper')),
    BlockDef('minecraft:weathered_chiseled_copper', 'Weathered Chiseled Copper', 'STONE', 'CUBE', 'NONE', (0.411, 0.592, 0.436, 1.0), _U('weathered_chiseled_copper')),
    BlockDef('minecraft:oxidized_chiseled_copper', 'Oxidized Chiseled Copper', 'STONE', 'CUBE', 'NONE', (0.328, 0.635, 0.519, 1.0), _U('oxidized_chiseled_copper')),
    BlockDef('minecraft:iron_block', 'Iron Block', 'STONE', 'CUBE', 'NONE', (0.863, 0.863, 0.863, 1.0), _U('iron_block')),
    BlockDef('minecraft:gold_block', 'Gold Block', 'STONE', 'CUBE', 'NONE', (0.966, 0.817, 0.242, 1.0), _U('gold_block')),
    BlockDef('minecraft:netherite_block', 'Netherite Block', 'STONE', 'CUBE', 'NONE', (0.261, 0.241, 0.251, 1.0), _U('netherite_block')),
    BlockDef('minecraft:diamond_block', 'Diamond Block', 'STONE', 'CUBE', 'NONE', (0.385, 0.93, 0.895, 1.0), _U('diamond_block')),
    BlockDef('minecraft:emerald_block', 'Emerald Block', 'STONE', 'CUBE', 'NONE', (0.166, 0.798, 0.344, 1.0), _U('emerald_block')),
    BlockDef('minecraft:lapis_block', 'Lapis Block', 'STONE', 'CUBE', 'NONE', (0.12, 0.264, 0.549, 1.0), _U('lapis_block')),
    BlockDef('minecraft:redstone_block', 'Redstone Block', 'STONE', 'CUBE', 'NONE', (0.688, 0.097, 0.02, 1.0), _U('redstone_block')),
    BlockDef('minecraft:coal_block', 'Coal Block', 'STONE', 'CUBE', 'NONE', (0.063, 0.062, 0.062, 1.0), _U('coal_block')),
    BlockDef('minecraft:amethyst_block', 'Amethyst Block', 'STONE', 'CUBE', 'NONE', (0.525, 0.384, 0.75, 1.0), _U('amethyst_block')),
    BlockDef('minecraft:dripstone_block', 'Dripstone Block', 'STONE', 'CUBE', 'NONE', (0.527, 0.422, 0.363, 1.0), _U('dripstone_block')),
    BlockDef('minecraft:obsidian', 'Obsidian', 'STONE', 'CUBE', 'NONE', (0.059, 0.042, 0.096, 1.0), _U('obsidian')),
    BlockDef('minecraft:crying_obsidian', 'Crying Obsidian', 'STONE', 'CUBE', 'NONE', (0.128, 0.04, 0.237, 1.0), _U('crying_obsidian')),
    BlockDef('minecraft:bedrock', 'Bedrock', 'STONE', 'CUBE', 'NONE', (0.334, 0.334, 0.334, 1.0), _U('bedrock')),
    BlockDef('minecraft:sand', 'Sand', 'STONE', 'CUBE', 'NONE', (0.859, 0.813, 0.64, 1.0), _U('sand')),
    BlockDef('minecraft:red_sand', 'Red Sand', 'STONE', 'CUBE', 'NONE', (0.748, 0.404, 0.13, 1.0), _U('red_sand')),
    BlockDef('minecraft:gravel', 'Gravel', 'STONE', 'CUBE', 'NONE', (0.517, 0.5, 0.496, 1.0), _U('gravel')),
    BlockDef('minecraft:clay', 'Clay', 'STONE', 'CUBE', 'NONE', (0.63, 0.653, 0.704, 1.0), _U('clay')),
    BlockDef('minecraft:quartz_pillar', 'Quartz Pillar', 'STONE', 'PILLAR', 'PILLAR', (0.924, 0.905, 0.878, 1.0), _COL('quartz_block_lines_top', 'quartz_block_lines')),
    BlockDef('minecraft:purpur_pillar', 'Purpur Pillar', 'STONE', 'PILLAR', 'PILLAR', (0.674, 0.508, 0.673, 1.0), _COL('purpur_pillar_top', 'purpur_pillar')),
    BlockDef('minecraft:calcite_pillar', 'Calcite Pillar', 'STONE', 'PILLAR', 'PILLAR', (0.85, 0.853, 0.846, 1.0), _COL('calcite_pillar_top', 'calcite_pillar_side')),
    BlockDef('minecraft:basalt', 'Basalt', 'STONE', 'PILLAR', 'PILLAR', (0.287, 0.284, 0.306, 1.0), _COL('basalt_top', 'basalt_side')),
    BlockDef('minecraft:polished_basalt', 'Polished Basalt', 'STONE', 'PILLAR', 'PILLAR', (0.347, 0.346, 0.359, 1.0), _COL('polished_basalt_top', 'polished_basalt_side')),
    BlockDef('minecraft:copper_grate', 'Copper Grate', 'STONE', 'CUBE', 'NONE', (0.753, 0.422, 0.311, 1.0), _U('copper_grate'), alpha_mode='CUTOUT'),
    BlockDef('minecraft:exposed_copper_grate', 'Exposed Copper Grate', 'STONE', 'CUBE', 'NONE', (0.635, 0.494, 0.41, 1.0), _U('exposed_copper_grate'), alpha_mode='CUTOUT'),
    BlockDef('minecraft:weathered_copper_grate', 'Weathered Copper Grate', 'STONE', 'CUBE', 'NONE', (0.417, 0.6, 0.435, 1.0), _U('weathered_copper_grate'), alpha_mode='CUTOUT'),
    BlockDef('minecraft:oxidized_copper_grate', 'Oxidized Copper Grate', 'STONE', 'CUBE', 'NONE', (0.322, 0.632, 0.515, 1.0), _U('oxidized_copper_grate'), alpha_mode='CUTOUT'),
    # --- WOOD ---
    BlockDef('minecraft:oak_planks', 'Oak Planks', 'WOOD', 'CUBE', 'NONE', (0.636, 0.513, 0.308, 1.0), _U('planks_oak')),
    BlockDef('minecraft:oak_log', 'Oak Log', 'WOOD', 'PILLAR', 'PILLAR', (0.428, 0.334, 0.199, 1.0), _COL('log_oak_top', 'log_oak')),
    BlockDef('minecraft:stripped_oak_log', 'Stripped Oak Log', 'WOOD', 'PILLAR', 'PILLAR', (0.696, 0.565, 0.337, 1.0), _COL('stripped_oak_log_top', 'stripped_oak_log')),
    BlockDef('minecraft:oak_wood', 'Oak Wood', 'WOOD', 'PILLAR', 'PILLAR', (0.428, 0.334, 0.199, 1.0), _U('log_oak')),
    BlockDef('minecraft:stripped_oak_wood', 'Stripped Oak Wood', 'WOOD', 'PILLAR', 'PILLAR', (0.696, 0.565, 0.337, 1.0), _U('stripped_oak_log')),
    BlockDef('minecraft:spruce_planks', 'Spruce Planks', 'WOOD', 'CUBE', 'NONE', (0.451, 0.333, 0.19, 1.0), _U('planks_spruce')),
    BlockDef('minecraft:spruce_log', 'Spruce Log', 'WOOD', 'PILLAR', 'PILLAR', (0.231, 0.148, 0.066, 1.0), _COL('log_spruce_top', 'log_spruce')),
    BlockDef('minecraft:stripped_spruce_log', 'Stripped Spruce Log', 'WOOD', 'PILLAR', 'PILLAR', (0.454, 0.353, 0.206, 1.0), _COL('stripped_spruce_log_top', 'stripped_spruce_log')),
    BlockDef('minecraft:spruce_wood', 'Spruce Wood', 'WOOD', 'PILLAR', 'PILLAR', (0.231, 0.148, 0.066, 1.0), _U('log_spruce')),
    BlockDef('minecraft:stripped_spruce_wood', 'Stripped Spruce Wood', 'WOOD', 'PILLAR', 'PILLAR', (0.454, 0.353, 0.206, 1.0), _U('stripped_spruce_log')),
    BlockDef('minecraft:birch_planks', 'Birch Planks', 'WOOD', 'CUBE', 'NONE', (0.755, 0.687, 0.475, 1.0), _U('planks_birch')),
    BlockDef('minecraft:birch_log', 'Birch Log', 'WOOD', 'PILLAR', 'PILLAR', (0.849, 0.843, 0.825, 1.0), _COL('log_birch_top', 'log_birch')),
    BlockDef('minecraft:stripped_birch_log', 'Stripped Birch Log', 'WOOD', 'PILLAR', 'PILLAR', (0.773, 0.69, 0.464, 1.0), _COL('stripped_birch_log_top', 'stripped_birch_log')),
    BlockDef('minecraft:birch_wood', 'Birch Wood', 'WOOD', 'PILLAR', 'PILLAR', (0.849, 0.843, 0.825, 1.0), _U('log_birch')),
    BlockDef('minecraft:stripped_birch_wood', 'Stripped Birch Wood', 'WOOD', 'PILLAR', 'PILLAR', (0.773, 0.69, 0.464, 1.0), _U('stripped_birch_log')),
    BlockDef('minecraft:jungle_planks', 'Jungle Planks', 'WOOD', 'CUBE', 'NONE', (0.629, 0.452, 0.317, 1.0), _U('planks_jungle')),
    BlockDef('minecraft:jungle_log', 'Jungle Log', 'WOOD', 'PILLAR', 'PILLAR', (0.334, 0.267, 0.099, 1.0), _COL('log_jungle_top', 'log_jungle')),
    BlockDef('minecraft:stripped_jungle_log', 'Stripped Jungle Log', 'WOOD', 'PILLAR', 'PILLAR', (0.673, 0.521, 0.332, 1.0), _COL('stripped_jungle_log_top', 'stripped_jungle_log')),
    BlockDef('minecraft:jungle_wood', 'Jungle Wood', 'WOOD', 'PILLAR', 'PILLAR', (0.334, 0.267, 0.099, 1.0), _U('log_jungle')),
    BlockDef('minecraft:stripped_jungle_wood', 'Stripped Jungle Wood', 'WOOD', 'PILLAR', 'PILLAR', (0.673, 0.521, 0.332, 1.0), _U('stripped_jungle_log')),
    BlockDef('minecraft:acacia_planks', 'Acacia Planks', 'WOOD', 'CUBE', 'NONE', (0.659, 0.354, 0.197, 1.0), _U('planks_acacia')),
    BlockDef('minecraft:acacia_log', 'Acacia Log', 'WOOD', 'PILLAR', 'PILLAR', (0.405, 0.379, 0.341, 1.0), _COL('log_acacia_top', 'log_acacia')),
    BlockDef('minecraft:stripped_acacia_log', 'Stripped Acacia Log', 'WOOD', 'PILLAR', 'PILLAR', (0.685, 0.364, 0.234, 1.0), _COL('stripped_acacia_log_top', 'stripped_acacia_log')),
    BlockDef('minecraft:acacia_wood', 'Acacia Wood', 'WOOD', 'PILLAR', 'PILLAR', (0.405, 0.379, 0.341, 1.0), _U('log_acacia')),
    BlockDef('minecraft:stripped_acacia_wood', 'Stripped Acacia Wood', 'WOOD', 'PILLAR', 'PILLAR', (0.685, 0.364, 0.234, 1.0), _U('stripped_acacia_log')),
    BlockDef('minecraft:dark_oak_planks', 'Dark Oak Planks', 'WOOD', 'CUBE', 'NONE', (0.261, 0.169, 0.079, 1.0), _U('planks_big_oak')),
    BlockDef('minecraft:dark_oak_log', 'Dark Oak Log', 'WOOD', 'PILLAR', 'PILLAR', (0.237, 0.183, 0.103, 1.0), _COL('log_big_oak_top', 'log_big_oak')),
    BlockDef('minecraft:stripped_dark_oak_log', 'Stripped Dark Oak Log', 'WOOD', 'PILLAR', 'PILLAR', (0.286, 0.223, 0.141, 1.0), _COL('stripped_dark_oak_log_top', 'stripped_dark_oak_log')),
    BlockDef('minecraft:dark_oak_wood', 'Dark Oak Wood', 'WOOD', 'PILLAR', 'PILLAR', (0.237, 0.183, 0.103, 1.0), _U('log_big_oak')),
    BlockDef('minecraft:stripped_dark_oak_wood', 'Stripped Dark Oak Wood', 'WOOD', 'PILLAR', 'PILLAR', (0.286, 0.223, 0.141, 1.0), _U('stripped_dark_oak_log')),
    BlockDef('minecraft:mangrove_planks', 'Mangrove Planks', 'WOOD', 'CUBE', 'NONE', (0.463, 0.212, 0.191, 1.0), _U('mangrove_planks')),
    BlockDef('minecraft:mangrove_log', 'Mangrove Log', 'WOOD', 'PILLAR', 'PILLAR', (0.328, 0.262, 0.161, 1.0), _COL('mangrove_log_top', 'mangrove_log_side')),
    BlockDef('minecraft:stripped_mangrove_log', 'Stripped Mangrove Log', 'WOOD', 'PILLAR', 'PILLAR', (0.469, 0.213, 0.188, 1.0), _COL('stripped_mangrove_log_top', 'stripped_mangrove_log_side')),
    BlockDef('minecraft:mangrove_wood', 'Mangrove Wood', 'WOOD', 'PILLAR', 'PILLAR', (0.328, 0.262, 0.161, 1.0), _U('mangrove_log_side')),
    BlockDef('minecraft:stripped_mangrove_wood', 'Stripped Mangrove Wood', 'WOOD', 'PILLAR', 'PILLAR', (0.469, 0.213, 0.188, 1.0), _U('stripped_mangrove_log_side')),
    BlockDef('minecraft:cherry_planks', 'Cherry Planks', 'WOOD', 'CUBE', 'NONE', (0.888, 0.701, 0.677, 1.0), _U('cherry_planks')),
    BlockDef('minecraft:cherry_log', 'Cherry Log', 'WOOD', 'PILLAR', 'PILLAR', (0.215, 0.129, 0.174, 1.0), _COL('cherry_log_top', 'cherry_log_side')),
    BlockDef('minecraft:stripped_cherry_log', 'Stripped Cherry Log', 'WOOD', 'PILLAR', 'PILLAR', (0.843, 0.569, 0.584, 1.0), _COL('stripped_cherry_log_top', 'stripped_cherry_log_side')),
    BlockDef('minecraft:cherry_wood', 'Cherry Wood', 'WOOD', 'PILLAR', 'PILLAR', (0.215, 0.129, 0.174, 1.0), _U('cherry_log_side')),
    BlockDef('minecraft:stripped_cherry_wood', 'Stripped Cherry Wood', 'WOOD', 'PILLAR', 'PILLAR', (0.843, 0.569, 0.584, 1.0), _U('stripped_cherry_log_side')),
    BlockDef('minecraft:pale_oak_planks', 'Pale Oak Planks', 'WOOD', 'CUBE', 'NONE', (0.893, 0.853, 0.849, 1.0), _U('pale_oak_planks')),
    BlockDef('minecraft:pale_oak_log', 'Pale Oak Log', 'WOOD', 'PILLAR', 'PILLAR', (0.344, 0.304, 0.294, 1.0), _COL('pale_oak_log_top', 'pale_oak_log_side')),
    BlockDef('minecraft:stripped_pale_oak_log', 'Stripped Pale Oak Log', 'WOOD', 'PILLAR', 'PILLAR', (0.964, 0.934, 0.929, 1.0), _COL('stripped_pale_oak_log_top', 'stripped_pale_oak_log_side')),
    BlockDef('minecraft:pale_oak_wood', 'Pale Oak Wood', 'WOOD', 'PILLAR', 'PILLAR', (0.344, 0.304, 0.294, 1.0), _U('pale_oak_log_side')),
    BlockDef('minecraft:stripped_pale_oak_wood', 'Stripped Pale Oak Wood', 'WOOD', 'PILLAR', 'PILLAR', (0.964, 0.934, 0.929, 1.0), _U('stripped_pale_oak_log_side')),
    BlockDef('minecraft:poplar_planks', 'Poplar Planks', 'WOOD', 'CUBE', 'NONE', (0.587, 0.538, 0.5, 1.0), _U('poplar_planks')),
    BlockDef('minecraft:poplar_log', 'Poplar Log', 'WOOD', 'PILLAR', 'PILLAR', (0.312, 0.238, 0.167, 1.0), _COL('poplar_log_top', 'poplar_log_side')),
    BlockDef('minecraft:stripped_poplar_log', 'Stripped Poplar Log', 'WOOD', 'PILLAR', 'PILLAR', (0.645, 0.598, 0.547, 1.0), _COL('stripped_poplar_log_top', 'stripped_poplar_log_side')),
    BlockDef('minecraft:poplar_wood', 'Poplar Wood', 'WOOD', 'PILLAR', 'PILLAR', (0.312, 0.238, 0.167, 1.0), _U('poplar_log_side')),
    BlockDef('minecraft:stripped_poplar_wood', 'Stripped Poplar Wood', 'WOOD', 'PILLAR', 'PILLAR', (0.645, 0.598, 0.547, 1.0), _U('stripped_poplar_log_side')),
    BlockDef('minecraft:bamboo_planks', 'Bamboo Planks', 'WOOD', 'CUBE', 'NONE', (0.758, 0.679, 0.316, 1.0), _U('bamboo_planks')),
    BlockDef('minecraft:bamboo_mosaic', 'Bamboo Mosaic', 'WOOD', 'CUBE', 'NONE', (0.746, 0.667, 0.306, 1.0), _U('bamboo_mosaic')),
    BlockDef('minecraft:bamboo_block', 'Bamboo Block', 'WOOD', 'PILLAR', 'PILLAR', (0.499, 0.565, 0.226, 1.0), _COL('bamboo_block_top', 'bamboo_block')),
    BlockDef('minecraft:stripped_bamboo_block', 'Stripped Bamboo Block', 'WOOD', 'PILLAR', 'PILLAR', (0.758, 0.679, 0.316, 1.0), _COL('stripped_bamboo_block_top', 'stripped_bamboo_block')),
    BlockDef('minecraft:crimson_planks', 'Crimson Planks', 'WOOD', 'CUBE', 'NONE', (0.396, 0.191, 0.277, 1.0), _U('crimson_planks')),
    BlockDef('minecraft:crimson_stem', 'Crimson Stem', 'WOOD', 'PILLAR', 'PILLAR', (0.366, 0.103, 0.119, 1.0), _COL('crimson_log_top', 'crimson_log_side')),
    BlockDef('minecraft:stripped_crimson_stem', 'Stripped Crimson Stem', 'WOOD', 'PILLAR', 'PILLAR', (0.539, 0.225, 0.353, 1.0), _COL('stripped_crimson_stem_top', 'stripped_crimson_stem_side')),
    BlockDef('minecraft:crimson_hyphae', 'Crimson Hyphae', 'WOOD', 'PILLAR', 'PILLAR', (0.366, 0.103, 0.119, 1.0), _U('crimson_log_side')),
    BlockDef('minecraft:stripped_crimson_hyphae', 'Stripped Crimson Hyphae', 'WOOD', 'PILLAR', 'PILLAR', (0.539, 0.225, 0.353, 1.0), _U('stripped_crimson_stem_side')),
    BlockDef('minecraft:warped_planks', 'Warped Planks', 'WOOD', 'CUBE', 'NONE', (0.169, 0.411, 0.389, 1.0), _U('warped_planks')),
    BlockDef('minecraft:warped_stem', 'Warped Stem', 'WOOD', 'PILLAR', 'PILLAR', (0.227, 0.233, 0.306, 1.0), _COL('warped_stem_top', 'warped_stem_side')),
    BlockDef('minecraft:stripped_warped_stem', 'Stripped Warped Stem', 'WOOD', 'PILLAR', 'PILLAR', (0.226, 0.592, 0.58, 1.0), _COL('stripped_warped_stem_top', 'stripped_warped_stem_side')),
    BlockDef('minecraft:warped_hyphae', 'Warped Hyphae', 'WOOD', 'PILLAR', 'PILLAR', (0.227, 0.233, 0.306, 1.0), _U('warped_stem_side')),
    BlockDef('minecraft:stripped_warped_hyphae', 'Stripped Warped Hyphae', 'WOOD', 'PILLAR', 'PILLAR', (0.226, 0.592, 0.58, 1.0), _U('stripped_warped_stem_side')),
    # --- STAIRS ---
    BlockDef('minecraft:oak_stairs', 'Oak Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.636, 0.513, 0.308, 1.0), _U('planks_oak')),
    BlockDef('minecraft:spruce_stairs', 'Spruce Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.451, 0.333, 0.19, 1.0), _U('planks_spruce')),
    BlockDef('minecraft:birch_stairs', 'Birch Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.755, 0.687, 0.475, 1.0), _U('planks_birch')),
    BlockDef('minecraft:jungle_stairs', 'Jungle Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.629, 0.452, 0.317, 1.0), _U('planks_jungle')),
    BlockDef('minecraft:acacia_stairs', 'Acacia Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.659, 0.354, 0.197, 1.0), _U('planks_acacia')),
    BlockDef('minecraft:dark_oak_stairs', 'Dark Oak Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.261, 0.169, 0.079, 1.0), _U('planks_big_oak')),
    BlockDef('minecraft:mangrove_stairs', 'Mangrove Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.463, 0.212, 0.191, 1.0), _U('mangrove_planks')),
    BlockDef('minecraft:cherry_stairs', 'Cherry Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.888, 0.701, 0.677, 1.0), _U('cherry_planks')),
    BlockDef('minecraft:pale_oak_stairs', 'Pale Oak Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.893, 0.853, 0.849, 1.0), _U('pale_oak_planks')),
    BlockDef('minecraft:poplar_stairs', 'Poplar Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.587, 0.538, 0.5, 1.0), _U('poplar_planks')),
    BlockDef('minecraft:bamboo_stairs', 'Bamboo Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.758, 0.679, 0.316, 1.0), _U('bamboo_planks')),
    BlockDef('minecraft:bamboo_mosaic_stairs', 'Bamboo Mosaic Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.746, 0.667, 0.306, 1.0), _U('bamboo_mosaic')),
    BlockDef('minecraft:crimson_stairs', 'Crimson Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.396, 0.191, 0.277, 1.0), _U('crimson_planks')),
    BlockDef('minecraft:warped_stairs', 'Warped Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.169, 0.411, 0.389, 1.0), _U('warped_planks')),
    BlockDef('minecraft:stone_brick_stairs', 'Stone Brick Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.48, 0.478, 0.48, 1.0), _U('stonebrick')),
    BlockDef('minecraft:normal_stone_stairs', 'Stone Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.492, 0.492, 0.492, 1.0), _U('stone')),
    BlockDef('minecraft:stone_stairs', 'Cobblestone Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.501, 0.499, 0.5, 1.0), _U('cobblestone')),
    BlockDef('minecraft:deepslate_brick_stairs', 'Deepslate Brick Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.278, 0.278, 0.28, 1.0), _U('deepslate_bricks')),
    BlockDef('minecraft:deepslate_tile_stairs', 'Deepslate Tile Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.215, 0.215, 0.216, 1.0), _U('deepslate_tiles')),
    BlockDef('minecraft:brick_stairs', 'Brick Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.592, 0.383, 0.326, 1.0), _U('brick')),
    BlockDef('minecraft:quartz_stairs', 'Quartz Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.925, 0.902, 0.874, 1.0), _COL('quartz_block_top', 'quartz_block_side')),
    BlockDef('minecraft:sandstone_stairs', 'Sandstone Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.849, 0.797, 0.611, 1.0), _TBS('sandstone_top', 'sandstone_bottom', 'sandstone_normal')),
    BlockDef('minecraft:tuff_brick_stairs', 'Tuff Brick Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.385, 0.402, 0.374, 1.0), _U('tuff_bricks')),
    BlockDef('minecraft:mud_brick_stairs', 'Mud Brick Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.538, 0.407, 0.31, 1.0), _U('mud_bricks')),
    BlockDef('minecraft:resin_brick_stairs', 'Resin Brick Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.807, 0.347, 0.095, 1.0), _U('resin_bricks')),
    BlockDef('minecraft:andesite_stairs', 'Andesite Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.534, 0.534, 0.536, 1.0), _U('stone_andesite')),
    BlockDef('minecraft:black_concrete_stairs', 'Black Concrete Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.033, 0.041, 0.06, 1.0), _U('concrete_black')),
    BlockDef('minecraft:black_wool_stairs', 'Black Wool Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.081, 0.084, 0.101, 1.0), _U('wool_colored_black')),
    BlockDef('minecraft:blackstone_stairs', 'Blackstone Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.166, 0.139, 0.16, 1.0), _U('blackstone')),
    BlockDef('minecraft:blue_concrete_stairs', 'Blue Concrete Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.175, 0.183, 0.562, 1.0), _U('concrete_blue')),
    BlockDef('minecraft:blue_wool_stairs', 'Blue Wool Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.208, 0.225, 0.618, 1.0), _U('wool_colored_blue')),
    BlockDef('minecraft:brown_concrete_stairs', 'Brown Concrete Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.378, 0.234, 0.124, 1.0), _U('concrete_brown')),
    BlockDef('minecraft:brown_wool_stairs', 'Brown Wool Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.448, 0.281, 0.159, 1.0), _U('wool_colored_brown')),
    BlockDef('minecraft:calcite_stairs', 'Calcite Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.876, 0.88, 0.865, 1.0), _U('calcite')),
    BlockDef('minecraft:cinnabar_brick_stairs', 'Cinnabar Brick Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.581, 0.218, 0.21, 1.0), _U('cinnabar_bricks')),
    BlockDef('minecraft:cinnabar_stairs', 'Cinnabar Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.595, 0.324, 0.307, 1.0), _U('cinnabar')),
    BlockDef('minecraft:cobbled_deepslate_stairs', 'Cobbled Deepslate Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.303, 0.303, 0.316, 1.0), _U('cobbled_deepslate')),
    BlockDef('minecraft:cut_copper_stairs', 'Cut Copper Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.75, 0.419, 0.316, 1.0), _U('cut_copper')),
    BlockDef('minecraft:cyan_concrete_stairs', 'Cyan Concrete Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.084, 0.468, 0.534, 1.0), _U('concrete_cyan')),
    BlockDef('minecraft:cyan_wool_stairs', 'Cyan Wool Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.083, 0.54, 0.57, 1.0), _U('wool_colored_cyan')),
    BlockDef('minecraft:dark_prismarine_stairs', 'Dark Prismarine Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.203, 0.359, 0.298, 1.0), _U('prismarine_dark')),
    BlockDef('minecraft:diorite_stairs', 'Diorite Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.74, 0.739, 0.741, 1.0), _U('stone_diorite')),
    BlockDef('minecraft:end_brick_stairs', 'End Stone Brick Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.857, 0.879, 0.636, 1.0), _U('end_bricks')),
    BlockDef('minecraft:exposed_cut_copper_stairs', 'Exposed Cut Copper Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.607, 0.477, 0.397, 1.0), _U('exposed_cut_copper')),
    BlockDef('minecraft:granite_stairs', 'Granite Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.586, 0.405, 0.337, 1.0), _U('stone_granite')),
    BlockDef('minecraft:gray_concrete_stairs', 'Gray Concrete Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.214, 0.226, 0.242, 1.0), _U('concrete_gray')),
    BlockDef('minecraft:gray_wool_stairs', 'Gray Wool Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.246, 0.268, 0.281, 1.0), _U('wool_colored_gray')),
    BlockDef('minecraft:green_concrete_stairs', 'Green Concrete Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.288, 0.358, 0.143, 1.0), _U('concrete_green')),
    BlockDef('minecraft:green_wool_stairs', 'Green Wool Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.333, 0.43, 0.108, 1.0), _U('wool_colored_green')),
    BlockDef('minecraft:light_blue_concrete_stairs', 'Light Blue Concrete Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.14, 0.537, 0.78, 1.0), _U('concrete_light_blue')),
    BlockDef('minecraft:light_blue_wool_stairs', 'Light Blue Wool Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.228, 0.686, 0.852, 1.0), _U('wool_colored_light_blue')),
    BlockDef('minecraft:light_gray_concrete_stairs', 'Light Gray Concrete Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.49, 0.49, 0.451, 1.0), _U('concrete_silver')),
    BlockDef('minecraft:light_gray_wool_stairs', 'Light Gray Wool Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.557, 0.558, 0.528, 1.0), _U('wool_colored_silver')),
    BlockDef('minecraft:lime_concrete_stairs', 'Lime Concrete Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.369, 0.662, 0.096, 1.0), _U('concrete_lime')),
    BlockDef('minecraft:lime_wool_stairs', 'Lime Wool Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.44, 0.726, 0.101, 1.0), _U('wool_colored_lime')),
    BlockDef('minecraft:magenta_concrete_stairs', 'Magenta Concrete Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.664, 0.19, 0.624, 1.0), _U('concrete_magenta')),
    BlockDef('minecraft:magenta_wool_stairs', 'Magenta Wool Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.743, 0.27, 0.706, 1.0), _U('wool_colored_magenta')),
    BlockDef('minecraft:mossy_cobblestone_stairs', 'Mossy Cobblestone Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.432, 0.465, 0.372, 1.0), _U('cobblestone_mossy')),
    BlockDef('minecraft:mossy_stone_brick_stairs', 'Mossy Stone Brick Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.453, 0.475, 0.412, 1.0), _U('stonebrick_mossy')),
    BlockDef('minecraft:nether_brick_stairs', 'Nether Brick Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.174, 0.086, 0.102, 1.0), _U('nether_brick')),
    BlockDef('minecraft:orange_concrete_stairs', 'Orange Concrete Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.88, 0.381, 0.002, 1.0), _U('concrete_orange')),
    BlockDef('minecraft:orange_wool_stairs', 'Orange Wool Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.944, 0.463, 0.077, 1.0), _U('wool_colored_orange')),
    BlockDef('minecraft:oxidized_cut_copper_stairs', 'Oxidized Cut Copper Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.313, 0.602, 0.496, 1.0), _U('oxidized_cut_copper')),
    BlockDef('minecraft:packed_ice_brick_stairs', 'Packed Ice Brick Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.522, 0.649, 0.931, 1.0), _U('packed_ice_bricks')),
    BlockDef('minecraft:pink_concrete_stairs', 'Pink Concrete Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.837, 0.396, 0.56, 1.0), _U('concrete_pink')),
    BlockDef('minecraft:pink_wool_stairs', 'Pink Wool Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.933, 0.554, 0.676, 1.0), _U('wool_colored_pink')),
    BlockDef('minecraft:polished_andesite_stairs', 'Polished Andesite Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.519, 0.528, 0.525, 1.0), _U('stone_andesite_smooth')),
    BlockDef('minecraft:polished_blackstone_brick_stairs', 'Polished Blackstone Brick Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.189, 0.167, 0.195, 1.0), _U('polished_blackstone_bricks')),
    BlockDef('minecraft:polished_blackstone_stairs', 'Polished Blackstone Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.209, 0.191, 0.223, 1.0), _U('polished_blackstone')),
    BlockDef('minecraft:polished_calcite_brick_stairs', 'Polished Calcite Brick Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.833, 0.836, 0.835, 1.0), _U('polished_calcite_bricks')),
    BlockDef('minecraft:polished_calcite_stairs', 'Polished Calcite Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.853, 0.856, 0.851, 1.0), _U('polished_calcite')),
    BlockDef('minecraft:polished_cinnabar_stairs', 'Polished Cinnabar Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.598, 0.226, 0.216, 1.0), _U('polished_cinnabar')),
    BlockDef('minecraft:polished_deepslate_stairs', 'Polished Deepslate Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.284, 0.285, 0.287, 1.0), _U('polished_deepslate')),
    BlockDef('minecraft:polished_diorite_stairs', 'Polished Diorite Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.757, 0.757, 0.763, 1.0), _U('stone_diorite_smooth')),
    BlockDef('minecraft:polished_granite_stairs', 'Polished Granite Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.604, 0.419, 0.35, 1.0), _U('stone_granite_smooth')),
    BlockDef('minecraft:polished_sulfur_stairs', 'Polished Sulfur Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.737, 0.668, 0.358, 1.0), _U('polished_sulfur')),
    BlockDef('minecraft:polished_tuff_stairs', 'Polished Tuff Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.383, 0.408, 0.392, 1.0), _U('polished_tuff')),
    BlockDef('minecraft:prismarine_bricks_stairs', 'Prismarine Bricks Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.389, 0.673, 0.621, 1.0), _U('prismarine_bricks')),
    BlockDef('minecraft:prismarine_stairs', 'Prismarine Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.386, 0.636, 0.572, 1.0), _U('prismarine_rough')),
    BlockDef('minecraft:purple_concrete_stairs', 'Purple Concrete Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.394, 0.124, 0.613, 1.0), _U('concrete_purple')),
    BlockDef('minecraft:purple_wool_stairs', 'Purple Wool Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.478, 0.166, 0.677, 1.0), _U('wool_colored_purple')),
    BlockDef('minecraft:purpur_stairs', 'Purpur Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.666, 0.494, 0.665, 1.0), _U('purpur_block')),
    BlockDef('minecraft:red_concrete_stairs', 'Red Concrete Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.558, 0.129, 0.129, 1.0), _U('concrete_red')),
    BlockDef('minecraft:red_nether_brick_stairs', 'Red Nether Brick Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.273, 0.028, 0.035, 1.0), _U('red_nether_brick')),
    BlockDef('minecraft:red_sandstone_stairs', 'Red Sandstone Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.732, 0.39, 0.114, 1.0), _TBS('red_sandstone_top', 'red_sandstone_bottom', 'red_sandstone_normal')),
    BlockDef('minecraft:red_wool_stairs', 'Red Wool Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.631, 0.154, 0.136, 1.0), _U('wool_colored_red')),
    BlockDef('minecraft:smooth_quartz_stairs', 'Smooth Quartz Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.929, 0.903, 0.878, 1.0), _U('quartz_block_bottom')),
    BlockDef('minecraft:smooth_red_sandstone_stairs', 'Smooth Red Sandstone Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.711, 0.384, 0.123, 1.0), _U('red_sandstone_top')),
    BlockDef('minecraft:smooth_sandstone_stairs', 'Smooth Sandstone Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.878, 0.84, 0.668, 1.0), _U('sandstone_top')),
    BlockDef('minecraft:snow_brick_stairs', 'Snow Brick Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.935, 0.976, 0.975, 1.0), _U('snow_bricks')),
    BlockDef('minecraft:sulfur_brick_stairs', 'Sulfur Brick Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.732, 0.657, 0.358, 1.0), _U('sulfur_bricks')),
    BlockDef('minecraft:sulfur_stairs', 'Sulfur Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.744, 0.688, 0.4, 1.0), _U('sulfur')),
    BlockDef('minecraft:tuff_stairs', 'Tuff Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.424, 0.428, 0.402, 1.0), _U('tuff')),
    BlockDef('minecraft:weathered_cut_copper_stairs', 'Weathered Cut Copper Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.429, 0.57, 0.422, 1.0), _U('weathered_cut_copper')),
    BlockDef('minecraft:white_concrete_stairs', 'White Concrete Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.812, 0.836, 0.84, 1.0), _U('concrete_white')),
    BlockDef('minecraft:white_wool_stairs', 'White Wool Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.916, 0.927, 0.929, 1.0), _U('wool_colored_white')),
    BlockDef('minecraft:yellow_concrete_stairs', 'Yellow Concrete Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.945, 0.688, 0.084, 1.0), _U('concrete_yellow')),
    BlockDef('minecraft:yellow_wool_stairs', 'Yellow Wool Stairs', 'STAIRS', 'STAIR', 'STAIR', (0.976, 0.776, 0.155, 1.0), _U('wool_colored_yellow')),
    # --- SLABS ---
    BlockDef('minecraft:oak_slab', 'Oak Slab', 'SLABS', 'SLAB', 'SLAB', (0.636, 0.513, 0.308, 1.0), _U('planks_oak')),
    BlockDef('minecraft:spruce_slab', 'Spruce Slab', 'SLABS', 'SLAB', 'SLAB', (0.451, 0.333, 0.19, 1.0), _U('planks_spruce')),
    BlockDef('minecraft:birch_slab', 'Birch Slab', 'SLABS', 'SLAB', 'SLAB', (0.755, 0.687, 0.475, 1.0), _U('planks_birch')),
    BlockDef('minecraft:jungle_slab', 'Jungle Slab', 'SLABS', 'SLAB', 'SLAB', (0.629, 0.452, 0.317, 1.0), _U('planks_jungle')),
    BlockDef('minecraft:acacia_slab', 'Acacia Slab', 'SLABS', 'SLAB', 'SLAB', (0.659, 0.354, 0.197, 1.0), _U('planks_acacia')),
    BlockDef('minecraft:dark_oak_slab', 'Dark Oak Slab', 'SLABS', 'SLAB', 'SLAB', (0.261, 0.169, 0.079, 1.0), _U('planks_big_oak')),
    BlockDef('minecraft:mangrove_slab', 'Mangrove Slab', 'SLABS', 'SLAB', 'SLAB', (0.463, 0.212, 0.191, 1.0), _U('mangrove_planks')),
    BlockDef('minecraft:cherry_slab', 'Cherry Slab', 'SLABS', 'SLAB', 'SLAB', (0.888, 0.701, 0.677, 1.0), _U('cherry_planks')),
    BlockDef('minecraft:pale_oak_slab', 'Pale Oak Slab', 'SLABS', 'SLAB', 'SLAB', (0.893, 0.853, 0.849, 1.0), _U('pale_oak_planks')),
    BlockDef('minecraft:poplar_slab', 'Poplar Slab', 'SLABS', 'SLAB', 'SLAB', (0.587, 0.538, 0.5, 1.0), _U('poplar_planks')),
    BlockDef('minecraft:bamboo_slab', 'Bamboo Slab', 'SLABS', 'SLAB', 'SLAB', (0.758, 0.679, 0.316, 1.0), _U('bamboo_planks')),
    BlockDef('minecraft:bamboo_mosaic_slab', 'Bamboo Mosaic Slab', 'SLABS', 'SLAB', 'SLAB', (0.746, 0.667, 0.306, 1.0), _U('bamboo_mosaic')),
    BlockDef('minecraft:crimson_slab', 'Crimson Slab', 'SLABS', 'SLAB', 'SLAB', (0.396, 0.191, 0.277, 1.0), _U('crimson_planks')),
    BlockDef('minecraft:warped_slab', 'Warped Slab', 'SLABS', 'SLAB', 'SLAB', (0.169, 0.411, 0.389, 1.0), _U('warped_planks')),
    BlockDef('minecraft:stone_brick_slab', 'Stone Brick Slab', 'SLABS', 'SLAB', 'SLAB', (0.48, 0.478, 0.48, 1.0), _U('stonebrick')),
    BlockDef('minecraft:smooth_stone_slab', 'Smooth Stone Slab', 'SLABS', 'SLAB', 'SLAB', (0.657, 0.657, 0.657, 1.0), _COL('stone_slab_top', 'stone_slab_side')),
    BlockDef('minecraft:normal_stone_slab', 'Stone Slab', 'SLABS', 'SLAB', 'SLAB', (0.492, 0.492, 0.492, 1.0), _U('stone')),
    BlockDef('minecraft:cobblestone_slab', 'Cobblestone Slab', 'SLABS', 'SLAB', 'SLAB', (0.501, 0.499, 0.5, 1.0), _U('cobblestone')),
    BlockDef('minecraft:deepslate_brick_slab', 'Deepslate Brick Slab', 'SLABS', 'SLAB', 'SLAB', (0.278, 0.278, 0.28, 1.0), _U('deepslate_bricks')),
    BlockDef('minecraft:deepslate_tile_slab', 'Deepslate Tile Slab', 'SLABS', 'SLAB', 'SLAB', (0.215, 0.215, 0.216, 1.0), _U('deepslate_tiles')),
    BlockDef('minecraft:brick_slab', 'Brick Slab', 'SLABS', 'SLAB', 'SLAB', (0.592, 0.383, 0.326, 1.0), _U('brick')),
    BlockDef('minecraft:quartz_slab', 'Quartz Slab', 'SLABS', 'SLAB', 'SLAB', (0.925, 0.902, 0.874, 1.0), _COL('quartz_block_top', 'quartz_block_side')),
    BlockDef('minecraft:sandstone_slab', 'Sandstone Slab', 'SLABS', 'SLAB', 'SLAB', (0.849, 0.797, 0.611, 1.0), _TBS('sandstone_top', 'sandstone_bottom', 'sandstone_normal')),
    BlockDef('minecraft:tuff_brick_slab', 'Tuff Brick Slab', 'SLABS', 'SLAB', 'SLAB', (0.385, 0.402, 0.374, 1.0), _U('tuff_bricks')),
    BlockDef('minecraft:mud_brick_slab', 'Mud Brick Slab', 'SLABS', 'SLAB', 'SLAB', (0.538, 0.407, 0.31, 1.0), _U('mud_bricks')),
    BlockDef('minecraft:resin_brick_slab', 'Resin Brick Slab', 'SLABS', 'SLAB', 'SLAB', (0.807, 0.347, 0.095, 1.0), _U('resin_bricks')),
    BlockDef('minecraft:andesite_slab', 'Andesite Slab', 'SLABS', 'SLAB', 'SLAB', (0.534, 0.534, 0.536, 1.0), _U('stone_andesite')),
    BlockDef('minecraft:black_concrete_slab', 'Black Concrete Slab', 'SLABS', 'SLAB', 'SLAB', (0.033, 0.041, 0.06, 1.0), _U('concrete_black')),
    BlockDef('minecraft:black_wool_slab', 'Black Wool Slab', 'SLABS', 'SLAB', 'SLAB', (0.081, 0.084, 0.101, 1.0), _U('wool_colored_black')),
    BlockDef('minecraft:blackstone_slab', 'Blackstone Slab', 'SLABS', 'SLAB', 'SLAB', (0.166, 0.139, 0.16, 1.0), _U('blackstone')),
    BlockDef('minecraft:blue_concrete_slab', 'Blue Concrete Slab', 'SLABS', 'SLAB', 'SLAB', (0.175, 0.183, 0.562, 1.0), _U('concrete_blue')),
    BlockDef('minecraft:blue_wool_slab', 'Blue Wool Slab', 'SLABS', 'SLAB', 'SLAB', (0.208, 0.225, 0.618, 1.0), _U('wool_colored_blue')),
    BlockDef('minecraft:brown_concrete_slab', 'Brown Concrete Slab', 'SLABS', 'SLAB', 'SLAB', (0.378, 0.234, 0.124, 1.0), _U('concrete_brown')),
    BlockDef('minecraft:brown_wool_slab', 'Brown Wool Slab', 'SLABS', 'SLAB', 'SLAB', (0.448, 0.281, 0.159, 1.0), _U('wool_colored_brown')),
    BlockDef('minecraft:calcite_slab', 'Calcite Slab', 'SLABS', 'SLAB', 'SLAB', (0.876, 0.88, 0.865, 1.0), _U('calcite')),
    BlockDef('minecraft:cinnabar_brick_slab', 'Cinnabar Brick Slab', 'SLABS', 'SLAB', 'SLAB', (0.581, 0.218, 0.21, 1.0), _U('cinnabar_bricks')),
    BlockDef('minecraft:cinnabar_slab', 'Cinnabar Slab', 'SLABS', 'SLAB', 'SLAB', (0.595, 0.324, 0.307, 1.0), _U('cinnabar')),
    BlockDef('minecraft:cobbled_deepslate_slab', 'Cobbled Deepslate Slab', 'SLABS', 'SLAB', 'SLAB', (0.303, 0.303, 0.316, 1.0), _U('cobbled_deepslate')),
    BlockDef('minecraft:cut_copper_slab', 'Cut Copper Slab', 'SLABS', 'SLAB', 'SLAB', (0.75, 0.419, 0.316, 1.0), _U('cut_copper')),
    BlockDef('minecraft:cut_red_sandstone_slab', 'Cut Red Sandstone Slab', 'SLABS', 'SLAB', 'SLAB', (0.742, 0.399, 0.125, 1.0), _COL('red_sandstone_top', 'red_sandstone_smooth')),
    BlockDef('minecraft:cut_sandstone_slab', 'Cut Sandstone Slab', 'SLABS', 'SLAB', 'SLAB', (0.854, 0.81, 0.627, 1.0), _COL('sandstone_top', 'sandstone_smooth')),
    BlockDef('minecraft:cyan_concrete_slab', 'Cyan Concrete Slab', 'SLABS', 'SLAB', 'SLAB', (0.084, 0.468, 0.534, 1.0), _U('concrete_cyan')),
    BlockDef('minecraft:cyan_wool_slab', 'Cyan Wool Slab', 'SLABS', 'SLAB', 'SLAB', (0.083, 0.54, 0.57, 1.0), _U('wool_colored_cyan')),
    BlockDef('minecraft:dark_prismarine_slab', 'Dark Prismarine Slab', 'SLABS', 'SLAB', 'SLAB', (0.203, 0.359, 0.298, 1.0), _U('prismarine_dark')),
    BlockDef('minecraft:diorite_slab', 'Diorite Slab', 'SLABS', 'SLAB', 'SLAB', (0.74, 0.739, 0.741, 1.0), _U('stone_diorite')),
    BlockDef('minecraft:end_stone_brick_slab', 'End Stone Brick Slab', 'SLABS', 'SLAB', 'SLAB', (0.857, 0.879, 0.636, 1.0), _U('end_bricks')),
    BlockDef('minecraft:exposed_cut_copper_slab', 'Exposed Cut Copper Slab', 'SLABS', 'SLAB', 'SLAB', (0.607, 0.477, 0.397, 1.0), _U('exposed_cut_copper')),
    BlockDef('minecraft:granite_slab', 'Granite Slab', 'SLABS', 'SLAB', 'SLAB', (0.586, 0.405, 0.337, 1.0), _U('stone_granite')),
    BlockDef('minecraft:gray_concrete_slab', 'Gray Concrete Slab', 'SLABS', 'SLAB', 'SLAB', (0.214, 0.226, 0.242, 1.0), _U('concrete_gray')),
    BlockDef('minecraft:gray_wool_slab', 'Gray Wool Slab', 'SLABS', 'SLAB', 'SLAB', (0.246, 0.268, 0.281, 1.0), _U('wool_colored_gray')),
    BlockDef('minecraft:green_concrete_slab', 'Green Concrete Slab', 'SLABS', 'SLAB', 'SLAB', (0.288, 0.358, 0.143, 1.0), _U('concrete_green')),
    BlockDef('minecraft:green_wool_slab', 'Green Wool Slab', 'SLABS', 'SLAB', 'SLAB', (0.333, 0.43, 0.108, 1.0), _U('wool_colored_green')),
    BlockDef('minecraft:light_blue_concrete_slab', 'Light Blue Concrete Slab', 'SLABS', 'SLAB', 'SLAB', (0.14, 0.537, 0.78, 1.0), _U('concrete_light_blue')),
    BlockDef('minecraft:light_blue_wool_slab', 'Light Blue Wool Slab', 'SLABS', 'SLAB', 'SLAB', (0.228, 0.686, 0.852, 1.0), _U('wool_colored_light_blue')),
    BlockDef('minecraft:light_gray_concrete_slab', 'Light Gray Concrete Slab', 'SLABS', 'SLAB', 'SLAB', (0.49, 0.49, 0.451, 1.0), _U('concrete_silver')),
    BlockDef('minecraft:light_gray_wool_slab', 'Light Gray Wool Slab', 'SLABS', 'SLAB', 'SLAB', (0.557, 0.558, 0.528, 1.0), _U('wool_colored_silver')),
    BlockDef('minecraft:lime_concrete_slab', 'Lime Concrete Slab', 'SLABS', 'SLAB', 'SLAB', (0.369, 0.662, 0.096, 1.0), _U('concrete_lime')),
    BlockDef('minecraft:lime_wool_slab', 'Lime Wool Slab', 'SLABS', 'SLAB', 'SLAB', (0.44, 0.726, 0.101, 1.0), _U('wool_colored_lime')),
    BlockDef('minecraft:magenta_concrete_slab', 'Magenta Concrete Slab', 'SLABS', 'SLAB', 'SLAB', (0.664, 0.19, 0.624, 1.0), _U('concrete_magenta')),
    BlockDef('minecraft:magenta_wool_slab', 'Magenta Wool Slab', 'SLABS', 'SLAB', 'SLAB', (0.743, 0.27, 0.706, 1.0), _U('wool_colored_magenta')),
    BlockDef('minecraft:mossy_cobblestone_slab', 'Mossy Cobblestone Slab', 'SLABS', 'SLAB', 'SLAB', (0.432, 0.465, 0.372, 1.0), _U('cobblestone_mossy')),
    BlockDef('minecraft:mossy_stone_brick_slab', 'Mossy Stone Brick Slab', 'SLABS', 'SLAB', 'SLAB', (0.453, 0.475, 0.412, 1.0), _U('stonebrick_mossy')),
    BlockDef('minecraft:nether_brick_slab', 'Nether Brick Slab', 'SLABS', 'SLAB', 'SLAB', (0.174, 0.086, 0.102, 1.0), _U('nether_brick')),
    BlockDef('minecraft:orange_concrete_slab', 'Orange Concrete Slab', 'SLABS', 'SLAB', 'SLAB', (0.88, 0.381, 0.002, 1.0), _U('concrete_orange')),
    BlockDef('minecraft:orange_wool_slab', 'Orange Wool Slab', 'SLABS', 'SLAB', 'SLAB', (0.944, 0.463, 0.077, 1.0), _U('wool_colored_orange')),
    BlockDef('minecraft:oxidized_cut_copper_slab', 'Oxidized Cut Copper Slab', 'SLABS', 'SLAB', 'SLAB', (0.313, 0.602, 0.496, 1.0), _U('oxidized_cut_copper')),
    BlockDef('minecraft:packed_ice_brick_slab', 'Packed Ice Brick Slab', 'SLABS', 'SLAB', 'SLAB', (0.522, 0.649, 0.931, 1.0), _U('packed_ice_bricks')),
    BlockDef('minecraft:pink_concrete_slab', 'Pink Concrete Slab', 'SLABS', 'SLAB', 'SLAB', (0.837, 0.396, 0.56, 1.0), _U('concrete_pink')),
    BlockDef('minecraft:pink_wool_slab', 'Pink Wool Slab', 'SLABS', 'SLAB', 'SLAB', (0.933, 0.554, 0.676, 1.0), _U('wool_colored_pink')),
    BlockDef('minecraft:polished_andesite_slab', 'Polished Andesite Slab', 'SLABS', 'SLAB', 'SLAB', (0.519, 0.528, 0.525, 1.0), _U('stone_andesite_smooth')),
    BlockDef('minecraft:polished_blackstone_brick_slab', 'Polished Blackstone Brick Slab', 'SLABS', 'SLAB', 'SLAB', (0.189, 0.167, 0.195, 1.0), _U('polished_blackstone_bricks')),
    BlockDef('minecraft:polished_blackstone_slab', 'Polished Blackstone Slab', 'SLABS', 'SLAB', 'SLAB', (0.209, 0.191, 0.223, 1.0), _U('polished_blackstone')),
    BlockDef('minecraft:polished_calcite_brick_slab', 'Polished Calcite Brick Slab', 'SLABS', 'SLAB', 'SLAB', (0.833, 0.836, 0.835, 1.0), _U('polished_calcite_bricks')),
    BlockDef('minecraft:polished_calcite_slab', 'Polished Calcite Slab', 'SLABS', 'SLAB', 'SLAB', (0.831, 0.834, 0.832, 1.0), _COL('polished_calcite', 'polished_calcite_slab_side')),
    BlockDef('minecraft:polished_cinnabar_slab', 'Polished Cinnabar Slab', 'SLABS', 'SLAB', 'SLAB', (0.598, 0.226, 0.216, 1.0), _U('polished_cinnabar')),
    BlockDef('minecraft:polished_deepslate_slab', 'Polished Deepslate Slab', 'SLABS', 'SLAB', 'SLAB', (0.284, 0.285, 0.287, 1.0), _U('polished_deepslate')),
    BlockDef('minecraft:polished_diorite_slab', 'Polished Diorite Slab', 'SLABS', 'SLAB', 'SLAB', (0.757, 0.757, 0.763, 1.0), _U('stone_diorite_smooth')),
    BlockDef('minecraft:polished_granite_slab', 'Polished Granite Slab', 'SLABS', 'SLAB', 'SLAB', (0.604, 0.419, 0.35, 1.0), _U('stone_granite_smooth')),
    BlockDef('minecraft:polished_sulfur_slab', 'Polished Sulfur Slab', 'SLABS', 'SLAB', 'SLAB', (0.737, 0.668, 0.358, 1.0), _U('polished_sulfur')),
    BlockDef('minecraft:polished_tuff_slab', 'Polished Tuff Slab', 'SLABS', 'SLAB', 'SLAB', (0.383, 0.408, 0.392, 1.0), _U('polished_tuff')),
    BlockDef('minecraft:prismarine_brick_slab', 'Prismarine Brick Slab', 'SLABS', 'SLAB', 'SLAB', (0.389, 0.673, 0.621, 1.0), _U('prismarine_bricks')),
    BlockDef('minecraft:prismarine_slab', 'Prismarine Slab', 'SLABS', 'SLAB', 'SLAB', (0.386, 0.636, 0.572, 1.0), _U('prismarine_rough')),
    BlockDef('minecraft:purple_concrete_slab', 'Purple Concrete Slab', 'SLABS', 'SLAB', 'SLAB', (0.394, 0.124, 0.613, 1.0), _U('concrete_purple')),
    BlockDef('minecraft:purple_wool_slab', 'Purple Wool Slab', 'SLABS', 'SLAB', 'SLAB', (0.478, 0.166, 0.677, 1.0), _U('wool_colored_purple')),
    BlockDef('minecraft:purpur_slab', 'Purpur Slab', 'SLABS', 'SLAB', 'SLAB', (0.666, 0.494, 0.665, 1.0), _U('purpur_block')),
    BlockDef('minecraft:red_concrete_slab', 'Red Concrete Slab', 'SLABS', 'SLAB', 'SLAB', (0.558, 0.129, 0.129, 1.0), _U('concrete_red')),
    BlockDef('minecraft:red_nether_brick_slab', 'Red Nether Brick Slab', 'SLABS', 'SLAB', 'SLAB', (0.273, 0.028, 0.035, 1.0), _U('red_nether_brick')),
    BlockDef('minecraft:red_sandstone_slab', 'Red Sandstone Slab', 'SLABS', 'SLAB', 'SLAB', (0.732, 0.39, 0.114, 1.0), _TBS('red_sandstone_top', 'red_sandstone_bottom', 'red_sandstone_normal')),
    BlockDef('minecraft:red_wool_slab', 'Red Wool Slab', 'SLABS', 'SLAB', 'SLAB', (0.631, 0.154, 0.136, 1.0), _U('wool_colored_red')),
    BlockDef('minecraft:smooth_quartz_slab', 'Smooth Quartz Slab', 'SLABS', 'SLAB', 'SLAB', (0.929, 0.903, 0.878, 1.0), _U('quartz_block_bottom')),
    BlockDef('minecraft:smooth_red_sandstone_slab', 'Smooth Red Sandstone Slab', 'SLABS', 'SLAB', 'SLAB', (0.711, 0.384, 0.123, 1.0), _U('red_sandstone_top')),
    BlockDef('minecraft:smooth_sandstone_slab', 'Smooth Sandstone Slab', 'SLABS', 'SLAB', 'SLAB', (0.878, 0.84, 0.668, 1.0), _U('sandstone_top')),
    BlockDef('minecraft:snow_brick_slab', 'Snow Brick Slab', 'SLABS', 'SLAB', 'SLAB', (0.935, 0.976, 0.975, 1.0), _U('snow_bricks')),
    BlockDef('minecraft:sulfur_brick_slab', 'Sulfur Brick Slab', 'SLABS', 'SLAB', 'SLAB', (0.732, 0.657, 0.358, 1.0), _U('sulfur_bricks')),
    BlockDef('minecraft:sulfur_slab', 'Sulfur Slab', 'SLABS', 'SLAB', 'SLAB', (0.744, 0.688, 0.4, 1.0), _U('sulfur')),
    BlockDef('minecraft:tuff_slab', 'Tuff Slab', 'SLABS', 'SLAB', 'SLAB', (0.424, 0.428, 0.402, 1.0), _U('tuff')),
    BlockDef('minecraft:weathered_cut_copper_slab', 'Weathered Cut Copper Slab', 'SLABS', 'SLAB', 'SLAB', (0.429, 0.57, 0.422, 1.0), _U('weathered_cut_copper')),
    BlockDef('minecraft:white_concrete_slab', 'White Concrete Slab', 'SLABS', 'SLAB', 'SLAB', (0.812, 0.836, 0.84, 1.0), _U('concrete_white')),
    BlockDef('minecraft:white_wool_slab', 'White Wool Slab', 'SLABS', 'SLAB', 'SLAB', (0.916, 0.927, 0.929, 1.0), _U('wool_colored_white')),
    BlockDef('minecraft:yellow_concrete_slab', 'Yellow Concrete Slab', 'SLABS', 'SLAB', 'SLAB', (0.945, 0.688, 0.084, 1.0), _U('concrete_yellow')),
    BlockDef('minecraft:yellow_wool_slab', 'Yellow Wool Slab', 'SLABS', 'SLAB', 'SLAB', (0.976, 0.776, 0.155, 1.0), _U('wool_colored_yellow')),
    # --- WALL_FENCE ---
    BlockDef('minecraft:andesite_wall', 'Andesite Wall', 'WALL_FENCE', 'WALL', 'WALL', (0.534, 0.534, 0.536, 1.0), _U('stone_andesite')),
    BlockDef('minecraft:blackstone_wall', 'Blackstone Wall', 'WALL_FENCE', 'WALL', 'WALL', (0.166, 0.139, 0.16, 1.0), _U('blackstone')),
    BlockDef('minecraft:brick_wall', 'Brick Wall', 'WALL_FENCE', 'WALL', 'WALL', (0.592, 0.383, 0.326, 1.0), _U('brick')),
    BlockDef('minecraft:calcite_wall', 'Calcite Wall', 'WALL_FENCE', 'WALL', 'WALL', (0.876, 0.88, 0.865, 1.0), _U('calcite')),
    BlockDef('minecraft:cinnabar_brick_wall', 'Cinnabar Brick Wall', 'WALL_FENCE', 'WALL', 'WALL', (0.581, 0.218, 0.21, 1.0), _U('cinnabar_bricks')),
    BlockDef('minecraft:cinnabar_wall', 'Cinnabar Wall', 'WALL_FENCE', 'WALL', 'WALL', (0.595, 0.324, 0.307, 1.0), _U('cinnabar')),
    BlockDef('minecraft:cobbled_deepslate_wall', 'Cobbled Deepslate Wall', 'WALL_FENCE', 'WALL', 'WALL', (0.303, 0.303, 0.316, 1.0), _U('cobbled_deepslate')),
    BlockDef('minecraft:cobblestone_wall', 'Cobblestone Wall', 'WALL_FENCE', 'WALL', 'WALL', (0.501, 0.499, 0.5, 1.0), _U('cobblestone')),
    BlockDef('minecraft:deepslate_brick_wall', 'Deepslate Brick Wall', 'WALL_FENCE', 'WALL', 'WALL', (0.278, 0.278, 0.28, 1.0), _U('deepslate_bricks')),
    BlockDef('minecraft:deepslate_tile_wall', 'Deepslate Tile Wall', 'WALL_FENCE', 'WALL', 'WALL', (0.215, 0.215, 0.216, 1.0), _U('deepslate_tiles')),
    BlockDef('minecraft:diorite_wall', 'Diorite Wall', 'WALL_FENCE', 'WALL', 'WALL', (0.74, 0.739, 0.741, 1.0), _U('stone_diorite')),
    BlockDef('minecraft:end_stone_brick_wall', 'End Stone Brick Wall', 'WALL_FENCE', 'WALL', 'WALL', (0.857, 0.879, 0.636, 1.0), _U('end_bricks')),
    BlockDef('minecraft:granite_wall', 'Granite Wall', 'WALL_FENCE', 'WALL', 'WALL', (0.586, 0.405, 0.337, 1.0), _U('stone_granite')),
    BlockDef('minecraft:mossy_cobblestone_wall', 'Mossy Cobblestone Wall', 'WALL_FENCE', 'WALL', 'WALL', (0.432, 0.465, 0.372, 1.0), _U('cobblestone_mossy')),
    BlockDef('minecraft:mossy_stone_brick_wall', 'Mossy Stone Brick Wall', 'WALL_FENCE', 'WALL', 'WALL', (0.453, 0.475, 0.412, 1.0), _U('stonebrick_mossy')),
    BlockDef('minecraft:mud_brick_wall', 'Mud Brick Wall', 'WALL_FENCE', 'WALL', 'WALL', (0.538, 0.407, 0.31, 1.0), _U('mud_bricks')),
    BlockDef('minecraft:nether_brick_wall', 'Nether Brick Wall', 'WALL_FENCE', 'WALL', 'WALL', (0.174, 0.086, 0.102, 1.0), _U('nether_brick')),
    BlockDef('minecraft:packed_ice_brick_wall', 'Packed Ice Brick Wall', 'WALL_FENCE', 'WALL', 'WALL', (0.522, 0.649, 0.931, 1.0), _U('packed_ice_bricks')),
    BlockDef('minecraft:polished_blackstone_brick_wall', 'Polished Blackstone Brick Wall', 'WALL_FENCE', 'WALL', 'WALL', (0.189, 0.167, 0.195, 1.0), _U('polished_blackstone_bricks')),
    BlockDef('minecraft:polished_blackstone_wall', 'Polished Blackstone Wall', 'WALL_FENCE', 'WALL', 'WALL', (0.209, 0.191, 0.223, 1.0), _U('polished_blackstone')),
    BlockDef('minecraft:polished_calcite_brick_wall', 'Polished Calcite Brick Wall', 'WALL_FENCE', 'WALL', 'WALL', (0.833, 0.836, 0.835, 1.0), _U('polished_calcite_bricks')),
    BlockDef('minecraft:polished_calcite_wall', 'Polished Calcite Wall', 'WALL_FENCE', 'WALL', 'WALL', (0.853, 0.856, 0.851, 1.0), _U('polished_calcite')),
    BlockDef('minecraft:polished_cinnabar_wall', 'Polished Cinnabar Wall', 'WALL_FENCE', 'WALL', 'WALL', (0.598, 0.226, 0.216, 1.0), _U('polished_cinnabar')),
    BlockDef('minecraft:polished_deepslate_wall', 'Polished Deepslate Wall', 'WALL_FENCE', 'WALL', 'WALL', (0.284, 0.285, 0.287, 1.0), _U('polished_deepslate')),
    BlockDef('minecraft:polished_sulfur_wall', 'Polished Sulfur Wall', 'WALL_FENCE', 'WALL', 'WALL', (0.737, 0.668, 0.358, 1.0), _U('polished_sulfur')),
    BlockDef('minecraft:polished_tuff_wall', 'Polished Tuff Wall', 'WALL_FENCE', 'WALL', 'WALL', (0.383, 0.408, 0.392, 1.0), _U('polished_tuff')),
    BlockDef('minecraft:prismarine_wall', 'Prismarine Wall', 'WALL_FENCE', 'WALL', 'WALL', (0.386, 0.636, 0.572, 1.0), _U('prismarine_rough')),
    BlockDef('minecraft:red_nether_brick_wall', 'Red Nether Brick Wall', 'WALL_FENCE', 'WALL', 'WALL', (0.273, 0.028, 0.035, 1.0), _U('red_nether_brick')),
    BlockDef('minecraft:red_sandstone_wall', 'Red Sandstone Wall', 'WALL_FENCE', 'WALL', 'WALL', (0.732, 0.39, 0.114, 1.0), _U('red_sandstone_normal')),
    BlockDef('minecraft:resin_brick_wall', 'Resin Brick Wall', 'WALL_FENCE', 'WALL', 'WALL', (0.807, 0.347, 0.095, 1.0), _U('resin_bricks')),
    BlockDef('minecraft:sandstone_wall', 'Sandstone Wall', 'WALL_FENCE', 'WALL', 'WALL', (0.849, 0.797, 0.611, 1.0), _U('sandstone_normal')),
    BlockDef('minecraft:snow_brick_wall', 'Snow Brick Wall', 'WALL_FENCE', 'WALL', 'WALL', (0.935, 0.976, 0.975, 1.0), _U('snow_bricks')),
    BlockDef('minecraft:stone_brick_wall', 'Stone Brick Wall', 'WALL_FENCE', 'WALL', 'WALL', (0.48, 0.478, 0.48, 1.0), _U('stonebrick')),
    BlockDef('minecraft:sulfur_brick_wall', 'Sulfur Brick Wall', 'WALL_FENCE', 'WALL', 'WALL', (0.732, 0.657, 0.358, 1.0), _U('sulfur_bricks')),
    BlockDef('minecraft:sulfur_wall', 'Sulfur Wall', 'WALL_FENCE', 'WALL', 'WALL', (0.744, 0.688, 0.4, 1.0), _U('sulfur')),
    BlockDef('minecraft:tuff_brick_wall', 'Tuff Brick Wall', 'WALL_FENCE', 'WALL', 'WALL', (0.385, 0.402, 0.374, 1.0), _U('tuff_bricks')),
    BlockDef('minecraft:tuff_wall', 'Tuff Wall', 'WALL_FENCE', 'WALL', 'WALL', (0.424, 0.428, 0.402, 1.0), _U('tuff')),
    BlockDef('minecraft:oak_fence', 'Oak Fence', 'WALL_FENCE', 'FENCE', 'NONE', (0.636, 0.513, 0.308, 1.0), _U('planks_oak')),
    BlockDef('minecraft:spruce_fence', 'Spruce Fence', 'WALL_FENCE', 'FENCE', 'NONE', (0.451, 0.333, 0.19, 1.0), _U('planks_spruce')),
    BlockDef('minecraft:birch_fence', 'Birch Fence', 'WALL_FENCE', 'FENCE', 'NONE', (0.755, 0.687, 0.475, 1.0), _U('planks_birch')),
    BlockDef('minecraft:jungle_fence', 'Jungle Fence', 'WALL_FENCE', 'FENCE', 'NONE', (0.629, 0.452, 0.317, 1.0), _U('planks_jungle')),
    BlockDef('minecraft:acacia_fence', 'Acacia Fence', 'WALL_FENCE', 'FENCE', 'NONE', (0.659, 0.354, 0.197, 1.0), _U('planks_acacia')),
    BlockDef('minecraft:dark_oak_fence', 'Dark Oak Fence', 'WALL_FENCE', 'FENCE', 'NONE', (0.261, 0.169, 0.079, 1.0), _U('planks_big_oak')),
    BlockDef('minecraft:mangrove_fence', 'Mangrove Fence', 'WALL_FENCE', 'FENCE', 'NONE', (0.463, 0.212, 0.191, 1.0), _U('mangrove_planks')),
    BlockDef('minecraft:cherry_fence', 'Cherry Fence', 'WALL_FENCE', 'FENCE', 'NONE', (0.888, 0.701, 0.677, 1.0), _U('cherry_planks')),
    BlockDef('minecraft:pale_oak_fence', 'Pale Oak Fence', 'WALL_FENCE', 'FENCE', 'NONE', (0.893, 0.853, 0.849, 1.0), _U('pale_oak_planks')),
    BlockDef('minecraft:poplar_fence', 'Poplar Fence', 'WALL_FENCE', 'FENCE', 'NONE', (0.587, 0.538, 0.5, 1.0), _U('poplar_planks')),
    BlockDef('minecraft:bamboo_fence', 'Bamboo Fence', 'WALL_FENCE', 'FENCE', 'NONE', (0.811, 0.731, 0.351, 1.0), _U('bamboo_fence')),
    BlockDef('minecraft:crimson_fence', 'Crimson Fence', 'WALL_FENCE', 'FENCE', 'NONE', (0.396, 0.191, 0.277, 1.0), _U('crimson_planks')),
    BlockDef('minecraft:warped_fence', 'Warped Fence', 'WALL_FENCE', 'FENCE', 'NONE', (0.169, 0.411, 0.389, 1.0), _U('warped_planks')),
    BlockDef('minecraft:nether_brick_fence', 'Nether Brick Fence', 'WALL_FENCE', 'FENCE', 'NONE', (0.174, 0.086, 0.102, 1.0), _U('nether_brick')),
    BlockDef('minecraft:fence_gate', 'Oak Fence Gate', 'WALL_FENCE', 'FENCE_GATE', 'FENCE_GATE', (0.636, 0.513, 0.308, 1.0), _U('planks_oak')),
    BlockDef('minecraft:spruce_fence_gate', 'Spruce Fence Gate', 'WALL_FENCE', 'FENCE_GATE', 'FENCE_GATE', (0.451, 0.333, 0.19, 1.0), _U('planks_spruce')),
    BlockDef('minecraft:birch_fence_gate', 'Birch Fence Gate', 'WALL_FENCE', 'FENCE_GATE', 'FENCE_GATE', (0.755, 0.687, 0.475, 1.0), _U('planks_birch')),
    BlockDef('minecraft:jungle_fence_gate', 'Jungle Fence Gate', 'WALL_FENCE', 'FENCE_GATE', 'FENCE_GATE', (0.629, 0.452, 0.317, 1.0), _U('planks_jungle')),
    BlockDef('minecraft:acacia_fence_gate', 'Acacia Fence Gate', 'WALL_FENCE', 'FENCE_GATE', 'FENCE_GATE', (0.659, 0.354, 0.197, 1.0), _U('planks_acacia')),
    BlockDef('minecraft:dark_oak_fence_gate', 'Dark Oak Fence Gate', 'WALL_FENCE', 'FENCE_GATE', 'FENCE_GATE', (0.261, 0.169, 0.079, 1.0), _U('planks_big_oak')),
    BlockDef('minecraft:mangrove_fence_gate', 'Mangrove Fence Gate', 'WALL_FENCE', 'FENCE_GATE', 'FENCE_GATE', (0.463, 0.212, 0.191, 1.0), _U('mangrove_planks')),
    BlockDef('minecraft:cherry_fence_gate', 'Cherry Fence Gate', 'WALL_FENCE', 'FENCE_GATE', 'FENCE_GATE', (0.888, 0.701, 0.677, 1.0), _U('cherry_planks')),
    BlockDef('minecraft:pale_oak_fence_gate', 'Pale Oak Fence Gate', 'WALL_FENCE', 'FENCE_GATE', 'FENCE_GATE', (0.893, 0.853, 0.849, 1.0), _U('pale_oak_planks')),
    BlockDef('minecraft:poplar_fence_gate', 'Poplar Fence Gate', 'WALL_FENCE', 'FENCE_GATE', 'FENCE_GATE', (0.587, 0.538, 0.5, 1.0), _U('poplar_planks')),
    BlockDef('minecraft:bamboo_fence_gate', 'Bamboo Fence Gate', 'WALL_FENCE', 'FENCE_GATE', 'FENCE_GATE', (0.813, 0.733, 0.344, 1.0), _U('bamboo_fence_gate')),
    BlockDef('minecraft:crimson_fence_gate', 'Crimson Fence Gate', 'WALL_FENCE', 'FENCE_GATE', 'FENCE_GATE', (0.396, 0.191, 0.277, 1.0), _U('crimson_planks')),
    BlockDef('minecraft:warped_fence_gate', 'Warped Fence Gate', 'WALL_FENCE', 'FENCE_GATE', 'FENCE_GATE', (0.169, 0.411, 0.389, 1.0), _U('warped_planks')),
    BlockDef('minecraft:trapdoor', 'Oak Trapdoor', 'WALL_FENCE', 'TRAPDOOR', 'TRAPDOOR', (0.49, 0.39, 0.222, 1.0), _U('trapdoor'), alpha_mode='CUTOUT'),
    BlockDef('minecraft:spruce_trapdoor', 'Spruce Trapdoor', 'WALL_FENCE', 'TRAPDOOR', 'TRAPDOOR', (0.407, 0.31, 0.188, 1.0), _U('spruce_trapdoor'), alpha_mode='CUTOUT'),
    BlockDef('minecraft:birch_trapdoor', 'Birch Trapdoor', 'WALL_FENCE', 'TRAPDOOR', 'TRAPDOOR', (0.812, 0.762, 0.616, 1.0), _U('birch_trapdoor'), alpha_mode='CUTOUT'),
    BlockDef('minecraft:jungle_trapdoor', 'Jungle Trapdoor', 'WALL_FENCE', 'TRAPDOOR', 'TRAPDOOR', (0.599, 0.433, 0.304, 1.0), _U('jungle_trapdoor'), alpha_mode='CUTOUT'),
    BlockDef('minecraft:acacia_trapdoor', 'Acacia Trapdoor', 'WALL_FENCE', 'TRAPDOOR', 'TRAPDOOR', (0.615, 0.342, 0.201, 1.0), _U('acacia_trapdoor'), alpha_mode='CUTOUT'),
    BlockDef('minecraft:dark_oak_trapdoor', 'Dark Oak Trapdoor', 'WALL_FENCE', 'TRAPDOOR', 'TRAPDOOR', (0.295, 0.194, 0.092, 1.0), _U('dark_oak_trapdoor'), alpha_mode='CUTOUT'),
    BlockDef('minecraft:mangrove_trapdoor', 'Mangrove Trapdoor', 'WALL_FENCE', 'TRAPDOOR', 'TRAPDOOR', (0.435, 0.183, 0.166, 1.0), _U('mangrove_trapdoor'), alpha_mode='CUTOUT'),
    BlockDef('minecraft:cherry_trapdoor', 'Cherry Trapdoor', 'WALL_FENCE', 'TRAPDOOR', 'TRAPDOOR', (0.888, 0.7, 0.676, 1.0), _U('cherry_trapdoor'), alpha_mode='CUTOUT'),
    BlockDef('minecraft:pale_oak_trapdoor', 'Pale Oak Trapdoor', 'WALL_FENCE', 'TRAPDOOR', 'TRAPDOOR', (0.902, 0.863, 0.858, 1.0), _U('pale_oak_trapdoor'), alpha_mode='CUTOUT'),
    BlockDef('minecraft:poplar_trapdoor', 'Poplar Trapdoor', 'WALL_FENCE', 'TRAPDOOR', 'TRAPDOOR', (0.582, 0.534, 0.495, 1.0), _U('poplar_trapdoor'), alpha_mode='CUTOUT'),
    BlockDef('minecraft:bamboo_trapdoor', 'Bamboo Trapdoor', 'WALL_FENCE', 'TRAPDOOR', 'TRAPDOOR', (0.779, 0.703, 0.335, 1.0), _U('bamboo_trapdoor'), alpha_mode='CUTOUT'),
    BlockDef('minecraft:crimson_trapdoor', 'Crimson Trapdoor', 'WALL_FENCE', 'TRAPDOOR', 'TRAPDOOR', (0.408, 0.199, 0.284, 1.0), _U('crimson_trapdoor'), alpha_mode='CUTOUT'),
    BlockDef('minecraft:warped_trapdoor', 'Warped Trapdoor', 'WALL_FENCE', 'TRAPDOOR', 'TRAPDOOR', (0.186, 0.469, 0.438, 1.0), _U('warped_trapdoor'), alpha_mode='CUTOUT'),
    BlockDef('minecraft:iron_trapdoor', 'Iron Trapdoor', 'WALL_FENCE', 'TRAPDOOR', 'TRAPDOOR', (0.796, 0.793, 0.793, 1.0), _U('iron_trapdoor'), alpha_mode='CUTOUT'),
    BlockDef('minecraft:copper_trapdoor', 'Copper Trapdoor', 'WALL_FENCE', 'TRAPDOOR', 'TRAPDOOR', (0.748, 0.416, 0.312, 1.0), _U('copper_trapdoor'), alpha_mode='CUTOUT'),
    BlockDef('minecraft:exposed_copper_trapdoor', 'Exposed Copper Trapdoor', 'WALL_FENCE', 'TRAPDOOR', 'TRAPDOOR', (0.631, 0.491, 0.411, 1.0), _U('exposed_copper_trapdoor'), alpha_mode='CUTOUT'),
    BlockDef('minecraft:weathered_copper_trapdoor', 'Weathered Copper Trapdoor', 'WALL_FENCE', 'TRAPDOOR', 'TRAPDOOR', (0.426, 0.601, 0.432, 1.0), _U('weathered_copper_trapdoor'), alpha_mode='CUTOUT'),
    BlockDef('minecraft:oxidized_copper_trapdoor', 'Oxidized Copper Trapdoor', 'WALL_FENCE', 'TRAPDOOR', 'TRAPDOOR', (0.328, 0.632, 0.518, 1.0), _U('oxidized_copper_trapdoor'), alpha_mode='CUTOUT'),
    BlockDef('minecraft:iron_bars', 'Iron Bars', 'WALL_FENCE', 'PANE', 'NONE', (0.537, 0.546, 0.532, 1.0), _U('iron_bars', item_icon='iron_bars'), alpha_mode='CUTOUT'),
    BlockDef('minecraft:copper_bars', 'Copper Bars', 'WALL_FENCE', 'PANE', 'NONE', (0.61, 0.317, 0.217, 1.0), _U('copper_bars', item_icon='copper_bars'), alpha_mode='CUTOUT'),
    BlockDef('minecraft:exposed_copper_bars', 'Exposed Copper Bars', 'WALL_FENCE', 'PANE', 'NONE', (0.526, 0.422, 0.35, 1.0), _U('exposed_copper_bars', item_icon='exposed_copper_bars'), alpha_mode='CUTOUT'),
    BlockDef('minecraft:weathered_copper_bars', 'Weathered Copper Bars', 'WALL_FENCE', 'PANE', 'NONE', (0.333, 0.483, 0.37, 1.0), _U('weathered_copper_bars', item_icon='weathered_copper_bars'), alpha_mode='CUTOUT'),
    BlockDef('minecraft:oxidized_copper_bars', 'Oxidized Copper Bars', 'WALL_FENCE', 'PANE', 'NONE', (0.252, 0.482, 0.395, 1.0), _U('oxidized_copper_bars', item_icon='oxidized_copper_bars'), alpha_mode='CUTOUT'),
    BlockDef('minecraft:iron_chain', 'Iron Chain', 'WALL_FENCE', 'CHAIN', 'PILLAR', (0.207, 0.232, 0.297, 1.0), _COL('chain1', 'chain2', item_icon='item_chain'), alpha_mode='CUTOUT'),
    BlockDef('minecraft:copper_chain', 'Copper Chain', 'WALL_FENCE', 'CHAIN', 'PILLAR', (0.602, 0.315, 0.219, 1.0), _COL('copper_chain1', 'copper_chain2', item_icon='item_copper_chain'), alpha_mode='CUTOUT'),
    BlockDef('minecraft:exposed_copper_chain', 'Exposed Copper Chain', 'WALL_FENCE', 'CHAIN', 'PILLAR', (0.512, 0.41, 0.335, 1.0), _COL('exposed_copper_chain1', 'exposed_copper_chain2', item_icon='item_exposed_copper_chain'), alpha_mode='CUTOUT'),
    BlockDef('minecraft:weathered_copper_chain', 'Weathered Copper Chain', 'WALL_FENCE', 'CHAIN', 'PILLAR', (0.294, 0.432, 0.364, 1.0), _COL('weathered_copper_chain1', 'weathered_copper_chain2', item_icon='item_weathered_copper_chain'), alpha_mode='CUTOUT'),
    BlockDef('minecraft:oxidized_copper_chain', 'Oxidized Copper Chain', 'WALL_FENCE', 'CHAIN', 'PILLAR', (0.244, 0.47, 0.394, 1.0), _COL('oxidized_copper_chain1', 'oxidized_copper_chain2', item_icon='item_oxidized_copper_chain'), alpha_mode='CUTOUT'),
    # --- GLASS_LIGHT ---
    BlockDef('minecraft:glass', 'Glass', 'GLASS_LIGHT', 'GLASS', 'NONE', (0.69, 0.839, 0.859, 1.0), _U('glass'), alpha_mode='CUTOUT'),
    BlockDef('minecraft:tinted_glass', 'Tinted Glass', 'GLASS_LIGHT', 'GLASS', 'NONE', (0.171, 0.153, 0.179, 0.45), _U('tinted_glass'), alpha_mode='BLEND'),
    BlockDef('minecraft:white_stained_glass', 'White Stained Glass', 'GLASS_LIGHT', 'GLASS', 'NONE', (1.0, 1.0, 1.0, 0.45), _U('glass_white'), alpha_mode='BLEND'),
    BlockDef('minecraft:light_gray_stained_glass', 'Light Gray Stained Glass', 'GLASS_LIGHT', 'GLASS', 'NONE', (0.6, 0.6, 0.6, 0.45), _U('glass_silver'), alpha_mode='BLEND'),
    BlockDef('minecraft:gray_stained_glass', 'Gray Stained Glass', 'GLASS_LIGHT', 'GLASS', 'NONE', (0.298, 0.298, 0.298, 0.45), _U('glass_gray'), alpha_mode='BLEND'),
    BlockDef('minecraft:black_stained_glass', 'Black Stained Glass', 'GLASS_LIGHT', 'GLASS', 'NONE', (0.098, 0.098, 0.098, 0.45), _U('glass_black'), alpha_mode='BLEND'),
    BlockDef('minecraft:brown_stained_glass', 'Brown Stained Glass', 'GLASS_LIGHT', 'GLASS', 'NONE', (0.4, 0.298, 0.2, 0.45), _U('glass_brown'), alpha_mode='BLEND'),
    BlockDef('minecraft:red_stained_glass', 'Red Stained Glass', 'GLASS_LIGHT', 'GLASS', 'NONE', (0.6, 0.2, 0.2, 0.45), _U('glass_red'), alpha_mode='BLEND'),
    BlockDef('minecraft:orange_stained_glass', 'Orange Stained Glass', 'GLASS_LIGHT', 'GLASS', 'NONE', (0.847, 0.498, 0.2, 0.45), _U('glass_orange'), alpha_mode='BLEND'),
    BlockDef('minecraft:yellow_stained_glass', 'Yellow Stained Glass', 'GLASS_LIGHT', 'GLASS', 'NONE', (0.898, 0.898, 0.2, 0.45), _U('glass_yellow'), alpha_mode='BLEND'),
    BlockDef('minecraft:lime_stained_glass', 'Lime Stained Glass', 'GLASS_LIGHT', 'GLASS', 'NONE', (0.498, 0.8, 0.098, 0.45), _U('glass_lime'), alpha_mode='BLEND'),
    BlockDef('minecraft:green_stained_glass', 'Green Stained Glass', 'GLASS_LIGHT', 'GLASS', 'NONE', (0.4, 0.498, 0.2, 0.45), _U('glass_green'), alpha_mode='BLEND'),
    BlockDef('minecraft:cyan_stained_glass', 'Cyan Stained Glass', 'GLASS_LIGHT', 'GLASS', 'NONE', (0.298, 0.498, 0.6, 0.45), _U('glass_cyan'), alpha_mode='BLEND'),
    BlockDef('minecraft:light_blue_stained_glass', 'Light Blue Stained Glass', 'GLASS_LIGHT', 'GLASS', 'NONE', (0.4, 0.6, 0.847, 0.45), _U('glass_light_blue'), alpha_mode='BLEND'),
    BlockDef('minecraft:blue_stained_glass', 'Blue Stained Glass', 'GLASS_LIGHT', 'GLASS', 'NONE', (0.2, 0.298, 0.698, 0.45), _U('glass_blue'), alpha_mode='BLEND'),
    BlockDef('minecraft:purple_stained_glass', 'Purple Stained Glass', 'GLASS_LIGHT', 'GLASS', 'NONE', (0.498, 0.247, 0.698, 0.45), _U('glass_purple'), alpha_mode='BLEND'),
    BlockDef('minecraft:magenta_stained_glass', 'Magenta Stained Glass', 'GLASS_LIGHT', 'GLASS', 'NONE', (0.698, 0.298, 0.847, 0.45), _U('glass_magenta'), alpha_mode='BLEND'),
    BlockDef('minecraft:pink_stained_glass', 'Pink Stained Glass', 'GLASS_LIGHT', 'GLASS', 'NONE', (0.949, 0.498, 0.647, 0.45), _U('glass_pink'), alpha_mode='BLEND'),
    BlockDef('minecraft:glass_pane', 'Glass Pane', 'GLASS_LIGHT', 'PANE', 'NONE', (0.69, 0.839, 0.859, 1.0), FaceTextures('glass_pane_top', 'glass_pane_top', 'glass', 'glass', 'glass_pane_top', 'glass_pane_top', item_icon='glass'), alpha_mode='CUTOUT'),
    BlockDef('minecraft:white_stained_glass_pane', 'White Stained Glass Pane', 'GLASS_LIGHT', 'PANE', 'NONE', (1.0, 1.0, 1.0, 0.45), FaceTextures('glass_pane_top_white', 'glass_pane_top_white', 'glass_white', 'glass_white', 'glass_pane_top_white', 'glass_pane_top_white', item_icon='glass_white'), alpha_mode='BLEND'),
    BlockDef('minecraft:light_gray_stained_glass_pane', 'Light Gray Stained Glass Pane', 'GLASS_LIGHT', 'PANE', 'NONE', (0.6, 0.6, 0.6, 0.45), FaceTextures('glass_pane_top_silver', 'glass_pane_top_silver', 'glass_silver', 'glass_silver', 'glass_pane_top_silver', 'glass_pane_top_silver', item_icon='glass_silver'), alpha_mode='BLEND'),
    BlockDef('minecraft:gray_stained_glass_pane', 'Gray Stained Glass Pane', 'GLASS_LIGHT', 'PANE', 'NONE', (0.298, 0.298, 0.298, 0.45), FaceTextures('glass_pane_top_gray', 'glass_pane_top_gray', 'glass_gray', 'glass_gray', 'glass_pane_top_gray', 'glass_pane_top_gray', item_icon='glass_gray'), alpha_mode='BLEND'),
    BlockDef('minecraft:black_stained_glass_pane', 'Black Stained Glass Pane', 'GLASS_LIGHT', 'PANE', 'NONE', (0.098, 0.098, 0.098, 0.45), FaceTextures('glass_pane_top_black', 'glass_pane_top_black', 'glass_black', 'glass_black', 'glass_pane_top_black', 'glass_pane_top_black', item_icon='glass_black'), alpha_mode='BLEND'),
    BlockDef('minecraft:brown_stained_glass_pane', 'Brown Stained Glass Pane', 'GLASS_LIGHT', 'PANE', 'NONE', (0.4, 0.298, 0.2, 0.45), FaceTextures('glass_pane_top_brown', 'glass_pane_top_brown', 'glass_brown', 'glass_brown', 'glass_pane_top_brown', 'glass_pane_top_brown', item_icon='glass_brown'), alpha_mode='BLEND'),
    BlockDef('minecraft:red_stained_glass_pane', 'Red Stained Glass Pane', 'GLASS_LIGHT', 'PANE', 'NONE', (0.6, 0.2, 0.2, 0.45), FaceTextures('glass_pane_top_red', 'glass_pane_top_red', 'glass_red', 'glass_red', 'glass_pane_top_red', 'glass_pane_top_red', item_icon='glass_red'), alpha_mode='BLEND'),
    BlockDef('minecraft:orange_stained_glass_pane', 'Orange Stained Glass Pane', 'GLASS_LIGHT', 'PANE', 'NONE', (0.847, 0.498, 0.2, 0.45), FaceTextures('glass_pane_top_orange', 'glass_pane_top_orange', 'glass_orange', 'glass_orange', 'glass_pane_top_orange', 'glass_pane_top_orange', item_icon='glass_orange'), alpha_mode='BLEND'),
    BlockDef('minecraft:yellow_stained_glass_pane', 'Yellow Stained Glass Pane', 'GLASS_LIGHT', 'PANE', 'NONE', (0.898, 0.898, 0.2, 0.45), FaceTextures('glass_pane_top_yellow', 'glass_pane_top_yellow', 'glass_yellow', 'glass_yellow', 'glass_pane_top_yellow', 'glass_pane_top_yellow', item_icon='glass_yellow'), alpha_mode='BLEND'),
    BlockDef('minecraft:lime_stained_glass_pane', 'Lime Stained Glass Pane', 'GLASS_LIGHT', 'PANE', 'NONE', (0.498, 0.8, 0.098, 0.45), FaceTextures('glass_pane_top_lime', 'glass_pane_top_lime', 'glass_lime', 'glass_lime', 'glass_pane_top_lime', 'glass_pane_top_lime', item_icon='glass_lime'), alpha_mode='BLEND'),
    BlockDef('minecraft:green_stained_glass_pane', 'Green Stained Glass Pane', 'GLASS_LIGHT', 'PANE', 'NONE', (0.4, 0.498, 0.2, 0.45), FaceTextures('glass_pane_top_green', 'glass_pane_top_green', 'glass_green', 'glass_green', 'glass_pane_top_green', 'glass_pane_top_green', item_icon='glass_green'), alpha_mode='BLEND'),
    BlockDef('minecraft:cyan_stained_glass_pane', 'Cyan Stained Glass Pane', 'GLASS_LIGHT', 'PANE', 'NONE', (0.298, 0.498, 0.6, 0.45), FaceTextures('glass_pane_top_cyan', 'glass_pane_top_cyan', 'glass_cyan', 'glass_cyan', 'glass_pane_top_cyan', 'glass_pane_top_cyan', item_icon='glass_cyan'), alpha_mode='BLEND'),
    BlockDef('minecraft:light_blue_stained_glass_pane', 'Light Blue Stained Glass Pane', 'GLASS_LIGHT', 'PANE', 'NONE', (0.4, 0.6, 0.847, 0.45), FaceTextures('glass_pane_top_light_blue', 'glass_pane_top_light_blue', 'glass_light_blue', 'glass_light_blue', 'glass_pane_top_light_blue', 'glass_pane_top_light_blue', item_icon='glass_light_blue'), alpha_mode='BLEND'),
    BlockDef('minecraft:blue_stained_glass_pane', 'Blue Stained Glass Pane', 'GLASS_LIGHT', 'PANE', 'NONE', (0.2, 0.298, 0.698, 0.45), FaceTextures('glass_pane_top_blue', 'glass_pane_top_blue', 'glass_blue', 'glass_blue', 'glass_pane_top_blue', 'glass_pane_top_blue', item_icon='glass_blue'), alpha_mode='BLEND'),
    BlockDef('minecraft:purple_stained_glass_pane', 'Purple Stained Glass Pane', 'GLASS_LIGHT', 'PANE', 'NONE', (0.498, 0.247, 0.698, 0.45), FaceTextures('glass_pane_top_purple', 'glass_pane_top_purple', 'glass_purple', 'glass_purple', 'glass_pane_top_purple', 'glass_pane_top_purple', item_icon='glass_purple'), alpha_mode='BLEND'),
    BlockDef('minecraft:magenta_stained_glass_pane', 'Magenta Stained Glass Pane', 'GLASS_LIGHT', 'PANE', 'NONE', (0.698, 0.298, 0.847, 0.45), FaceTextures('glass_pane_top_magenta', 'glass_pane_top_magenta', 'glass_magenta', 'glass_magenta', 'glass_pane_top_magenta', 'glass_pane_top_magenta', item_icon='glass_magenta'), alpha_mode='BLEND'),
    BlockDef('minecraft:pink_stained_glass_pane', 'Pink Stained Glass Pane', 'GLASS_LIGHT', 'PANE', 'NONE', (0.949, 0.498, 0.647, 0.45), FaceTextures('glass_pane_top_pink', 'glass_pane_top_pink', 'glass_pink', 'glass_pink', 'glass_pane_top_pink', 'glass_pane_top_pink', item_icon='glass_pink'), alpha_mode='BLEND'),
    BlockDef('minecraft:sea_lantern', 'Sea Lantern', 'GLASS_LIGHT', 'CUBE', 'NONE', (0.675, 0.785, 0.748, 1.0), _U('sea_lantern'), emission=1.2),
    BlockDef('minecraft:glowstone', 'Glowstone', 'GLASS_LIGHT', 'CUBE', 'NONE', (0.674, 0.514, 0.331, 1.0), _U('glowstone'), emission=1.2),
    BlockDef('minecraft:shroomlight', 'Shroomlight', 'GLASS_LIGHT', 'CUBE', 'NONE', (0.945, 0.575, 0.278, 1.0), _U('shroomlight'), emission=1.2),
    BlockDef('minecraft:ochre_froglight', 'Ochre Froglight', 'GLASS_LIGHT', 'CUBE', 'PILLAR', (0.963, 0.915, 0.713, 1.0), _COL('ochre_froglight_top', 'ochre_froglight_side'), emission=1.2),
    BlockDef('minecraft:verdant_froglight', 'Verdant Froglight', 'GLASS_LIGHT', 'CUBE', 'PILLAR', (0.828, 0.92, 0.817, 1.0), _COL('verdant_froglight_top', 'verdant_froglight_side'), emission=1.2),
    BlockDef('minecraft:pearlescent_froglight', 'Pearlescent Froglight', 'GLASS_LIGHT', 'CUBE', 'PILLAR', (0.924, 0.882, 0.896, 1.0), _COL('pearlescent_froglight_top', 'pearlescent_froglight_side'), emission=1.2),
    BlockDef('minecraft:redstone_lamp', 'Redstone Lamp', 'GLASS_LIGHT', 'CUBE', 'NONE', (0.373, 0.214, 0.118, 1.0), _U('redstone_lamp_off'), emission=1.2),
    BlockDef('minecraft:lit_pumpkin', "Jack o'Lantern", 'GLASS_LIGHT', 'CUBE', 'CARDINAL', (0.589, 0.33, 0.068, 1.0), _FS('pumpkin_top', 'pumpkin_top', 'pumpkin_side', 'pumpkin_face_off'), emission=1.2),
    BlockDef('minecraft:copper_bulb', 'Copper Bulb', 'GLASS_LIGHT', 'CUBE', 'BULB', (0.613, 0.341, 0.225, 1.0), _U('copper_bulb'), emission=0.8),
    BlockDef('minecraft:exposed_copper_bulb', 'Exposed Copper Bulb', 'GLASS_LIGHT', 'CUBE', 'BULB', (0.53, 0.422, 0.353, 1.0), _U('exposed_copper_bulb'), emission=0.8),
    BlockDef('minecraft:weathered_copper_bulb', 'Weathered Copper Bulb', 'GLASS_LIGHT', 'CUBE', 'BULB', (0.362, 0.497, 0.39, 1.0), _U('weathered_copper_bulb'), emission=0.8),
    BlockDef('minecraft:oxidized_copper_bulb', 'Oxidized Copper Bulb', 'GLASS_LIGHT', 'CUBE', 'BULB', (0.275, 0.519, 0.429, 1.0), _U('oxidized_copper_bulb'), emission=0.8),
    BlockDef('minecraft:lantern', 'Lantern', 'GLASS_LIGHT', 'LANTERN', 'LANTERN', (0.418, 0.362, 0.332, 1.0), _U('lantern', item_icon='item_lantern'), emission=1.2, alpha_mode='CUTOUT'),
    BlockDef('minecraft:soul_lantern', 'Soul Lantern', 'GLASS_LIGHT', 'LANTERN', 'LANTERN', (0.278, 0.388, 0.449, 1.0), _U('soul_lantern', item_icon='item_soul_lantern'), emission=1.2, alpha_mode='CUTOUT'),
    BlockDef('minecraft:copper_lantern', 'Copper Lantern', 'GLASS_LIGHT', 'LANTERN', 'LANTERN', (0.627, 0.43, 0.303, 1.0), _U('copper_lantern', item_icon='item_copper_lantern'), emission=1.2, alpha_mode='CUTOUT'),
    BlockDef('minecraft:exposed_copper_lantern', 'Exposed Copper Lantern', 'GLASS_LIGHT', 'LANTERN', 'LANTERN', (0.588, 0.52, 0.416, 1.0), _U('exposed_copper_lantern', item_icon='item_exposed_copper_lantern'), emission=1.2, alpha_mode='CUTOUT'),
    BlockDef('minecraft:weathered_copper_lantern', 'Weathered Copper Lantern', 'GLASS_LIGHT', 'LANTERN', 'LANTERN', (0.382, 0.53, 0.397, 1.0), _U('weathered_copper_lantern', item_icon='item_weathered_copper_lantern'), emission=1.2, alpha_mode='CUTOUT'),
    BlockDef('minecraft:oxidized_copper_lantern', 'Oxidized Copper Lantern', 'GLASS_LIGHT', 'LANTERN', 'LANTERN', (0.313, 0.551, 0.441, 1.0), _U('oxidized_copper_lantern', item_icon='item_oxidized_copper_lantern'), emission=1.2, alpha_mode='CUTOUT'),
    BlockDef('minecraft:torch', 'Torch', 'GLASS_LIGHT', 'TORCH', 'TORCH', (0.545, 0.445, 0.251, 1.0), _U('torch_on', item_icon='torch_on'), emission=1.5, alpha_mode='CUTOUT'),
    BlockDef('minecraft:soul_torch', 'Soul Torch', 'GLASS_LIGHT', 'TORCH', 'TORCH', (0.429, 0.452, 0.351, 1.0), _U('soul_torch', item_icon='soul_torch'), emission=1.5, alpha_mode='CUTOUT'),
    BlockDef('minecraft:copper_torch', 'Copper Torch', 'GLASS_LIGHT', 'TORCH', 'TORCH', (0.459, 0.431, 0.288, 1.0), _U('copper_torch', item_icon='copper_torch'), emission=1.5, alpha_mode='CUTOUT'),
    BlockDef('minecraft:redstone_torch', 'Redstone Torch', 'GLASS_LIGHT', 'TORCH', 'TORCH', (0.672, 0.31, 0.173, 1.0), _U('redstone_torch_on', item_icon='redstone_torch_on'), emission=1.5, alpha_mode='CUTOUT'),
    BlockDef('minecraft:end_rod', 'End Rod', 'GLASS_LIGHT', 'ROD', 'FACING6', (0.814, 0.778, 0.734, 1.0), _U('end_rod'), emission=1.2),
    # --- COLOR ---
    BlockDef('minecraft:white_concrete', 'White Concrete', 'COLOR', 'CUBE', 'NONE', (0.812, 0.836, 0.84, 1.0), _U('concrete_white')),
    BlockDef('minecraft:light_gray_concrete', 'Light Gray Concrete', 'COLOR', 'CUBE', 'NONE', (0.49, 0.49, 0.451, 1.0), _U('concrete_silver')),
    BlockDef('minecraft:gray_concrete', 'Gray Concrete', 'COLOR', 'CUBE', 'NONE', (0.214, 0.226, 0.242, 1.0), _U('concrete_gray')),
    BlockDef('minecraft:black_concrete', 'Black Concrete', 'COLOR', 'CUBE', 'NONE', (0.033, 0.041, 0.06, 1.0), _U('concrete_black')),
    BlockDef('minecraft:brown_concrete', 'Brown Concrete', 'COLOR', 'CUBE', 'NONE', (0.378, 0.234, 0.124, 1.0), _U('concrete_brown')),
    BlockDef('minecraft:red_concrete', 'Red Concrete', 'COLOR', 'CUBE', 'NONE', (0.558, 0.129, 0.129, 1.0), _U('concrete_red')),
    BlockDef('minecraft:orange_concrete', 'Orange Concrete', 'COLOR', 'CUBE', 'NONE', (0.88, 0.381, 0.002, 1.0), _U('concrete_orange')),
    BlockDef('minecraft:yellow_concrete', 'Yellow Concrete', 'COLOR', 'CUBE', 'NONE', (0.945, 0.688, 0.084, 1.0), _U('concrete_yellow')),
    BlockDef('minecraft:lime_concrete', 'Lime Concrete', 'COLOR', 'CUBE', 'NONE', (0.369, 0.662, 0.096, 1.0), _U('concrete_lime')),
    BlockDef('minecraft:green_concrete', 'Green Concrete', 'COLOR', 'CUBE', 'NONE', (0.288, 0.358, 0.143, 1.0), _U('concrete_green')),
    BlockDef('minecraft:cyan_concrete', 'Cyan Concrete', 'COLOR', 'CUBE', 'NONE', (0.084, 0.468, 0.534, 1.0), _U('concrete_cyan')),
    BlockDef('minecraft:light_blue_concrete', 'Light Blue Concrete', 'COLOR', 'CUBE', 'NONE', (0.14, 0.537, 0.78, 1.0), _U('concrete_light_blue')),
    BlockDef('minecraft:blue_concrete', 'Blue Concrete', 'COLOR', 'CUBE', 'NONE', (0.175, 0.183, 0.562, 1.0), _U('concrete_blue')),
    BlockDef('minecraft:purple_concrete', 'Purple Concrete', 'COLOR', 'CUBE', 'NONE', (0.394, 0.124, 0.613, 1.0), _U('concrete_purple')),
    BlockDef('minecraft:magenta_concrete', 'Magenta Concrete', 'COLOR', 'CUBE', 'NONE', (0.664, 0.19, 0.624, 1.0), _U('concrete_magenta')),
    BlockDef('minecraft:pink_concrete', 'Pink Concrete', 'COLOR', 'CUBE', 'NONE', (0.837, 0.396, 0.56, 1.0), _U('concrete_pink')),
    BlockDef('minecraft:hardened_clay', 'Terracotta', 'COLOR', 'CUBE', 'NONE', (0.597, 0.369, 0.266, 1.0), _U('hardened_clay')),
    BlockDef('minecraft:white_terracotta', 'White Terracotta', 'COLOR', 'CUBE', 'NONE', (0.822, 0.698, 0.633, 1.0), _U('hardened_clay_stained_white')),
    BlockDef('minecraft:light_gray_terracotta', 'Light Gray Terracotta', 'COLOR', 'CUBE', 'NONE', (0.53, 0.419, 0.382, 1.0), _U('hardened_clay_stained_silver')),
    BlockDef('minecraft:gray_terracotta', 'Gray Terracotta', 'COLOR', 'CUBE', 'NONE', (0.227, 0.166, 0.139, 1.0), _U('hardened_clay_stained_gray')),
    BlockDef('minecraft:black_terracotta', 'Black Terracotta', 'COLOR', 'CUBE', 'NONE', (0.146, 0.09, 0.064, 1.0), _U('hardened_clay_stained_black')),
    BlockDef('minecraft:brown_terracotta', 'Brown Terracotta', 'COLOR', 'CUBE', 'NONE', (0.303, 0.201, 0.14, 1.0), _U('hardened_clay_stained_brown')),
    BlockDef('minecraft:red_terracotta', 'Red Terracotta', 'COLOR', 'CUBE', 'NONE', (0.561, 0.239, 0.184, 1.0), _U('hardened_clay_stained_red')),
    BlockDef('minecraft:orange_terracotta', 'Orange Terracotta', 'COLOR', 'CUBE', 'NONE', (0.634, 0.329, 0.148, 1.0), _U('hardened_clay_stained_orange')),
    BlockDef('minecraft:yellow_terracotta', 'Yellow Terracotta', 'COLOR', 'CUBE', 'NONE', (0.73, 0.522, 0.139, 1.0), _U('hardened_clay_stained_yellow')),
    BlockDef('minecraft:lime_terracotta', 'Lime Terracotta', 'COLOR', 'CUBE', 'NONE', (0.406, 0.461, 0.207, 1.0), _U('hardened_clay_stained_lime')),
    BlockDef('minecraft:green_terracotta', 'Green Terracotta', 'COLOR', 'CUBE', 'NONE', (0.298, 0.327, 0.166, 1.0), _U('hardened_clay_stained_green')),
    BlockDef('minecraft:cyan_terracotta', 'Cyan Terracotta', 'COLOR', 'CUBE', 'NONE', (0.34, 0.357, 0.357, 1.0), _U('hardened_clay_stained_cyan')),
    BlockDef('minecraft:light_blue_terracotta', 'Light Blue Terracotta', 'COLOR', 'CUBE', 'NONE', (0.445, 0.426, 0.541, 1.0), _U('hardened_clay_stained_light_blue')),
    BlockDef('minecraft:blue_terracotta', 'Blue Terracotta', 'COLOR', 'CUBE', 'NONE', (0.291, 0.234, 0.357, 1.0), _U('hardened_clay_stained_blue')),
    BlockDef('minecraft:purple_terracotta', 'Purple Terracotta', 'COLOR', 'CUBE', 'NONE', (0.464, 0.276, 0.338, 1.0), _U('hardened_clay_stained_purple')),
    BlockDef('minecraft:magenta_terracotta', 'Magenta Terracotta', 'COLOR', 'CUBE', 'NONE', (0.587, 0.345, 0.426, 1.0), _U('hardened_clay_stained_magenta')),
    BlockDef('minecraft:pink_terracotta', 'Pink Terracotta', 'COLOR', 'CUBE', 'NONE', (0.635, 0.307, 0.309, 1.0), _U('hardened_clay_stained_pink')),
    BlockDef('minecraft:white_glazed_terracotta', 'White Glazed Terracotta', 'COLOR', 'CUBE', 'GLAZED', (0.739, 0.833, 0.796, 1.0), _U('glazed_terracotta_white')),
    BlockDef('minecraft:gray_glazed_terracotta', 'Gray Glazed Terracotta', 'COLOR', 'CUBE', 'GLAZED', (0.326, 0.354, 0.367, 1.0), _U('glazed_terracotta_gray')),
    BlockDef('minecraft:black_glazed_terracotta', 'Black Glazed Terracotta', 'COLOR', 'CUBE', 'GLAZED', (0.266, 0.118, 0.126, 1.0), _U('glazed_terracotta_black')),
    BlockDef('minecraft:brown_glazed_terracotta', 'Brown Glazed Terracotta', 'COLOR', 'CUBE', 'GLAZED', (0.47, 0.417, 0.337, 1.0), _U('glazed_terracotta_brown')),
    BlockDef('minecraft:red_glazed_terracotta', 'Red Glazed Terracotta', 'COLOR', 'CUBE', 'GLAZED', (0.714, 0.234, 0.208, 1.0), _U('glazed_terracotta_red')),
    BlockDef('minecraft:orange_glazed_terracotta', 'Orange Glazed Terracotta', 'COLOR', 'CUBE', 'GLAZED', (0.607, 0.578, 0.361, 1.0), _U('glazed_terracotta_orange')),
    BlockDef('minecraft:yellow_glazed_terracotta', 'Yellow Glazed Terracotta', 'COLOR', 'CUBE', 'GLAZED', (0.919, 0.754, 0.348, 1.0), _U('glazed_terracotta_yellow')),
    BlockDef('minecraft:lime_glazed_terracotta', 'Lime Glazed Terracotta', 'COLOR', 'CUBE', 'GLAZED', (0.639, 0.775, 0.217, 1.0), _U('glazed_terracotta_lime')),
    BlockDef('minecraft:green_glazed_terracotta', 'Green Glazed Terracotta', 'COLOR', 'CUBE', 'GLAZED', (0.459, 0.558, 0.264, 1.0), _U('glazed_terracotta_green')),
    BlockDef('minecraft:cyan_glazed_terracotta', 'Cyan Glazed Terracotta', 'COLOR', 'CUBE', 'GLAZED', (0.205, 0.466, 0.491, 1.0), _U('glazed_terracotta_cyan')),
    BlockDef('minecraft:light_blue_glazed_terracotta', 'Light Blue Glazed Terracotta', 'COLOR', 'CUBE', 'GLAZED', (0.371, 0.646, 0.819, 1.0), _U('glazed_terracotta_light_blue')),
    BlockDef('minecraft:blue_glazed_terracotta', 'Blue Glazed Terracotta', 'COLOR', 'CUBE', 'GLAZED', (0.186, 0.254, 0.547, 1.0), _U('glazed_terracotta_blue')),
    BlockDef('minecraft:purple_glazed_terracotta', 'Purple Glazed Terracotta', 'COLOR', 'CUBE', 'GLAZED', (0.431, 0.189, 0.598, 1.0), _U('glazed_terracotta_purple')),
    BlockDef('minecraft:magenta_glazed_terracotta', 'Magenta Glazed Terracotta', 'COLOR', 'CUBE', 'GLAZED', (0.817, 0.394, 0.753, 1.0), _U('glazed_terracotta_magenta')),
    BlockDef('minecraft:pink_glazed_terracotta', 'Pink Glazed Terracotta', 'COLOR', 'CUBE', 'GLAZED', (0.922, 0.608, 0.712, 1.0), _U('glazed_terracotta_pink')),
    BlockDef('minecraft:white_wool', 'White Wool', 'COLOR', 'CUBE', 'NONE', (0.916, 0.927, 0.929, 1.0), _U('wool_colored_white')),
    BlockDef('minecraft:light_gray_wool', 'Light Gray Wool', 'COLOR', 'CUBE', 'NONE', (0.557, 0.558, 0.528, 1.0), _U('wool_colored_silver')),
    BlockDef('minecraft:gray_wool', 'Gray Wool', 'COLOR', 'CUBE', 'NONE', (0.246, 0.268, 0.281, 1.0), _U('wool_colored_gray')),
    BlockDef('minecraft:black_wool', 'Black Wool', 'COLOR', 'CUBE', 'NONE', (0.081, 0.084, 0.101, 1.0), _U('wool_colored_black')),
    BlockDef('minecraft:brown_wool', 'Brown Wool', 'COLOR', 'CUBE', 'NONE', (0.448, 0.281, 0.159, 1.0), _U('wool_colored_brown')),
    BlockDef('minecraft:red_wool', 'Red Wool', 'COLOR', 'CUBE', 'NONE', (0.631, 0.154, 0.136, 1.0), _U('wool_colored_red')),
    BlockDef('minecraft:orange_wool', 'Orange Wool', 'COLOR', 'CUBE', 'NONE', (0.944, 0.463, 0.077, 1.0), _U('wool_colored_orange')),
    BlockDef('minecraft:yellow_wool', 'Yellow Wool', 'COLOR', 'CUBE', 'NONE', (0.976, 0.776, 0.155, 1.0), _U('wool_colored_yellow')),
    BlockDef('minecraft:lime_wool', 'Lime Wool', 'COLOR', 'CUBE', 'NONE', (0.44, 0.726, 0.101, 1.0), _U('wool_colored_lime')),
    BlockDef('minecraft:green_wool', 'Green Wool', 'COLOR', 'CUBE', 'NONE', (0.333, 0.43, 0.108, 1.0), _U('wool_colored_green')),
    BlockDef('minecraft:cyan_wool', 'Cyan Wool', 'COLOR', 'CUBE', 'NONE', (0.083, 0.54, 0.57, 1.0), _U('wool_colored_cyan')),
    BlockDef('minecraft:light_blue_wool', 'Light Blue Wool', 'COLOR', 'CUBE', 'NONE', (0.228, 0.686, 0.852, 1.0), _U('wool_colored_light_blue')),
    BlockDef('minecraft:blue_wool', 'Blue Wool', 'COLOR', 'CUBE', 'NONE', (0.208, 0.225, 0.618, 1.0), _U('wool_colored_blue')),
    BlockDef('minecraft:purple_wool', 'Purple Wool', 'COLOR', 'CUBE', 'NONE', (0.478, 0.166, 0.677, 1.0), _U('wool_colored_purple')),
    BlockDef('minecraft:magenta_wool', 'Magenta Wool', 'COLOR', 'CUBE', 'NONE', (0.743, 0.27, 0.706, 1.0), _U('wool_colored_magenta')),
    BlockDef('minecraft:pink_wool', 'Pink Wool', 'COLOR', 'CUBE', 'NONE', (0.933, 0.554, 0.676, 1.0), _U('wool_colored_pink')),
    # --- CONTAINER ---
    BlockDef('minecraft:chest', 'Chest', 'CONTAINER', 'CUBE', 'CARDINAL', (0.482, 0.356, 0.161, 1.0), _FS('chest_top', 'chest_top', 'chest_side', 'chest_front')),
    BlockDef('minecraft:trapped_chest', 'Trapped Chest', 'CONTAINER', 'CUBE', 'CARDINAL', (0.485, 0.354, 0.156, 1.0), _FS('chest_top', 'chest_top', 'chest_side', 'trapped_chest_front')),
    BlockDef('minecraft:ender_chest', 'Ender Chest', 'CONTAINER', 'CUBE', 'CARDINAL', (0.123, 0.183, 0.166, 1.0), _FS('ender_chest_top', 'ender_chest_top', 'ender_chest_side', 'ender_chest_front')),
    BlockDef('minecraft:barrel', 'Barrel', 'CONTAINER', 'CUBE', 'BARREL', (0.453, 0.335, 0.192, 1.0), FaceTextures('barrel_side', 'barrel_side', 'barrel_top', 'barrel_bottom', 'barrel_side', 'barrel_side')),
    BlockDef('minecraft:undyed_shulker_box', 'Shulker Box', 'CONTAINER', 'CUBE', 'NONE', (0.546, 0.38, 0.546, 1.0), _U('shulker_top_undyed')),
    BlockDef('minecraft:furnace', 'Furnace', 'CONTAINER', 'CUBE', 'CARDINAL', (0.36, 0.358, 0.358, 1.0), _FS('furnace_top', 'furnace_top', 'furnace_side', 'furnace_front_off')),
    BlockDef('minecraft:blast_furnace', 'Blast Furnace', 'CONTAINER', 'CUBE', 'CARDINAL', (0.422, 0.422, 0.421, 1.0), _FS('blast_furnace_top', 'blast_furnace_top', 'blast_furnace_side', 'blast_furnace_front_off')),
    BlockDef('minecraft:smoker', 'Smoker', 'CONTAINER', 'CUBE', 'CARDINAL', (0.345, 0.296, 0.227, 1.0), _FS('smoker_top', 'smoker_bottom', 'smoker_side', 'smoker_front_off')),
    BlockDef('minecraft:dispenser', 'Dispenser', 'CONTAINER', 'CUBE', 'DISPENSER', (0.479, 0.477, 0.477, 1.0), FaceTextures('furnace_top', 'furnace_top', 'furnace_side', 'dispenser_front_horizontal', 'dispenser_front_vertical', 'furnace_side')),
    BlockDef('minecraft:dropper', 'Dropper', 'CONTAINER', 'CUBE', 'DISPENSER', (0.48, 0.478, 0.478, 1.0), FaceTextures('furnace_top', 'furnace_top', 'furnace_side', 'dropper_front_horizontal', 'dropper_front_vertical', 'furnace_side')),
    BlockDef('minecraft:hopper', 'Hopper', 'CONTAINER', 'CUBE', 'HOPPER', (0.261, 0.258, 0.267, 1.0), _TBS('hopper_top', 'hopper_inside', 'hopper_outside', item_icon='item_hopper')),
    BlockDef('minecraft:crafting_table', 'Crafting Table', 'CONTAINER', 'CUBE', 'NONE', (0.507, 0.414, 0.276, 1.0), FaceTextures('crafting_table_top', 'planks_oak', 'crafting_table_front', 'crafting_table_front', 'crafting_table_side', 'crafting_table_side')),
    BlockDef('minecraft:cartography_table', 'Cartography Table', 'CONTAINER', 'CUBE', 'NONE', (0.276, 0.197, 0.135, 1.0), FaceTextures('cartography_table_top', 'planks_big_oak', 'cartography_table_side3', 'cartography_table_side1', 'cartography_table_side3', 'cartography_table_side2')),
    BlockDef('minecraft:fletching_table', 'Fletching Table', 'CONTAINER', 'CUBE', 'NONE', (0.751, 0.655, 0.508, 1.0), FaceTextures('fletcher_table_top', 'planks_birch', 'fletcher_table_side1', 'fletcher_table_side1', 'fletcher_table_side2', 'fletcher_table_side2')),
    BlockDef('minecraft:smithing_table', 'Smithing Table', 'CONTAINER', 'CUBE', 'NONE', (0.222, 0.146, 0.151, 1.0), FaceTextures('smithing_table_top', 'smithing_table_bottom', 'smithing_table_front', 'smithing_table_front', 'smithing_table_side', 'smithing_table_side')),
    BlockDef('minecraft:loom', 'Loom', 'CONTAINER', 'CUBE', 'NONE', (0.572, 0.397, 0.284, 1.0), FaceTextures('loom_top', 'loom_bottom', 'loom_front', 'loom_side', 'loom_side', 'loom_side')),
    BlockDef('minecraft:bookshelf', 'Bookshelf', 'CONTAINER', 'CUBE', 'NONE', (0.461, 0.371, 0.235, 1.0), _COL('planks_oak', 'bookshelf')),
    BlockDef('minecraft:chiseled_bookshelf', 'Chiseled Bookshelf', 'CONTAINER', 'CUBE', 'NONE', (0.687, 0.555, 0.339, 1.0), FaceTextures('chiseled_bookshelf_top', 'chiseled_bookshelf_top', 'chiseled_bookshelf_empty', 'chiseled_bookshelf_side', 'chiseled_bookshelf_side', 'chiseled_bookshelf_side')),
    BlockDef('minecraft:rail', 'Rail', 'CONTAINER', 'RAIL', 'RAIL_CURVE', (0.49, 0.45, 0.37, 1.0), _U('rail_normal', item_icon='rail_normal'), alpha_mode='CUTOUT'),
    BlockDef('minecraft:golden_rail', 'Powered Rail', 'CONTAINER', 'RAIL', 'RAIL_STRAIGHT', (0.78, 0.61, 0.22, 1.0), _U('rail_golden', item_icon='rail_golden'), alpha_mode='CUTOUT'),
    BlockDef('minecraft:detector_rail', 'Detector Rail', 'CONTAINER', 'RAIL', 'RAIL_STRAIGHT', (0.54, 0.38, 0.32, 1.0), _U('rail_detector', item_icon='rail_detector'), alpha_mode='CUTOUT'),
    BlockDef('minecraft:activator_rail', 'Activator Rail', 'CONTAINER', 'RAIL', 'RAIL_STRAIGHT', (0.56, 0.36, 0.29, 1.0), _U('rail_activator', item_icon='rail_activator'), alpha_mode='CUTOUT'),
    # --- DECOR ---
    BlockDef('minecraft:grass_block', 'Grass Block', 'DECOR', 'CUBE', 'NONE', (0.497, 0.42, 0.257, 1.0), _TBS('grass_carried', 'dirt', 'grass_side_carried')),
    BlockDef('minecraft:podzol', 'Podzol', 'DECOR', 'CUBE', 'NONE', (0.48, 0.344, 0.224, 1.0), _TBS('dirt_podzol_top', 'dirt', 'dirt_podzol_side')),
    BlockDef('minecraft:mycelium', 'Mycelium', 'DECOR', 'CUBE', 'NONE', (0.445, 0.344, 0.282, 1.0), _TBS('mycelium_top', 'dirt', 'mycelium_side')),
    BlockDef('minecraft:dirt', 'Dirt', 'DECOR', 'CUBE', 'NONE', (0.526, 0.378, 0.263, 1.0), _U('dirt')),
    BlockDef('minecraft:coarse_dirt', 'Coarse Dirt', 'DECOR', 'CUBE', 'NONE', (0.468, 0.336, 0.233, 1.0), _U('coarse_dirt')),
    BlockDef('minecraft:dirt_with_roots', 'Rooted Dirt', 'DECOR', 'CUBE', 'NONE', (0.565, 0.406, 0.3, 1.0), _U('dirt_with_roots')),
    BlockDef('minecraft:mud', 'Mud', 'DECOR', 'CUBE', 'NONE', (0.236, 0.225, 0.238, 1.0), _U('mud')),
    BlockDef('minecraft:moss_block', 'Moss Block', 'DECOR', 'CUBE', 'NONE', (0.349, 0.43, 0.178, 1.0), _U('moss_block')),
    BlockDef('minecraft:pale_moss_block', 'Pale Moss Block', 'DECOR', 'CUBE', 'NONE', (0.418, 0.441, 0.412, 1.0), _U('pale_moss_block')),
    BlockDef('minecraft:oak_leaves', 'Oak Leaves', 'DECOR', 'CUBE', 'LEAVES', (0.151, 0.394, 0.037, 1.0), _U('leaves_oak_carried'), alpha_mode='CUTOUT'),
    BlockDef('minecraft:spruce_leaves', 'Spruce Leaves', 'DECOR', 'CUBE', 'LEAVES', (0.186, 0.299, 0.186, 1.0), _U('leaves_spruce_carried'), alpha_mode='CUTOUT'),
    BlockDef('minecraft:birch_leaves', 'Birch Leaves', 'DECOR', 'CUBE', 'LEAVES', (0.254, 0.336, 0.164, 1.0), _U('leaves_birch_carried'), alpha_mode='CUTOUT'),
    BlockDef('minecraft:jungle_leaves', 'Jungle Leaves', 'DECOR', 'CUBE', 'LEAVES', (0.237, 0.448, 0.057, 1.0), _U('leaves_jungle_carried'), alpha_mode='CUTOUT'),
    BlockDef('minecraft:acacia_leaves', 'Acacia Leaves', 'DECOR', 'CUBE', 'LEAVES', (0.176, 0.453, 0.045, 1.0), _U('leaves_acacia_carried'), alpha_mode='CUTOUT'),
    BlockDef('minecraft:dark_oak_leaves', 'Dark Oak Leaves', 'DECOR', 'CUBE', 'LEAVES', (0.173, 0.45, 0.047, 1.0), _U('leaves_big_oak_carried'), alpha_mode='CUTOUT'),
    BlockDef('minecraft:mangrove_leaves', 'Mangrove Leaves', 'DECOR', 'CUBE', 'LEAVES', (0.297, 0.39, 0.149, 1.0), _U('mangrove_leaves_carried'), alpha_mode='CUTOUT'),
    BlockDef('minecraft:cherry_leaves', 'Cherry Leaves', 'DECOR', 'CUBE', 'LEAVES', (0.9, 0.678, 0.761, 1.0), _U('cherry_leaves'), alpha_mode='CUTOUT'),
    BlockDef('minecraft:pale_oak_leaves', 'Pale Oak Leaves', 'DECOR', 'CUBE', 'LEAVES', (0.458, 0.478, 0.449, 1.0), _U('pale_oak_leaves'), alpha_mode='CUTOUT'),
    BlockDef('minecraft:azalea_leaves', 'Azalea Leaves', 'DECOR', 'CUBE', 'LEAVES', (0.354, 0.451, 0.173, 1.0), _U('azalea_leaves'), alpha_mode='CUTOUT'),
    BlockDef('minecraft:azalea_leaves_flowered', 'Flowering Azalea Leaves', 'DECOR', 'CUBE', 'LEAVES', (0.39, 0.436, 0.239, 1.0), _U('azalea_leaves_flowers'), alpha_mode='CUTOUT'),
    BlockDef('minecraft:hay_block', 'Hay Block', 'DECOR', 'PILLAR', 'PILLAR', (0.653, 0.536, 0.15, 1.0), _COL('hay_block_top', 'hay_block_side')),
    BlockDef('minecraft:dried_kelp_block', 'Dried Kelp Block', 'DECOR', 'CUBE', 'NONE', (0.15, 0.192, 0.116, 1.0), FaceTextures('dried_kelp_top', 'dried_kelp_top', 'dried_kelp_side_a', 'dried_kelp_side_b', 'dried_kelp_side_b', 'dried_kelp_side_a')),
    BlockDef('minecraft:bone_block', 'Bone Block', 'DECOR', 'PILLAR', 'PILLAR', (0.9, 0.886, 0.815, 1.0), _COL('bone_block_top', 'bone_block_side')),
    BlockDef('minecraft:sponge', 'Sponge', 'DECOR', 'CUBE', 'NONE', (0.768, 0.754, 0.293, 1.0), _U('sponge')),
    BlockDef('minecraft:melon_block', 'Melon', 'DECOR', 'CUBE', 'NONE', (0.448, 0.573, 0.119, 1.0), _COL('melon_top', 'melon_side')),
    BlockDef('minecraft:pumpkin', 'Pumpkin', 'DECOR', 'CUBE', 'CARDINAL', (0.589, 0.33, 0.068, 1.0), _FS('pumpkin_top', 'pumpkin_top', 'pumpkin_side', 'pumpkin_face_off')),
    BlockDef('minecraft:carved_pumpkin', 'Carved Pumpkin', 'DECOR', 'CUBE', 'CARDINAL', (0.589, 0.33, 0.068, 1.0), _FS('pumpkin_top', 'pumpkin_top', 'pumpkin_side', 'pumpkin_face_off')),
    BlockDef('minecraft:netherrack', 'Netherrack', 'DECOR', 'CUBE', 'NONE', (0.383, 0.151, 0.151, 1.0), _U('netherrack')),
    BlockDef('minecraft:soul_sand', 'Soul Sand', 'DECOR', 'CUBE', 'NONE', (0.319, 0.244, 0.199, 1.0), _U('soul_sand')),
    BlockDef('minecraft:soul_soil', 'Soul Soil', 'DECOR', 'CUBE', 'NONE', (0.297, 0.226, 0.183, 1.0), _U('soul_soil')),
    BlockDef('minecraft:magma', 'Magma Block', 'DECOR', 'CUBE', 'NONE', (0.556, 0.246, 0.121, 1.0), _U('magma'), emission=0.6),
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

_CARDINAL_TO_FDIR = {0: 2, 1: 5, 2: 3, 3: 4}  # north=2, east=5, south=3, west=4
_FDIR_TO_CARDINAL = {v: k for k, v in _CARDINAL_TO_FDIR.items()}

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
    rail_direction: int = 0,
    rail_powered: bool = False,
) -> TagCompound:
    """Build the exact Bedrock 1.26.70 NBT block state compound for a block schema."""
    facing_norm = int(facing) % 4
    half_norm = 1 if int(vertical_half) else 0
    axis_norm = int(pillar_axis) % 3
    dir6 = max(0, min(5, int(six_dir)))

    if state_schema == "NONE":
        return TagCompound({})
    if state_schema == "RAIL_CURVE":
        rdir = max(0, min(9, int(rail_direction)))
        return TagCompound({"rail_direction": TagInt(rdir)})
    if state_schema == "RAIL_STRAIGHT":
        rdir = max(0, min(5, int(rail_direction)))
        return TagCompound(
            {
                "rail_direction": TagInt(rdir),
                "rail_data_bit": TagByte(1 if rail_powered else 0),
            }
        )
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
    if state_schema == "WALL":
        ns = facing_norm in (1, 3)
        return TagCompound(
            {
                "wall_post_bit": TagByte(1),
                "wall_connection_type_north": TagString("short" if ns else "none"),
                "wall_connection_type_south": TagString("short" if ns else "none"),
                "wall_connection_type_east": TagString("none" if ns else "short"),
                "wall_connection_type_west": TagString("none" if ns else "short"),
            }
        )
    if state_schema == "FENCE_GATE":
        return TagCompound(
            {
                "minecraft:cardinal_direction": TagString(_CARDINAL_NAMES[facing_norm]),
                "open_bit": TagByte(0),
                "in_wall_bit": TagByte(0),
            }
        )
    if state_schema == "TRAPDOOR":
        is_open = 1 if int(six_dir) else 0
        return TagCompound(
            {
                "direction": TagInt(_STAIR_WEIRDO_DIRECTION[facing_norm]),
                "open_bit": TagByte(is_open),
                "upside_down_bit": TagByte(half_norm),
            }
        )
    if state_schema == "GLAZED":
        return TagCompound({"facing_direction": TagInt(_CARDINAL_TO_FDIR[facing_norm])})
    if state_schema == "FACING6":
        return TagCompound({"facing_direction": TagInt(dir6)})
    if state_schema == "BULB":
        return TagCompound({"lit": TagByte(0), "powered_bit": TagByte(0)})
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
    if shape in ("PILLAR", "CHAIN"):
        if axis_norm == 1:
            return (0.0, math.pi * 0.5, 0.0)
        if axis_norm == 2:
            return (-math.pi * 0.5, 0.0, 0.0)
        return (0.0, 0.0, 0.0)
    if shape in ("PANE", "WALL", "FENCE_GATE"):
        return (0.0, 0.0, yaw)
    if shape == "TRAPDOOR":
        if int(six_dir):
            # Standing upright open shutter facing cardinal direction
            return (-math.pi * 0.5, 0.0, yaw)
        return (0.0, math.pi if half_norm else 0.0, yaw)
    if shape == "LANTERN":
        return (0.0, math.pi if half_norm else 0.0, 0.0)
    if shape == "RAIL":
        rail_yaws = {
            0: 0.0,
            1: -math.pi * 0.5,
            2: -math.pi * 0.5,
            3: math.pi * 0.5,
            4: 0.0,
            5: math.pi,
            6: 0.0,
            7: -math.pi * 0.5,
            8: math.pi,
            9: math.pi * 0.5,
        }
        return (0.0, 0.0, rail_yaws.get(int(six_dir), 0.0))
    if shape == "ROD" or state_schema == "FACING6":
        rod_eulers = {
            0: (math.pi, 0.0, 0.0),
            1: (0.0, 0.0, 0.0),
            2: (-math.pi * 0.5, 0.0, 0.0),
            3: (math.pi * 0.5, 0.0, 0.0),
            4: (0.0, -math.pi * 0.5, 0.0),
            5: (0.0, math.pi * 0.5, 0.0),
        }
        return rod_eulers.get(six_dir, (0.0, 0.0, 0.0))
    if state_schema in ("CARDINAL", "GLAZED"):
        return (0.0, 0.0, _FRONT_SOUTH_YAW[facing_norm])
    if state_schema == "BARREL":
        barrel_eulers = {
            0: (math.pi, 0.0, 0.0),
            1: (0.0, 0.0, 0.0),
            2: (-math.pi * 0.5, 0.0, 0.0),
            3: (math.pi * 0.5, 0.0, 0.0),
            4: (0.0, -math.pi * 0.5, 0.0),
            5: (0.0, math.pi * 0.5, 0.0),
        }
        return barrel_eulers.get(six_dir, (0.0, 0.0, 0.0))
    if state_schema == "DISPENSER":
        disp_eulers = {
            0: (-math.pi * 0.5, 0.0, 0.0),
            1: (math.pi * 0.5, 0.0, 0.0),
            2: (0.0, 0.0, math.pi),
            3: (0.0, 0.0, 0.0),
            4: (0.0, 0.0, -math.pi * 0.5),
            5: (0.0, 0.0, math.pi * 0.5),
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
    six_dir = 0 if state_schema == "TRAPDOOR" else (1 if state_schema in ("BARREL", "FACING6") else (0 if state_schema == "HOPPER" else 3))

    if "weirdo_direction" in states and isinstance(states["weirdo_direction"], TagInt):
        facing = _WEIRDO_TO_FACING.get(states["weirdo_direction"].value, 0)
    if "direction" in states and isinstance(states["direction"], TagInt):
        facing = _WEIRDO_TO_FACING.get(states["direction"].value, 0)
    if "upside_down_bit" in states and isinstance(states["upside_down_bit"], TagByte):
        half = 1 if states["upside_down_bit"].value else 0
    if state_schema == "TRAPDOOR" and "open_bit" in states and isinstance(states["open_bit"], TagByte):
        six_dir = 1 if states["open_bit"].value else 0
    if "minecraft:vertical_half" in states and isinstance(states["minecraft:vertical_half"], TagString):
        half = 1 if states["minecraft:vertical_half"].value == "top" else 0
    if "pillar_axis" in states and isinstance(states["pillar_axis"], TagString):
        axis = _PILLAR_TO_AXIS.get(states["pillar_axis"].value, 0)
    if "minecraft:cardinal_direction" in states and isinstance(states["minecraft:cardinal_direction"], TagString):
        facing = _CARDINAL_TO_FACING.get(states["minecraft:cardinal_direction"].value, 2)
    if "facing_direction" in states and isinstance(states["facing_direction"], TagInt):
        six_dir = states["facing_direction"].value
        if six_dir in _FDIR_TO_CARDINAL:
            facing = _FDIR_TO_CARDINAL[six_dir]
    if "hanging" in states and isinstance(states["hanging"], TagByte):
        half = 1 if states["hanging"].value else 0
    if "rail_direction" in states and isinstance(states["rail_direction"], TagInt):
        six_dir = max(0, min(9, int(states["rail_direction"].value)))
    if state_schema == "WALL":
        north_conn = states.get("wall_connection_type_north")
        if isinstance(north_conn, TagString) and north_conn.value != "none":
            facing = 1
        else:
            facing = 0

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
    if "direction" in updated:
        updated["direction"] = TagInt(_STAIR_WEIRDO_DIRECTION[facing_norm])
    if "upside_down_bit" in updated:
        updated["upside_down_bit"] = TagByte(half_norm)
    if "direction" in updated and "open_bit" in updated:
        updated["open_bit"] = TagByte(1 if int(six_dir) else 0)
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
