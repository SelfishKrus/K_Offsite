"""Blender Properties and View3D Sidebar ('Offsite') UI panels."""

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

from .catalog import (
    CATEGORIES,
    FACING_ITEMS,
    HALF_ITEMS,
    PILLAR_AXIS_ITEMS,
    SHAPE_ITEMS,
    STATE_SCHEMA_ITEMS,
)
from .mcpack import ANIMATION_MODES, sanitize_slug
from .scene_grid import GRID_OBJECT_NAME, get_all_block_defs

_ANCHOR_ITEMS = [
    ("ORIGIN", "Blender Origin (0,0,0) -> Target", "Blender (0,0,0) lands at exact Minecraft Target (X,Y,Z)"),
    ("BOUNDS_MIN", "Build Min Corner -> Target", "Minimum (X,Y,Z) corner of the build lands at Target (X,Y,Z)"),
]

_EMPTY_SPACE_ITEMS = [
    ("KEEP_TERRAIN", "Preserve Terrain (Structure Void)", "Leave empty cells untouched (-1 structure void)"),
    ("CARVE_AIR", "Carve Interior (Fill Air)", "Overwrite empty bounding-box cells with minecraft:air"),
]


class OffsiteCustomBlockItem(bpy.types.PropertyGroup):
    block_id: StringProperty(name="Block ID", default="minecraft:amethyst_block")
    label: StringProperty(name="Label", default="Amethyst Block")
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


