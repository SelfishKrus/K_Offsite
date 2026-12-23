"""Image-led Blender UI panels: Official Minecraft icon palette, Map/Realm import, container status, and export."""

from __future__ import annotations

import bpy
from bpy.props import (
    BoolProperty,
    CollectionProperty,
    EnumProperty,
    FloatProperty,
    FloatVectorProperty,
    IntProperty,
    IntVectorProperty,
    StringProperty,
)

from . import realms_client
from .catalog import CATEGORIES, SHAPE_ITEMS, STATE_SCHEMA_ITEMS
from .glass_logic import is_connected_glass_block, sync_scene_glass
from .icons import get_icon_id
from .mcpack import ANIMATION_MODES, sanitize_slug
from .rail_logic import (
    RAIL_DIRECTION_LABELS,
    is_rail_block_id,
    rail_direction_to_variant_and_euler,
    sync_scene_rails,
)
from .scene_grid import (
    count_offsite_blocks,
    count_offsite_groups,
    count_preserved_containers,
    ensure_block_mesh,
    ensure_rail_mesh,
    get_all_block_defs,
    get_block_def,
    is_group_edit_active,
    is_offsite_block_object,
    is_offsite_exportable_object,
    is_offsite_group_object,
)

_ANCHOR_ITEMS = [
    ("ORIGIN", "Blender Origin (0,0,0) -> Target", "Blender (0,0,0) lands at exact Minecraft Target (X,Y,Z)"),
    ("BOUNDS_MIN", "Build Min Corner -> Target", "Minimum (X,Y,Z) corner of the build lands at Target (X,Y,Z)"),
]

_EMPTY_SPACE_ITEMS = [
    ("KEEP_TERRAIN", "Preserve Terrain (Void)", "Leave unimported empty cells untouched (-1 structure void)"),
    ("CARVE_AIR", "Carve Entire Box (Air)", "Overwrite all empty bounding-box cells with minecraft:air"),
]

_CLICK_ACTION_ITEMS = [
    ("ADD", "Add", "Clicking a block icon adds it at the 3D Cursor (native Shift+A workflow)", "ADD", 0),
    ("REPLACE", "Swap", "Clicking a block icon swaps all selected Offsite blocks and Block Groups to that type", "UV_SYNC_SELECT", 1),
]

_IMPORT_SOURCE_ITEMS = [
    ("WORLD_DIR", "World Folder", "Local Bedrock world or downloaded Realm world folder (contains db/)", "FILE_FOLDER", 0),
    ("ARCHIVE_FILE", ".mcworld / .mcstructure", "Bedrock .mcworld archive or .mcstructure file", "PACKAGE", 1),
    ("REALM_CLOUD", "Realm Cloud", "Sign in with Xbox/Microsoft to download a Realm map directly", "WORLD", 2),
]

_DIMENSION_ITEMS = [
    ("0", "Overworld", "Bedrock Overworld (Y: -64..319)"),
    ("1", "Nether", "Bedrock Nether (Y: 0..127)"),
    ("2", "The End", "Bedrock The End (Y: 0..255)"),
]

# Module-level cache prevents Blender C-RNA dangling string pointers on dynamic EnumProperty callbacks
_PALETTE_ENUM_CACHE: list[tuple[str, str, str, int, int]] = []


def _get_active_block_enum_items(self, context: bpy.types.Context | None):
    global _PALETTE_ENUM_CACHE
    scene = context.scene if context is not None else bpy.context.scene
    all_defs = get_all_block_defs(scene)
    items: list[tuple[str, str, str, int, int]] = []
    for idx, bdef in enumerate(all_defs):
        items.append(
            (
                bdef.block_id,
                bdef.label,
                f"{bdef.label} ({bdef.block_id})",
                get_icon_id(bdef.block_id),
                idx,
            )
        )
    _PALETTE_ENUM_CACHE = items
    return _PALETTE_ENUM_CACHE


def _on_active_block_enum_update(self, context: bpy.types.Context) -> None:
    if self.active_block_enum and self.active_block_id != self.active_block_enum:
        self.active_block_id = self.active_block_enum


def _on_active_block_id_update(self, context: bpy.types.Context) -> None:
    try:
        if self.active_block_id and self.active_block_enum != self.active_block_id:
            self.active_block_enum = self.active_block_id
    except TypeError:
        pass


def _on_waterlogged_update(self, context: bpy.types.Context) -> None:
    obj = getattr(self, "id_data", None)
    if obj is not None and isinstance(obj, bpy.types.Object) and self.is_offsite_block and self.block_id:
        scene = context.scene if context is not None else bpy.context.scene
        if is_rail_block_id(self.block_id):
            variant, _ = rail_direction_to_variant_and_euler(int(self.rail_direction))
            obj.data = ensure_rail_mesh(
                scene,
                self.block_id,
                variant=variant,
                powered=bool(self.rail_powered),
                waterlogged=bool(self.waterlogged),
            )
        else:
            obj.data = ensure_block_mesh(scene, self.block_id, waterlogged=bool(self.waterlogged))
            if is_connected_glass_block(scene, self.block_id):
                sync_scene_glass(scene, force=True)


def _on_rail_powered_update(self, context: bpy.types.Context) -> None:
    obj = getattr(self, "id_data", None)
    if obj is not None and isinstance(obj, bpy.types.Object) and self.is_offsite_block and is_rail_block_id(self.block_id):
        scene = context.scene if context is not None else bpy.context.scene
        sync_scene_rails(scene, newly_touched=[obj])


def _on_palette_filter_update(self, context: bpy.types.Context) -> None:
    if self.palette_page != 0:
        self.palette_page = 0


class OffsiteObjectProps(bpy.types.PropertyGroup):
    """Per-object metadata copied automatically by Blender on Shift+D, Alt+D, and Copy/Paste."""

    is_offsite_block: BoolProperty(name="Is Offsite Block", default=False)
    is_offsite_group: BoolProperty(name="Is Offsite Block Group", default=False)
    group_collection_name: StringProperty(name="Group Source Collection", default="")
    block_id: StringProperty(name="Bedrock Block ID", default="")
    waterlogged: BoolProperty(
        name="Waterlogged",
        description="Place water in Layer 1 of this block inside Minecraft Bedrock",
        default=False,
        update=_on_waterlogged_update,
    )
    rail_direction: IntProperty(
        name="Rail Direction",
        description="Bedrock rail_direction (0..9): 0-1 flat, 2-5 ascending slopes, 6-9 curves",
        default=0,
        min=0,
        max=9,
    )
    rail_powered: BoolProperty(
        name="Powered / Switched",
        description="Power golden/detector/activator rails (rail_data_bit=1) or switch a curved rail T-junction 1:1 with MC redstone",
        default=False,
        update=_on_rail_powered_update,
    )
    rail_manual_lock: BoolProperty(
        name="Lock Rail Shape",
        description="Freeze this rail's shape so adjacent rail edits do not alter it",
        default=False,
    )
    raw_states_b64: StringProperty(
        name="Raw Bedrock States (NBT)",
        description="Lossless base64 Little-Endian NBT compound of imported Bedrock block states",
        default="",
    )
    block_entity_b64: StringProperty(
        name="BlockEntity Data (NBT)",
        description="Lossless base64 Little-Endian NBT compound preserving container items, signs, and special block data",
        default="",
    )
    block_entity_summary: StringProperty(
        name="Special Status Summary",
        description="Human-readable summary of preserved container/special block entity status",
        default="",
    )
    imported_rot_euler: FloatVectorProperty(name="Imported Rotation", size=3, default=(0.0, 0.0, 0.0))


class OffsiteCustomBlockItem(bpy.types.PropertyGroup):
    block_id: StringProperty(name="Block ID", default="minecraft:crying_obsidian")
    label: StringProperty(name="Label", default="Crying Obsidian")
    shape: EnumProperty(name="Shape", items=SHAPE_ITEMS, default="CUBE")
    state_schema: EnumProperty(name="State Schema", items=STATE_SCHEMA_ITEMS, default="NONE")
    color: FloatVectorProperty(
        name="Color",
        subtype="COLOR",
        size=3,
        min=0.0,
        max=1.0,
        default=(0.55, 0.36, 0.78),
    )


class OffsiteDetectedWorldItem(bpy.types.PropertyGroup):
    name: StringProperty(name="World Name", default="")
    path: StringProperty(name="World Path", default="")