class OffsiteSceneSettings(bpy.types.PropertyGroup):
    # Palette & active placement state
    category_filter: EnumProperty(name="Category", items=CATEGORIES, default="ALL")
    search_filter: StringProperty(name="Search", default="")
    active_block_id: StringProperty(name="Active Block", default="minecraft:stone_bricks")
    active_facing: EnumProperty(name="Facing", items=FACING_ITEMS, default="0")
    active_vertical_half: EnumProperty(name="Half / Flip", items=HALF_ITEMS, default="0")
    active_pillar_axis: EnumProperty(name="Pillar Axis", items=PILLAR_AXIS_ITEMS, default="0")
    active_waterlogged: BoolProperty(name="Waterlogged", default=False)

    # Custom block creator inputs
    custom_blocks: CollectionProperty(type=OffsiteCustomBlockItem)
    custom_block_id: StringProperty(name="Block ID", default="minecraft:amethyst_block")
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

    # Box fill & mesh voxelize tools
    box_min: IntVectorProperty(name="Box Min", size=3, default=(0, 0, 0))
    box_max: IntVectorProperty(name="Box Max", size=3, default=(4, 4, 0))
    voxelize_fill_interior: BoolProperty(
        name="Fill Interior",
        description="Fill interior voxels inside closed meshes (unchecked = hollow shell)",
        default=False,
    )
    voxelize_match_color: BoolProperty(
        name="Match Material Color",
        description="Map each mesh polygon's material color to the nearest catalog block",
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
    validate_overworld_height: BoolProperty(
        name="Validate Overworld Y (-64..319)",
        description="Reject exports whose target coordinates fall outside Overworld build height",
        default=True,
    )
    deterministic_uuid: BoolProperty(
        name="Stable Pack UUID",
        description="Derive deterministic UUIDs from the slug so version bumps upgrade the Realm pack cleanly",
        default=True,
    )
    also_export_unpacked: BoolProperty(
        name="Also Write Unpacked Folder",
        description="Write an unzipped Behavior Pack folder alongside the .mcpack archive",
        default=False,
    )

    # Last export feedback
    last_export_path: StringProperty(name="Last Export Path", default="")
    last_deploy_command: StringProperty(name="Deploy Command", default="")
    last_export_summary: StringProperty(name="Export Summary", default="")


class VIEW3D_PT_offsite_main(bpy.types.Panel):
    bl_label = "Offsite — Bedrock Builder"
    bl_idname = "VIEW3D_PT_offsite_main"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Offsite"

    def draw(self, context: bpy.types.Context) -> None:
        layout = self.layout
        scene = context.scene
        grid_obj = bpy.data.objects.get(GRID_OBJECT_NAME)
        block_count = len(grid_obj.data.vertices) if (grid_obj and grid_obj.type == "MESH") else 0

        box = layout.box()
        row = box.row()
        row.label(text=f"Placed Blocks: {block_count}", icon="MESH_CUBE")
        row.operator("offsite.init_session", text="Init", icon="FILE_REFRESH")

        col = layout.column(align=True)
        col.scale_y = 1.25
        col.operator("offsite.modal_builder", text="Interactive Place / Break Tool", icon="BRUSH_DATA")

        row2 = layout.row(align=True)
        row2.operator("offsite.load_sample_pavilion", text="Starter Pavilion", icon="HOME")
        row2.operator("offsite.clear_build", text="Clear", icon="TRASH")


class VIEW3D_PT_offsite_palette(bpy.types.Panel):
    bl_label = "Block Palette & Orientation"
    bl_idname = "VIEW3D_PT_offsite_palette"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Offsite"

    def draw(self, context: bpy.types.Context) -> None:
        layout = self.layout
        scene = context.scene
        settings = scene.offsite

        layout.label(text=f"Active: {settings.active_block_id}", icon="SNAP_VOLUME")
        orient_box = layout.box()
        orient_box.prop(settings, "active_facing")
        orient_box.prop(settings, "active_vertical_half")
        orient_box.prop(settings, "active_pillar_axis")
        orient_box.prop(settings, "active_waterlogged")

        layout.prop(settings, "category_filter", text="")
        layout.prop(settings, "search_filter", text="", icon="VIEWZOOM")

        query = settings.search_filter.strip().lower()
        cat = settings.category_filter
        all_defs = get_all_block_defs(scene)
        filtered = [
            b
            for b in all_defs
            if (cat == "ALL" or b.category == cat or b.category == "CUSTOM")
            and (not query or query in b.label.lower() or query in b.block_id.lower())
        ]

        grid = layout.grid_flow(row_major=True, columns=2, even_columns=True, align=True)
        for bdef in filtered[:40]:
            is_selected = bdef.block_id == settings.active_block_id
            op = grid.operator(
                "offsite.select_block",
                text=bdef.label,
                depress=is_selected,
            )
            op.block_id = bdef.block_id

        if len(filtered) > 40:
            layout.label(text=f"Showing 40 of {len(filtered)} matches — refine search.")

        custom_box = layout.box()
        custom_box.label(text="Add Custom Bedrock Block", icon="ADD")
        custom_box.prop(settings, "custom_block_id", text="ID")
        custom_box.prop(settings, "custom_block_label", text="Label")
        custom_box.prop(settings, "custom_block_shape", text="Shape")
        custom_box.prop(settings, "custom_block_schema", text="States")
        custom_box.prop(settings, "custom_block_color", text="Color")
        custom_box.operator("offsite.add_custom_block", text="Add to Palette", icon="PLUS")


class VIEW3D_PT_offsite_tools(bpy.types.Panel):
    bl_label = "Construction Tools"
    bl_idname = "VIEW3D_PT_offsite_tools"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Offsite"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context: bpy.types.Context) -> None:
        layout = self.layout
        settings = context.scene.offsite

        row = layout.row(align=True)
        op_place = row.operator("offsite.place_block", text="Place at Cursor", icon="ADD")
        op_place.remove = False
        op_place.use_explicit_coord = False
        op_rem = row.operator("offsite.place_block", text="Remove at Cursor", icon="REMOVE")
        op_rem.remove = True
        op_rem.use_explicit_coord = False

        box_panel = layout.box()
        box_panel.label(text="Box Fill (Blender Grid Coords)", icon="CUBE")
        box_panel.prop(settings, "box_min")
        box_panel.prop(settings, "box_max")
        brow = box_panel.row(align=True)
        op_s = brow.operator("offsite.fill_box", text="Solid")
        op_s.mode = "SOLID"
        op_h = brow.operator("offsite.fill_box", text="Hollow")
        op_h.mode = "HOLLOW"
        op_c = brow.operator("offsite.fill_box", text="Clear")
        op_c.mode = "CLEAR"

        vox_panel = layout.box()
        vox_panel.label(text="Mesh to Bedrock Blocks", icon="MOD_REMESH")
        vox_panel.prop(settings, "voxelize_fill_interior")
        vox_panel.prop(settings, "voxelize_match_color")
        vox_panel.operator("offsite.voxelize_mesh", text="Voxelize Selected Mesh", icon="MESH_GRID")


class VIEW3D_PT_offsite_export(bpy.types.Panel):
    bl_label = "Realm Behavior Pack Export"
    bl_idname = "VIEW3D_PT_offsite_export"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Offsite"

    def draw(self, context: bpy.types.Context) -> None:
        layout = self.layout
        settings = context.scene.offsite

        layout.prop(settings, "pack_name")
        layout.prop(settings, "build_slug")
        layout.prop(settings, "pack_version")

        coord_box = layout.box()
        coord_box.label(text="Target Minecraft Coordinates", icon="ORIENTATION_GLOBAL")
        crow = coord_box.row(align=True)
        crow.prop(settings, "target_x", text="X")
        crow.prop(settings, "target_y", text="Y")
        crow.prop(settings, "target_z", text="Z")
        coord_box.prop(settings, "anchor_mode")
        coord_box.prop(settings, "validate_overworld_height")

        opt_box = layout.box()
        opt_box.prop(settings, "empty_space_mode")
        opt_box.prop(settings, "animation_mode")
        if settings.animation_mode != "none":
            opt_box.prop(settings, "animation_seconds")
        opt_box.prop(settings, "deterministic_uuid")
        opt_box.prop(settings, "also_export_unpacked")

        col = layout.column(align=True)
        col.scale_y = 1.3
        col.operator("offsite.export_mcpack", text="Export .mcpack for Realm", icon="EXPORT")

        slug = sanitize_slug(settings.build_slug or settings.pack_name, fallback="build")
        deploy_cmd = settings.last_deploy_command or f"/function offsite/{slug}/deploy"
        cmd_box = layout.box()
        cmd_box.label(text="In-Game Realm Command:", icon="CONSOLE")
        cmd_box.label(text=deploy_cmd)
        op_copy = cmd_box.operator("offsite.copy_command", text="Copy Command", icon="COPYDOWN")
        op_copy.command = deploy_cmd
        if settings.last_export_summary:
            cmd_box.label(text=settings.last_export_summary, icon="CHECKMARK")


CLASSES = (
    OffsiteCustomBlockItem,
    OffsiteSceneSettings,
    VIEW3D_PT_offsite_main,
    VIEW3D_PT_offsite_palette,
    VIEW3D_PT_offsite_tools,
    VIEW3D_PT_offsite_export,
)