class OffsiteCloudRealmItem(bpy.types.PropertyGroup):
    realm_id: IntProperty(name="Realm ID", default=0)
    name: StringProperty(name="Realm Name", default="")
    active_slot: IntProperty(name="Active Slot", default=1)


class OffsiteSceneSettings(bpy.types.PropertyGroup):
    # Image-led palette state
    category_filter: EnumProperty(
        name="Category",
        items=CATEGORIES,
        default="ALL",
        update=_on_palette_filter_update,
    )
    search_filter: StringProperty(name="Search", default="", update=_on_palette_filter_update)
    palette_page: IntProperty(name="Palette Page", default=0, min=0)
    spawn_offset: FloatVectorProperty(
        name="Spawn Offset",
        description="Coordinate offset (X, Y, Z) added when spawning blocks (supports decimal precision such as 0.5)",
        size=3,
        default=(0.0, 0.0, 0.0),
        precision=2,
        step=50,
        subtype="XYZ",
    )
    click_action: EnumProperty(name="Icon Click Mode", items=_CLICK_ACTION_ITEMS, default="ADD")
    active_block_id: StringProperty(
        name="Active Block ID",
        default="minecraft:stone_bricks",
        update=_on_active_block_id_update,
    )
    active_block_enum: EnumProperty(
        name="Active Block",
        description="Official Minecraft Bedrock block gallery",
        items=_get_active_block_enum_items,
        update=_on_active_block_enum_update,
    )

    # Custom block creator
    custom_blocks: CollectionProperty(type=OffsiteCustomBlockItem)
    custom_block_id: StringProperty(name="Block ID", default="minecraft:crying_obsidian")
    custom_block_label: StringProperty(name="Label", default="")
    custom_block_shape: EnumProperty(name="Shape", items=SHAPE_ITEMS, default="CUBE")
    custom_block_schema: EnumProperty(name="State Schema", items=STATE_SCHEMA_ITEMS, default="NONE")
    custom_block_color: FloatVectorProperty(
        name="Color",
        subtype="COLOR",
        size=3,
        min=0.0,
        max=1.0,
        default=(0.55, 0.36, 0.78),
    )

    # Map & Realm region import settings
    import_source_mode: EnumProperty(name="Source", items=_IMPORT_SOURCE_ITEMS, default="WORLD_DIR")
    import_world_dir: StringProperty(name="World Folder", subtype="DIR_PATH", default="")
    import_archive_path: StringProperty(name="Map File", subtype="FILE_PATH", default="")
    import_dimension: EnumProperty(name="Dimension", items=_DIMENSION_ITEMS, default="0")
    import_min: IntVectorProperty(name="From (X1, Y1, Z1)", size=3, default=(-16, 60, -16))
    import_max: IntVectorProperty(name="To (X2, Y2, Z2)", size=3, default=(16, 80, 16))
    import_use_structure_bounds: BoolProperty(
        name="Use Full Structure Bounds",
        description="When importing .mcstructure, import the entire file instead of cropping to From..To",
        default=True,
    )
    import_clear_existing: BoolProperty(
        name="Clear Existing Blocks on Import",
        description="Remove previously placed Offsite blocks before importing the selected map region",
        default=True,
    )
    detected_worlds: CollectionProperty(type=OffsiteDetectedWorldItem)

    # Cloud Realms download state
    cloud_realms: CollectionProperty(type=OffsiteCloudRealmItem)
    selected_realm_id: IntProperty(name="Selected Realm ID", default=0)
    selected_realm_slot: IntProperty(name="Selected Realm Slot", default=1)
    realm_device_code: StringProperty(name="Device Code", default="")
    realm_device_uri: StringProperty(name="Device URI", default="")
    realm_status_text: StringProperty(name="Realm Status", default="")
    realm_cached_mcworld: StringProperty(name="Cached Realm .mcworld", default="")

    # Imported region tracking (drives region-scoped replacement on export back)
    has_imported_region: BoolProperty(name="Has Imported Region", default=False)
    replace_imported_region: BoolProperty(
        name="Replace Edited & Deleted Blocks",
        description="Write minecraft:air for deleted blocks inside the imported coordinate range while keeping surrounding terrain untouched",
        default=True,
    )
    imported_min: IntVectorProperty(name="Imported Min", size=3, default=(0, 64, 0))
    imported_max: IntVectorProperty(name="Imported Max", size=3, default=(0, 64, 0))
    imported_dimension: EnumProperty(name="Imported Dimension", items=_DIMENSION_ITEMS, default="0")
    imported_source_kind: StringProperty(name="Imported Source Kind", default="")
    imported_source_path: StringProperty(name="Imported Source Path", default="")

    # Box fill & mesh voxelizer
    box_min: IntVectorProperty(name="Min", size=3, default=(0, 0, 0))
    box_max: IntVectorProperty(name="Max", size=3, default=(4, 4, 0))
    voxelize_from_boundary: BoolProperty(
        name="Voxelize from Boundary",
        description="Align 1m voxel cells to the mesh bounding box edge (e.g. a 3x3x3m cube voxelizes into 3x3x3 blocks)",
        default=True,
    )
    voxelize_fill_interior: BoolProperty(name="Fill Interior", default=True)
    voxelize_match_color: BoolProperty(name="Match Material Color", default=True)
    voxelize_group_output: BoolProperty(
        name="Group Result (Block Group)",
        description="Group voxelized blocks into a single modifier-ready Block Group by default (Tab to edit, Ctrl+Alt+G to ungroup)",
        default=True,
    )
    voxelize_remove_original: BoolProperty(
        name="Remove Original Mesh",
        description="Delete the source mesh object after voxelizing it into Bedrock blocks (Ctrl+Z to undo)",
        default=True,
    )

    # Realm Behavior Pack export settings
    pack_name: StringProperty(name="Pack Name", default="Offsite Build")
    build_slug: StringProperty(name="Function Slug", default="my_build")
    pack_version: IntVectorProperty(name="Version", size=3, min=0, default=(1, 0, 0))
    target_x: IntProperty(name="Target X", default=0)
    target_y: IntProperty(name="Target Y", default=64)
    target_z: IntProperty(name="Target Z", default=0)
    anchor_mode: EnumProperty(name="Anchor", items=_ANCHOR_ITEMS, default="ORIGIN")
    empty_space_mode: EnumProperty(name="Empty Cells", items=_EMPTY_SPACE_ITEMS, default="KEEP_TERRAIN")
    animation_mode: EnumProperty(name="Animation", items=ANIMATION_MODES, default="none")
    animation_seconds: FloatProperty(name="Duration (s)", min=0.0, max=60.0, default=1.0)
    validate_overworld_height: BoolProperty(name="Overworld Y Guard (-64..319)", default=True)
    deterministic_uuid: BoolProperty(name="Stable Pack UUID", default=True)
    also_export_unpacked: BoolProperty(name="Also Write Unpacked Folder", default=False)

    # Last export feedback
    last_export_path: StringProperty(name="Last Export Path", default="")
    last_deploy_command: StringProperty(name="Deploy Command", default="")
    last_export_summary: StringProperty(name="Export Summary", default="")

    # Active in-place BlockGroup Edit Source state
    editing_group_collection: StringProperty(name="Editing Group Collection", default="")
    editing_group_host: StringProperty(name="Editing Group Host", default="")


class VIEW3D_PT_offsite_palette(bpy.types.Panel):
    bl_label = "Offsite — Block Palette"
    bl_idname = "VIEW3D_PT_offsite_main"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Offsite"

    def draw(self, context: bpy.types.Context) -> None:
        layout = self.layout
        scene = context.scene
        settings = scene.offsite
        bdef = get_block_def(scene, settings.active_block_id)
        block_count = count_offsite_blocks(scene)
        group_count = count_offsite_groups(scene)
        container_count = count_preserved_containers(scene)

        hero = layout.box()
        split = hero.split(factor=0.42, align=True)
        left = split.column(align=True)
        left.template_icon_view(
            settings,
            "active_block_enum",
            show_labels=False,
            scale=4.5,
            scale_popup=5.0,
        )

        right = split.column(align=True)
        right.label(text=bdef.label)
        parts = [f"{block_count} blocks"]
        if group_count:
            parts.append(f"{group_count} grp")
        if container_count:
            parts.append(f"{container_count} BE")
        right.label(text=" | ".join(parts), icon="MESH_CUBE")

        act_row = right.row(align=True)
        act_row.scale_y = 1.2
        act_row.operator("offsite.spawn_block", text="", icon="ADD")
        act_row.operator("offsite.replace_selected", text="", icon="UV_SYNC_SELECT")
        act_row.operator("offsite.snap_selected", text="", icon="SNAP_GRID")

        snap_on = bool(scene.tool_settings.use_snap)
        snap_row = right.row(align=True)
        snap_row.operator(
            "offsite.toggle_grid_snap",
            text="1m / 90°",
            icon="SNAP_ON" if snap_on else "SNAP_OFF",
            depress=snap_on,
        )
        snap_row.operator("offsite.init_session", text="", icon="FILE_REFRESH")

        # Selected block properties, group controls, & preserved container/BlockEntity status badge
        active_obj = context.active_object
        editing_group = is_group_edit_active(scene)
        selected_exportable = [o for o in context.selected_objects if is_offsite_exportable_object(o)]
        if editing_group:
            ed_box = hero.box()
            ed_label = settings.editing_group_host or settings.editing_group_collection
            ed_box.label(text=f"Editing: {ed_label}", icon="OUTLINER_COLLECTION")
            ed_box.operator(
                "offsite.toggle_edit_group",
                text="Exit Group Edit (Tab)",
                icon="CHECKMARK",
                depress=True,
            )
        if is_offsite_block_object(active_obj):
            hero.prop(active_obj.offsite_block, "waterlogged", icon="MOD_FLUIDSIM")
            if is_rail_block_id(active_obj.offsite_block.block_id):
                rbox = hero.box()
                rdir = int(active_obj.offsite_block.rail_direction)
                rbox.label(text=f"Rail: {RAIL_DIRECTION_LABELS.get(rdir, str(rdir))}", icon="CURVE_PATH")
                rrow = rbox.row(align=True)
                rrow.prop(active_obj.offsite_block, "rail_powered", icon="LIGHT_SUN")
                rrow.prop(active_obj.offsite_block, "rail_manual_lock", text="Lock", icon="LOCKED")
            if active_obj.offsite_block.block_entity_summary:
                be_box = hero.box()
                be_box.label(text=active_obj.offsite_block.block_entity_summary, icon="PACKAGE")
        elif is_offsite_group_object(active_obj):
            grp_row = hero.row(align=True)
            grp_row.operator("offsite.toggle_edit_group", text="Edit Source (Tab)", icon="OUTLINER_COLLECTION")
            grp_row.operator("offsite.ungroup_blocks", text="Ungroup (Ctrl+Alt+G)", icon="MOD_EXPLODE")
            mod_row = hero.row(align=True)
            op_arr = mod_row.operator("offsite.add_group_modifier", text="+ Array", icon="MOD_ARRAY")
            op_arr.modifier_type = "ARRAY"
            op_mir = mod_row.operator("offsite.add_group_modifier", text="+ Mirror", icon="MOD_MIRROR")
            op_mir.modifier_type = "MIRROR"

        if len(selected_exportable) >= 2 and not editing_group:
            hero.operator(
                "offsite.group_selected_blocks",
                text=f"Group Selected ({len(selected_exportable)}) [Ctrl+G]",
                icon="GROUP",
            )

        # Explicit Add Block / Swap Selected buttons (choosing a block icon below only selects it!)
        spawn_row = layout.row(align=True)
        spawn_row.scale_y = 1.25
        spawn_row.operator("offsite.spawn_block", text="Add Block", icon="ADD")
        spawn_row.operator("offsite.replace_selected", text="Swap Selected", icon="UV_SYNC_SELECT")

        # Spawn Coordinate Offset (X, Y, Z)
        off_row = layout.row(align=True)
        off_row.label(text="Offset:")
        off_row.prop(settings, "spawn_offset", text="")
        if any(abs(float(v)) > 1e-6 for v in settings.spawn_offset):
            off_row.operator("offsite.reset_spawn_offset", text="", icon="LOOP_BACK")

        cat_row = layout.row(align=True)
        cat_row.prop(settings, "category_filter", expand=True, icon_only=True)

        layout.prop(settings, "search_filter", text="", icon="VIEWZOOM")

        # Image-led Creative Inventory Icon Grid (select-only; never auto-spawns)
        query = settings.search_filter.strip().lower()
        cat = settings.category_filter
        all_defs = get_all_block_defs(scene)
        filtered = [
            b
            for b in all_defs
            if (cat == "ALL" or b.category == cat or b.category == "CUSTOM")
            and (not query or query in b.label.lower() or query in b.block_id.lower())
        ]

        page_size = 100
        total_filtered = len(filtered)
        max_page = max(0, (total_filtered - 1) // page_size)
        cur_page = max(0, min(int(settings.palette_page), max_page))
        page_items = filtered[cur_page * page_size : (cur_page + 1) * page_size]

        grid_box = layout.box()
        grid = grid_box.grid_flow(row_major=True, columns=5, even_columns=True, align=True)
        for item in page_items:
            cell = grid.column(align=True)
            cell.scale_x = 1.45
            cell.scale_y = 1.45
            icon_id = get_icon_id(item.block_id)
            is_sel = item.block_id == settings.active_block_id
            op = cell.operator(
                "offsite.select_block",
                text="",
                icon_value=icon_id,
                depress=is_sel,
            )
            op.block_id = item.block_id

        if total_filtered > page_size:
            p_start = cur_page * page_size + 1
            p_end = min(total_filtered, (cur_page + 1) * page_size)
            pg_row = layout.row(align=True)
            op_prev = pg_row.operator("offsite.palette_page", text="", icon="TRIA_LEFT")
            op_prev.delta = -1
            op_prev.max_page = max_page
            pg_row.label(text=f"{p_start}-{p_end} / {total_filtered}")
            op_next = pg_row.operator("offsite.palette_page", text="", icon="TRIA_RIGHT")
            op_next.delta = 1
            op_next.max_page = max_page

        foot = layout.row(align=True)
        foot.operator("offsite.load_sample_pavilion", text="Pavilion", icon="HOME")
        foot.operator("offsite.clear_build", text="", icon="TRASH")


class VIEW3D_PT_offsite_import(bpy.types.Panel):
    bl_label = "Import Map / Realm Region"
    bl_idname = "VIEW3D_PT_offsite_import"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Offsite"

    def draw(self, context: bpy.types.Context) -> None:
        layout = self.layout
        settings = context.scene.offsite

        src_row = layout.row(align=True)
        src_row.prop(settings, "import_source_mode", expand=True)

        src_box = layout.box()
        if settings.import_source_mode == "WORLD_DIR":
            src_box.prop(settings, "import_world_dir", text="")
            src_box.operator("offsite.scan_local_worlds", text="Scan Local / Downloaded Realms", icon="VIEWZOOM")
            for w in settings.detected_worlds[:6]:
                op = src_box.operator(
                    "offsite.use_detected_world",
                    text=w.name,
                    icon="WORLD",
                    depress=(settings.import_world_dir == w.path),
                )
                op.world_path = w.path
        elif settings.import_source_mode == "ARCHIVE_FILE":
            src_box.prop(settings, "import_archive_path", text="")
            if settings.import_archive_path.lower().endswith(".mcstructure"):
                src_box.prop(settings, "import_use_structure_bounds")
        else:  # REALM_CLOUD
            signed_in = realms_client.is_signed_in()
            auth_row = src_box.row(align=True)
            auth_row.operator(
                "offsite.realm_start_login",
                text="Sign In" if not signed_in else "Re-Auth",
                icon="URL",
            )
            auth_row.operator(
                "offsite.realm_complete_login",
                text="Refresh Realms" if signed_in and not settings.realm_device_code else "Complete Sign-In",
                icon="FILE_REFRESH",
            )
            if settings.realm_device_code:
                src_box.label(text=f"Code: {settings.realm_device_code} ({settings.realm_device_uri})", icon="KEYINGSET")
            if settings.realm_status_text:
                src_box.label(text=settings.realm_status_text)
            for r in settings.cloud_realms:
                op = src_box.operator(
                    "offsite.select_cloud_realm",
                    text=f"{r.name} (Slot {r.active_slot})",
                    icon="WORLD",
                    depress=(settings.selected_realm_id == r.realm_id),
                )
                op.realm_id = r.realm_id
                op.active_slot = r.active_slot

        coord_box = layout.box()
        coord_box.prop(settings, "import_dimension", text="Dim")
        coord_box.prop(settings, "import_min")
        coord_box.prop(settings, "import_max")
        coord_box.prop(settings, "import_clear_existing")

        col = layout.column(align=True)
        col.scale_y = 1.25
        if settings.import_source_mode == "REALM_CLOUD":
            col.operator("offsite.realm_download_import", text="Download Realm & Import Region", icon="IMPORT")
        else:
            col.operator("offsite.import_map_region", text="Import Map Region", icon="IMPORT")


class VIEW3D_PT_offsite_tools(bpy.types.Panel):
    bl_label = "Tools & Custom Blocks"
    bl_idname = "VIEW3D_PT_offsite_tools"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Offsite"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context: bpy.types.Context) -> None:
        layout = self.layout
        settings = context.scene.offsite

        grp_panel = layout.box()
        grp_panel.label(text="Block Groups & Native Modifiers", icon="GROUP")
        g1 = grp_panel.row(align=True)
        g1.operator("offsite.group_selected_blocks", text="Group (Ctrl+G)", icon="GROUP")
        g1.operator("offsite.ungroup_blocks", text="Ungroup (Ctrl+Alt+G)", icon="MOD_EXPLODE")
        g2 = grp_panel.row(align=True)
        g2.operator(
            "offsite.toggle_edit_group",
            text="Exit Edit (Tab)" if is_group_edit_active(context.scene) else "Edit Source (Tab)",
            icon="OUTLINER_COLLECTION",
            depress=is_group_edit_active(context.scene),
        )
        op_a = g2.operator("offsite.add_group_modifier", text="+ Array", icon="MOD_ARRAY")
        op_a.modifier_type = "ARRAY"
        op_m = g2.operator("offsite.add_group_modifier", text="+ Mirror", icon="MOD_MIRROR")
        op_m.modifier_type = "MIRROR"
        grp_panel.label(text="Shortcuts: Ctrl+G Group | Tab Edit | Ctrl+Alt+G Ungroup", icon="INFO")

        box_panel = layout.box()
        box_panel.label(text="Box Fill (Grid Coords)", icon="CUBE")
        box_panel.prop(settings, "box_min")
        box_panel.prop(settings, "box_max")
        brow = box_panel.row(align=True)
        op_s = brow.operator("offsite.fill_box", text="Solid")
        op_s.mode = "SOLID"
        op_h = brow.operator("offsite.fill_box", text="Hollow")
        op_h.mode = "HOLLOW"
        op_c = brow.operator("offsite.fill_box", text="Clear", icon="X")
        op_c.mode = "CLEAR"

        vox_panel = layout.box()
        vox_panel.label(text="Mesh to Bedrock Blocks", icon="MOD_REMESH")
        vox_panel.prop(settings, "voxelize_from_boundary")
        vox_panel.prop(settings, "voxelize_fill_interior")
        vox_panel.prop(settings, "voxelize_match_color")
        vox_panel.prop(settings, "voxelize_group_output")
        vox_panel.prop(settings, "voxelize_remove_original")
        vox_panel.operator("offsite.voxelize_mesh", text="Voxelize Selected Mesh", icon="MESH_GRID")

        custom_box = layout.box()
        custom_box.label(text="Add Custom Bedrock Block", icon="ADD")
        custom_box.prop(settings, "custom_block_id", text="ID")
        custom_box.prop(settings, "custom_block_label", text="Label")
        custom_box.prop(settings, "custom_block_shape", text="Shape")
        custom_box.prop(settings, "custom_block_schema", text="States")
        custom_box.prop(settings, "custom_block_color", text="Color")
        custom_box.operator("offsite.add_custom_block", text="Add to Palette", icon="PLUS")


class VIEW3D_PT_offsite_export(bpy.types.Panel):
    bl_label = "Export / Replace Back"
    bl_idname = "VIEW3D_PT_offsite_export"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Offsite"

    def draw(self, context: bpy.types.Context) -> None:
        layout = self.layout
        settings = context.scene.offsite

        if settings.has_imported_region:
            reg_box = layout.box()
            rmin = tuple(settings.imported_min)
            rmax = tuple(settings.imported_max)
            reg_box.label(text=f"Imported: {rmin}..{rmax}", icon="CHECKMARK")
            reg_box.prop(settings, "replace_imported_region")

        layout.prop(settings, "pack_name")
        layout.prop(settings, "build_slug")
        layout.prop(settings, "pack_version")

        coord_box = layout.box()
        coord_box.label(text="Target Minecraft Coordinates", icon="ORIENTATION_GLOBAL")
        crow = coord_box.row(align=True)
        crow.prop(settings, "target_x", text="X")
        crow.prop(settings, "target_y", text="Y")
        crow.prop(settings, "target_z", text="Z")
        coord_box.prop(settings, "anchor_mode", text="")
        coord_box.prop(settings, "validate_overworld_height")

        opt_box = layout.box()
        opt_box.prop(settings, "empty_space_mode", text="")
        opt_box.prop(settings, "animation_mode", text="")
        if settings.animation_mode != "none":
            opt_box.prop(settings, "animation_seconds")
        opt_box.prop(settings, "deterministic_uuid")
        opt_box.prop(settings, "also_export_unpacked")

        col = layout.column(align=True)
        col.scale_y = 1.3
        exp_label = "Export .mcpack (Replace on Realm)" if (settings.has_imported_region and settings.replace_imported_region) else "Export .mcpack for Realm"
        col.operator("offsite.export_mcpack", text=exp_label, icon="EXPORT")

        if settings.has_imported_region and settings.imported_source_kind in ("WORLD_DIR", "MCWORLD"):
            layout.operator("offsite.export_back_world", text="Patch Local World / .mcworld Directly", icon="FILE_TICK")

        slug = sanitize_slug(settings.build_slug or settings.pack_name, fallback="build")
        deploy_cmd = settings.last_deploy_command or f"/function offsite/{slug}/deploy"
        cmd_box = layout.box()
        cmd_row = cmd_box.row(align=True)
        cmd_row.label(text=deploy_cmd, icon="CONSOLE")
        op_copy = cmd_row.operator("offsite.copy_command", text="", icon="COPYDOWN")
        op_copy.command = deploy_cmd
        if settings.last_export_summary:
            cmd_box.label(text=settings.last_export_summary, icon="CHECKMARK")


def _make_category_menu_cls(cat_id: str, cat_label: str):
    def draw(self, context: bpy.types.Context) -> None:
        layout = self.layout
        for bdef in get_all_block_defs(context.scene):
            if bdef.category != cat_id:
                continue
            op = layout.operator(
                "offsite.palette_click",
                text=bdef.label,
                icon_value=get_icon_id(bdef.block_id),
            )
            op.block_id = bdef.block_id
            op.force_add = True
            op.force_replace = False

    return type(
        f"VIEW3D_MT_offsite_add_{cat_id.lower()}",
        (bpy.types.Menu,),
        {
            "bl_idname": f"VIEW3D_MT_offsite_add_{cat_id.lower()}",
            "bl_label": cat_label,
            "draw": draw,
        },
    )


_CATEGORY_MENUS = tuple(
    _make_category_menu_cls(cid, clabel) for cid, clabel, _desc, _icon, _idx in CATEGORIES if cid != "ALL"
)


class VIEW3D_MT_offsite_add(bpy.types.Menu):
    bl_idname = "VIEW3D_MT_offsite_add"
    bl_label = "Offsite Bedrock Block"

    def draw(self, context: bpy.types.Context) -> None:
        layout = self.layout
        for cid, clabel, _desc, bicon, _idx in CATEGORIES:
            if cid == "ALL":
                continue
            layout.menu(f"VIEW3D_MT_offsite_add_{cid.lower()}", text=clabel, icon=bicon)


def draw_shift_a_menu(self, context: bpy.types.Context) -> None:
    self.layout.separator()
    self.layout.menu(
        VIEW3D_MT_offsite_add.bl_idname,
        text="Offsite Bedrock Block",
        icon_value=get_icon_id("minecraft:grass_block"),
    )


CLASSES = (
    OffsiteObjectProps,
    OffsiteCustomBlockItem,
    OffsiteDetectedWorldItem,
    OffsiteCloudRealmItem,
    OffsiteSceneSettings,
    VIEW3D_PT_offsite_palette,
    VIEW3D_PT_offsite_import,
    VIEW3D_PT_offsite_tools,
    VIEW3D_PT_offsite_export,
    *_CATEGORY_MENUS,
    VIEW3D_MT_offsite_add,
)
