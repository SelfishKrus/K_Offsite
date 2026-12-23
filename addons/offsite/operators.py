"""Native Blender operators for block building, map/Realm import, container preservation, and export back."""

from __future__ import annotations

import math
import webbrowser
from pathlib import Path

import bpy
from bpy.props import BoolProperty, IntProperty, StringProperty
from bpy_extras.io_utils import ExportHelper
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from . import realms_client
from .asset_sync import ensure_custom_block_assets
from .bedrock_leveldb import (
    discover_local_bedrock_worlds,
    import_map_region,
    patch_world_region,
)
from .catalog import (
    CATALOG,
    BlockDef,
    FaceTextures,
    bedrock_states_to_blender_euler,
    compute_instance_euler,
    nearest_catalog_block,
)
from .glass_logic import (
    clear_glass_snapshot,
    ensure_object_glass_cull_modifier,
    group_has_connected_glass,
    is_connected_glass_block,
    suppress_glass_sync,
    sync_scene_glass,
)
from .icons import reload_icons
from .mcpack import (
    build_behavior_pack_files,
    export_mcpack_archive,
    export_unpacked_bp,
    sanitize_slug,
)
from .mcstructure import compile_tiled_structures
from .rail_logic import clear_rail_snapshot, is_rail_block_id, sync_scene_rails
from .scene_grid import (
    GROUPS_COLLECTION,
    _find_layer_collection,
    _is_object_in_groups_library,
    collect_placed_voxels,
    collect_voxels_from_object,
    collect_voxels_with_centers_from_object,
    configure_native_blender_environment,
    create_native_block_group,
    ensure_block_mesh,
    ensure_build_collection,
    ensure_glass_backface_culling,
    enter_group_edit_mode,
    exit_group_edit_mode,
    get_all_block_defs,
    get_block_def,
    grid_round,
    is_group_edit_active,
    is_offsite_block_object,
    is_offsite_exportable_object,
    is_offsite_group_object,
    populate_imported_region,
    replace_block_object_type,
    replace_selected_offsite_objects,
    resolve_cursor_placement_cell,
    spawn_block_object,
)


def _snapped_cursor_grid(scene: bpy.types.Scene) -> tuple[int, int, int]:
    cur = scene.cursor.location
    return (grid_round(cur.x), grid_round(cur.y), grid_round(cur.z))


def _resolve_spawn_location(
    context: bpy.types.Context,
    base_xyz: tuple[float, float, float] | None = None,
) -> tuple[float, float, float]:
    if base_xyz is None:
        return resolve_cursor_placement_cell(context)
    off = context.scene.offsite.spawn_offset
    return (
        round(float(base_xyz[0]) + float(off[0]), 4),
        round(float(base_xyz[1]) + float(off[1]), 4),
        round(float(base_xyz[2]) + float(off[2]), 4),
    )


def _format_loc(loc: tuple[float, float, float]) -> tuple[int | float, int | float, int | float]:
    def _clean(v: float) -> int | float:
        r = round(float(v), 4)
        ri = int(round(r))
        return ri if abs(r - ri) < 1e-6 else r

    return (_clean(loc[0]), _clean(loc[1]), _clean(loc[2]))


def _ensure_solid_texture_shading(context: bpy.types.Context) -> None:
    prefs = getattr(context, "preferences", None)
    if prefs is not None and hasattr(prefs, "edit") and hasattr(prefs.edit, "use_mouse_depth_cursor"):
        prefs.edit.use_mouse_depth_cursor = True
    if context.screen is not None:
        for area in context.screen.areas:
            if area.type == "VIEW_3D":
                for space in area.spaces:
                    if space.type == "VIEW_3D" and space.shading.type == "SOLID":
                        space.shading.color_type = "TEXTURE"
                        space.shading.show_backface_culling = True
    ensure_glass_backface_culling(context)


class OFFSITE_OT_init_session(bpy.types.Operator):
    bl_idname = "offsite.init_session"
    bl_label = "Initialize Offsite Session"
    bl_description = "Set up Offsite_Build collection, origin compass, 1m/90° native grid snap, and textured Solid display"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context: bpy.types.Context):
        configure_native_blender_environment(context, enable_snap=True)
        self.report({"INFO"}, "Offsite ready: 1m absolute grid snap, 90° rotate snap, and Solid Texture shading enabled.")
        return {"FINISHED"}


class OFFSITE_OT_toggle_grid_snap(bpy.types.Operator):
    bl_idname = "offsite.toggle_grid_snap"
    bl_label = "Toggle 1m / 90° Snap"
    bl_description = "Toggle Blender's native 1.0m absolute grid snap and 90° rotation snap"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context: bpy.types.Context):
        currently_on = bool(context.scene.tool_settings.use_snap)
        configure_native_blender_environment(context, enable_snap=not currently_on)
        state = "ON (1m / 90°)" if not currently_on else "OFF"
        self.report({"INFO"}, f"Native Blender block snap: {state}")
        return {"FINISHED"}


class OFFSITE_OT_select_block(bpy.types.Operator):
    bl_idname = "offsite.select_block"
    bl_label = "Select Bedrock Block"
    bl_description = "Choose this official Bedrock block as the active block (does not spawn until you click Add Block)"
    bl_options = {"REGISTER", "UNDO"}

    block_id: StringProperty(name="Block ID")

    def execute(self, context: bpy.types.Context):
        settings = context.scene.offsite
        bid = self.block_id.strip()
        if bid:
            settings.active_block_id = bid
        _ensure_solid_texture_shading(context)
        return {"FINISHED"}


class OFFSITE_OT_spawn_block(bpy.types.Operator):
    bl_idname = "offsite.spawn_block"
    bl_label = "Add Block"
    bl_description = "Spawn the active official-textured Bedrock block at the 3D Cursor plus Spawn Offset"
    bl_options = {"REGISTER", "UNDO"}

    block_id: StringProperty(name="Block ID", default="")

    def execute(self, context: bpy.types.Context):
        scene = context.scene
        settings = scene.offsite
        bid = self.block_id.strip() or settings.active_block_id
        settings.active_block_id = bid
        _ensure_solid_texture_shading(context)
        loc = _resolve_spawn_location(context)
        spawn_block_object(context, bid, location=loc, select=True)
        self.report({"INFO"}, f"Added {bid} at {_format_loc(loc)}. Use native G / R / Shift+D / Alt+D.")
        return {"FINISHED"}


class OFFSITE_OT_reset_spawn_offset(bpy.types.Operator):
    bl_idname = "offsite.reset_spawn_offset"
    bl_label = "Reset Spawn Offset"
    bl_description = "Reset the block spawn coordinate offset back to (0, 0, 0)"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context: bpy.types.Context):
        context.scene.offsite.spawn_offset = (0.0, 0.0, 0.0)
        return {"FINISHED"}


class OFFSITE_OT_palette_page(bpy.types.Operator):
    bl_idname = "offsite.palette_page"
    bl_label = "Palette Page"
    bl_description = "Navigate between pages of official Bedrock block icons"
    bl_options = {"INTERNAL"}

    delta: IntProperty(name="Delta", default=1)
    max_page: IntProperty(name="Max Page", default=0)

    def execute(self, context: bpy.types.Context):
        settings = context.scene.offsite
        new_page = max(0, min(int(self.max_page), int(settings.palette_page) + int(self.delta)))
        settings.palette_page = new_page
        return {"FINISHED"}


class OFFSITE_OT_palette_click(bpy.types.Operator):
    bl_idname = "offsite.palette_click"
    bl_label = "Add Bedrock Block"
    bl_description = "Spawn this official-textured Bedrock block at the 3D Cursor plus Spawn Offset (Shift+A menu)"
    bl_options = {"REGISTER", "UNDO"}

    block_id: StringProperty(name="Block ID")
    force_replace: BoolProperty(name="Force Replace", default=False)
    force_add: BoolProperty(name="Force Add", default=True)

    def execute(self, context: bpy.types.Context):
        scene = context.scene
        settings = scene.offsite
        bid = self.block_id.strip() or settings.active_block_id
        settings.active_block_id = bid
        _ensure_solid_texture_shading(context)

        selected_targets = [o for o in context.selected_objects if is_offsite_exportable_object(o)]
        if self.force_replace and selected_targets:
            n_blocks, _n_groups, n_grp_blocks = replace_selected_offsite_objects(context, selected_targets, bid)
            self.report({"INFO"}, f"Swapped {n_blocks + n_grp_blocks} block(s) to {bid}.")
            return {"FINISHED"}

        loc = _resolve_spawn_location(context)
        spawn_block_object(context, bid, location=loc, select=True)
        self.report({"INFO"}, f"Added {bid} at {_format_loc(loc)}. Use native G / R / Shift+D / Alt+D.")
        return {"FINISHED"}


class OFFSITE_OT_group_selected_blocks(bpy.types.Operator):
    bl_idname = "offsite.group_selected_blocks"
    bl_label = "Group Selected Blocks"
    bl_description = (
        "Group selected Offsite blocks into a native Blender Collection + Geometry Nodes Mesh object "
        "so you can stack native Array, Mirror, Curve, or Lattice modifiers on the whole group"
    )
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context: bpy.types.Context):
        if is_group_edit_active(context.scene):
            self.report({"WARNING"}, "Exit Group Edit (Tab) before creating a new Block Group.")
            return {"CANCELLED"}
        selected = [
            o
            for o in context.selected_objects
            if is_offsite_exportable_object(o) and not _is_object_in_groups_library(o)
        ]
        if not selected:
            self.report({"WARNING"}, "Select one or more Offsite block objects to group.")
            return {"CANCELLED"}
        host = create_native_block_group(context, selected)
        self.report(
            {"INFO"},
            f"Created native Block Group '{host.name}' from {len(selected)} block(s). "
            "Press Tab to edit source in-place, Ctrl+Alt+G to ungroup, or add Array/Mirror in Modifiers tab.",
        )
        return {"FINISHED"}


class OFFSITE_OT_toggle_edit_group(bpy.types.Operator):
    bl_idname = "offsite.toggle_edit_group"
    bl_label = "Toggle Edit Group Source"
    bl_description = (
        "Enter or exit in-place editing of the active Block Group's source blocks (Tab shortcut in Object Mode)"
    )
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context: bpy.types.Context):
        scene = context.scene
        active = context.active_object
        if is_group_edit_active(scene):
            if (
                is_offsite_group_object(active)
                and active.offsite_block.group_collection_name != scene.offsite.editing_group_collection
            ):
                ok, msg = enter_group_edit_mode(context, active)
                self.report({"INFO" if ok else "WARNING"}, msg)
                return {"FINISHED" if ok else "CANCELLED"}
            _host, msg = exit_group_edit_mode(context)
            self.report({"INFO"}, msg)
            return {"FINISHED"}

        host = active if is_offsite_group_object(active) else None
        if host is None:
            sel_groups = [o for o in context.selected_objects if is_offsite_group_object(o)]
            if len(sel_groups) == 1:
                host = sel_groups[0]
        if host is None:
            self.report({"WARNING"}, "Select an Offsite Block Group first (or press Ctrl+G to group blocks).")
            return {"CANCELLED"}
        ok, msg = enter_group_edit_mode(context, host)
        self.report({"INFO" if ok else "WARNING"}, msg)
        return {"FINISHED" if ok else "CANCELLED"}


class OFFSITE_OT_ungroup_blocks(bpy.types.Operator):
    bl_idname = "offsite.ungroup_blocks"
    bl_label = "Ungroup / Bake Group"
    bl_description = (
        "Expand selected Block Group(s) (including active native Array/Mirror modifiers) "
        "into individual selectable Offsite block objects (Ctrl+Alt+G shortcut)"
    )
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context: bpy.types.Context):
        scene = context.scene
        groups = [o for o in context.selected_objects if is_offsite_group_object(o)]
        if is_group_edit_active(scene):
            exited_host, _ = exit_group_edit_mode(context)
            if not groups and exited_host is not None:
                groups = [exited_host]
        if not groups:
            self.report({"WARNING"}, "Select one or more Offsite Block Group objects to ungroup.")
            return {"CANCELLED"}

        build_col = ensure_build_collection(scene)
        spawned_objs: list[bpy.types.Object] = []
        cols_to_check: set[str] = set()

        with suppress_glass_sync():
            for grp in groups:
                voxels_with_centers = collect_voxels_with_centers_from_object(context, grp)
                if grp.offsite_block.group_collection_name:
                    cols_to_check.add(grp.offsite_block.group_collection_name)
                for v, center in voxels_with_centers:
                    bdef = get_block_def(scene, v.block_id)
                    rot = bedrock_states_to_blender_euler(bdef.shape, bdef.state_schema, v.states)
                    obj = spawn_block_object(
                        context,
                        v.block_id,
                        location=center,
                        rotation_euler=rot,
                        waterlogged=v.waterlogged,
                        raw_states=v.states,
                        collection=build_col,
                        select=False,
                        sync_rails=False,
                        sync_glass=False,
                    )
                    spawned_objs.append(obj)
                bpy.data.objects.remove(grp, do_unlink=True)
        sync_scene_rails(scene, seed_only=True)
        sync_scene_glass(scene, force=True)

        # Clean up source collections no longer referenced by any remaining BlockGroup
        still_used = {
            o.offsite_block.group_collection_name
            for o in scene.objects
            if is_offsite_group_object(o) and o.offsite_block.group_collection_name
        }
        for cname in cols_to_check:
            if cname in still_used:
                continue
            sub_col = bpy.data.collections.get(cname)
            if sub_col is not None:
                for member in list(sub_col.objects):
                    bpy.data.objects.remove(member, do_unlink=True)
                bpy.data.collections.remove(sub_col)

        for o in list(context.selected_objects):
            o.select_set(False)
        for o in spawned_objs:
            o.select_set(True)
        if spawned_objs:
            context.view_layer.objects.active = spawned_objs[0]

        self.report({"INFO"}, f"Ungrouped/baked {len(groups)} group(s) into {len(spawned_objs)} individual block(s).")
        return {"FINISHED"}


class OFFSITE_OT_add_group_modifier(bpy.types.Operator):
    bl_idname = "offsite.add_group_modifier"
    bl_label = "Add Native Modifier"
    bl_description = "Add a native Blender Array or Mirror modifier directly onto the active Block Group or Offsite block"
    bl_options = {"REGISTER", "UNDO"}

    modifier_type: StringProperty(name="Modifier Type", default="ARRAY")

    def execute(self, context: bpy.types.Context):
        obj = context.active_object
        if not is_offsite_exportable_object(obj):
            self.report({"WARNING"}, "Select an Offsite Block Group or block object first.")
            return {"CANCELLED"}
        mtype = self.modifier_type.upper()
        if mtype == "ARRAY":
            mod = obj.modifiers.new("Array", "ARRAY")
            mod.count = 3
            mod.use_relative_offset = True
            mod.relative_offset_displace = (1.0, 0.0, 0.0)
            mod.use_merge_vertices = False
        elif mtype == "MIRROR":
            mod = obj.modifiers.new("Mirror", "MIRROR")
            mod.use_axis = (True, False, False)
            mod.use_mirror_merge = False
        else:
            mod = obj.modifiers.new(mtype.title(), mtype)
        if (is_offsite_group_object(obj) and group_has_connected_glass(context.scene, obj)) or (
            is_offsite_block_object(obj) and is_connected_glass_block(context.scene, obj.offsite_block.block_id)
        ):
            ensure_object_glass_cull_modifier(obj)
            sync_scene_glass(context.scene, force=True)
        self.report({"INFO"}, f"Added native Blender {mod.type} modifier to '{obj.name}'. Adjust settings in Modifiers tab.")
        return {"FINISHED"}


class OFFSITE_OT_replace_selected(bpy.types.Operator):
    bl_idname = "offsite.replace_selected"
    bl_label = "Replace Selected Blocks"
    bl_description = "Swap all selected Offsite blocks and Block Groups to the active block type while preserving transforms and modifiers"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context: bpy.types.Context):
        scene = context.scene
        bid = scene.offsite.active_block_id
        selected = [o for o in context.selected_objects if is_offsite_exportable_object(o)]
        if not selected:
            self.report({"WARNING"}, "Select one or more Offsite blocks or Block Groups first.")
            return {"CANCELLED"}
        n_blocks, n_groups, n_grp_blocks = replace_selected_offsite_objects(context, selected, bid)
        if n_groups == 0:
            self.report({"INFO"}, f"Replaced {n_blocks} selected block(s) with {bid}.")
        elif n_blocks == 0:
            self.report({"INFO"}, f"Replaced {n_grp_blocks} block(s) across {n_groups} Block Group(s) with {bid}.")
        else:
            self.report(
                {"INFO"},
                f"Replaced {n_blocks + n_grp_blocks} block(s) ({n_groups} Block Group(s) + {n_blocks} block(s)) with {bid}.",
            )
        return {"FINISHED"}


class OFFSITE_OT_snap_selected(bpy.types.Operator):
    bl_idname = "offsite.snap_selected"
    bl_label = "Snap Selection to 1m / 90°"
    bl_description = "Align selected Offsite blocks cleanly to exact 1m integer positions and 90° rotation increments"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context: bpy.types.Context):
        selected = [o for o in context.selected_objects if is_offsite_block_object(o)]
        if not selected:
            self.report({"WARNING"}, "Select one or more Offsite block objects first.")
            return {"CANCELLED"}
        half_pi = math.pi * 0.5
        for obj in selected:
            obj.location = (
                float(grid_round(obj.location.x)),
                float(grid_round(obj.location.y)),
                float(grid_round(obj.location.z)),
            )
            obj.rotation_euler = (
                round(obj.rotation_euler.x / half_pi) * half_pi,
                round(obj.rotation_euler.y / half_pi) * half_pi,
                round(obj.rotation_euler.z / half_pi) * half_pi,
            )
        sync_scene_rails(context.scene)
        sync_scene_glass(context.scene, force=True)
        self.report({"INFO"}, f"Snapped {len(selected)} block(s) to exact 1m grid and 90° angles.")
        return {"FINISHED"}


class OFFSITE_OT_add_custom_block(bpy.types.Operator):
    bl_idname = "offsite.add_custom_block"
    bl_label = "Add Custom Bedrock Block"
    bl_description = "Register any custom Bedrock namespaced block ID and fetch its official texture & icon"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context: bpy.types.Context):
        settings = context.scene.offsite
        raw_id = settings.custom_block_id.strip().lower()
        if not raw_id:
            self.report({"ERROR"}, "Enter a Bedrock block ID (e.g. minecraft:crying_obsidian).")
            return {"CANCELLED"}
        if ":" not in raw_id:
            raw_id = f"minecraft:{raw_id}"

        existing_ids = {b.block_id for b in get_all_block_defs(context.scene)}
        if raw_id in existing_ids:
            settings.active_block_id = raw_id
            self.report({"INFO"}, f"Block '{raw_id}' is already in the palette; selected it.")
            return {"FINISHED"}

        item = settings.custom_blocks.add()
        item.block_id = raw_id
        item.label = settings.custom_block_label.strip() or raw_id.split(":", 1)[1].replace("_", " ").title()
        item.shape = settings.custom_block_shape
        item.state_schema = settings.custom_block_schema
        item.color = settings.custom_block_color

        rgba = (float(item.color[0]), float(item.color[1]), float(item.color[2]), 1.0)
        bdef = BlockDef(
            block_id=raw_id,
            label=item.label,
            category="CUSTOM",
            shape=item.shape,
            state_schema=item.state_schema,
            color=rgba,
            textures=FaceTextures.uniform(sanitize_slug(raw_id)),
        )
        ensure_custom_block_assets(bdef, allow_network=True)
        reload_icons()
        ensure_block_mesh(context.scene, raw_id, rebuild=True)
        settings.active_block_id = raw_id
        self.report({"INFO"}, f"Added custom block '{raw_id}' with texture & icon.")
        return {"FINISHED"}


class OFFSITE_OT_fill_box(bpy.types.Operator):
    bl_idname = "offsite.fill_box"
    bl_label = "Fill / Hollow Box"
    bl_description = "Spawn native Offsite block objects filling or hollowing a 3D box (or remove blocks inside it)"
    bl_options = {"REGISTER", "UNDO"}

    mode: StringProperty(name="Mode", default="SOLID")

    def execute(self, context: bpy.types.Context):
        scene = context.scene
        settings = scene.offsite
        build_col = ensure_build_collection(scene)

        x0, x1 = sorted((int(settings.box_min[0]), int(settings.box_max[0])))
        y0, y1 = sorted((int(settings.box_min[1]), int(settings.box_max[1])))
        z0, z1 = sorted((int(settings.box_min[2]), int(settings.box_max[2])))

        volume = (x1 - x0 + 1) * (y1 - y0 + 1) * (z1 - z0 + 1)
        if volume > 10000:
            self.report({"ERROR"}, f"Box volume ({volume}) exceeds 10,000-object limit. Use Array modifiers.")
            return {"CANCELLED"}

        existing_map: dict[tuple[int, int, int], bpy.types.Object] = {}
        for obj in list(scene.objects):
            if is_offsite_block_object(obj):
                existing_map[(grid_round(obj.location.x), grid_round(obj.location.y), grid_round(obj.location.z))] = obj

        bid = settings.active_block_id
        changed = 0
        with suppress_glass_sync():
            for bx in range(x0, x1 + 1):
                for by in range(y0, y1 + 1):
                    for bz in range(z0, z1 + 1):
                        if self.mode == "HOLLOW":
                            if not (bx in (x0, x1) or by in (y0, y1) or bz in (z0, z1)):
                                continue
                        old = existing_map.get((bx, by, bz))
                        if self.mode == "CLEAR":
                            if old is not None:
                                bpy.data.objects.remove(old, do_unlink=True)
                                changed += 1
                        else:
                            if old is not None:
                                replace_block_object_type(scene, old, bid, sync_glass=False)
                            else:
                                spawn_block_object(
                                    context,
                                    bid,
                                    location=(bx, by, bz),
                                    collection=build_col,
                                    select=False,
                                    sync_glass=False,
                                )
                            changed += 1
        sync_scene_glass(scene, force=True)

        self.report({"INFO"}, f"Box {self.mode.lower()}: updated {changed} block object(s).")
        return {"FINISHED"}


class OFFSITE_OT_voxelize_mesh(bpy.types.Operator):
    bl_idname = "offsite.voxelize_mesh"
    bl_label = "Voxelize Selected Mesh"
    bl_description = "Convert the active standard Blender mesh into selectable textured Bedrock block objects"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context: bpy.types.Context):
        scene = context.scene
        settings = scene.offsite
        source_obj = context.active_object
        if source_obj is None or source_obj.type != "MESH" or is_offsite_exportable_object(source_obj):
            self.report({"ERROR"}, "Select a standard Blender Mesh object to voxelize.")
            return {"CANCELLED"}

        if is_group_edit_active(scene):
            exit_group_edit_mode(context)

        _ensure_solid_texture_shading(context)
        source_name = source_obj.name
        build_col = ensure_build_collection(scene)

        depsgraph = context.evaluated_depsgraph_get()
        eval_obj = source_obj.evaluated_get(depsgraph)
        world_mat = eval_obj.matrix_world.copy()
        eval_mesh = eval_obj.to_mesh()
        added = 0
        group_output = bool(settings.voxelize_group_output)
        group_host: bpy.types.Object | None = None
        ungrouped_objs: list[bpy.types.Object] = []
        try:
            if len(eval_mesh.vertices) == 0 or len(eval_mesh.polygons) == 0:
                self.report({"WARNING"}, f"Mesh '{source_obj.name}' has no polygons to voxelize.")
                return {"CANCELLED"}

            wverts = [world_mat @ v.co for v in eval_mesh.vertices]
            polys = [tuple(p.vertices) for p in eval_mesh.polygons]
            bvh = BVHTree.FromPolygons(wverts, polys)

            min_wx = min(v.x for v in wverts)
            min_wy = min(v.y for v in wverts)
            min_wz = min(v.z for v in wverts)
            max_wx = max(v.x for v in wverts)
            max_wy = max(v.y for v in wverts)
            max_wz = max(v.z for v in wverts)

            ox, oy, oz = (round(float(v), 4) for v in settings.spawn_offset)
            from_boundary = bool(settings.voxelize_from_boundary)

            mats = list(eval_mesh.materials)
            poly_mat_indices = [p.material_index for p in eval_mesh.polygons]
            mat_bid_cache: dict[int, str] = {}

            def block_for_poly(poly_idx: int) -> str:
                if not settings.voxelize_match_color:
                    return settings.active_block_id
                if poly_idx < 0 or poly_idx >= len(poly_mat_indices):
                    return settings.active_block_id
                slot = poly_mat_indices[poly_idx]
                if slot not in mat_bid_cache:
                    rgba = (0.5, 0.5, 0.5, 1.0)
                    if 0 <= slot < len(mats) and mats[slot] is not None:
                        rgba = tuple(mats[slot].diffuse_color)
                    mat_bid_cache[slot] = CATALOG[nearest_catalog_block(rgba)].block_id
                return mat_bid_cache[slot]

            fill_interior = bool(settings.voxelize_fill_interior)
            ray_dirs = (
                Vector((1.0, 0.137, 0.071)).normalized(),
                Vector((-1.0, -0.137, -0.071)).normalized(),
                Vector((0.113, 1.0, 0.193)).normalized(),
                Vector((-0.113, -1.0, -0.193)).normalized(),
                Vector((0.179, -0.083, 1.0)).normalized(),
                Vector((-0.179, 0.083, -1.0)).normalized(),
            )

            def _is_inside_mesh(world_pt: Vector) -> bool:
                odd = 0
                for idx, rdir in enumerate(ray_dirs):
                    hits = 0
                    probe = world_pt.copy()
                    for _ in range(64):
                        h_loc, _h_norm, _h_idx, _h_dist = bvh.ray_cast(probe, rdir)
                        if h_loc is None:
                            break
                        hits += 1
                        probe = h_loc + rdir * 1e-4
                    if (hits % 2) == 1:
                        odd += 1
                    if odd >= 4:
                        return True
                    if odd + (5 - idx) < 4:
                        return False
                return odd >= 4

            sub_offsets = sorted(
                (
                    (v, v.length)
                    for dx in (-1, 0, 1)
                    for dy in (-1, 0, 1)
                    for dz in (-1, 0, 1)
                    if not (dx == 0 and dy == 0 and dz == 0)
                    for v in (Vector((dx / 3.0, dy / 3.0, dz / 3.0)),)
                ),
                key=lambda item: item[1],
            )

            def _cell_occupancy(
                cx: float,
                cy: float,
                cz: float,
                tol_x: float,
                tol_y: float,
                tol_z: float,
            ) -> int | None:
                wc = Vector((cx, cy, cz))
                nloc, nnorm, poly_idx, wdist = bvh.find_nearest(wc)
                if nloc is None or wdist is None:
                    return None

                center_in = _is_inside_mesh(wc)
                n_guar = 0
                wdist_safe = wdist - 1e-4
                while n_guar < 26 and sub_offsets[n_guar][1] < wdist_safe:
                    n_guar += 1

                occ = False
                if center_in:
                    cnt = 1 + n_guar
                    if cnt >= 7:
                        occ = True
                    else:
                        rem_total = 26 - n_guar
                        for idx_s in range(n_guar, 26):
                            if _is_inside_mesh(wc + sub_offsets[idx_s][0]):
                                cnt += 1
                                if cnt >= 7:
                                    occ = True
                                    break
                            if cnt + (rem_total - 1 - (idx_s - n_guar)) < 7:
                                break
                else:
                    rem_total = 26 - n_guar
                    if rem_total >= 7:
                        cnt = 0
                        for idx_s in range(n_guar, 26):
                            if _is_inside_mesh(wc + sub_offsets[idx_s][0]):
                                cnt += 1
                                if cnt >= 7:
                                    occ = True
                                    break
                            if cnt + (rem_total - 1 - (idx_s - n_guar)) < 7:
                                break

                # Thin-feature / open-sheet fallback (strictly inset core & local thickness < 0.40 m on both sides)
                if not occ:
                    if (
                        abs(nloc.x - cx) <= tol_x
                        and abs(nloc.y - cy) <= tol_y
                        and abs(nloc.z - cz) <= tol_z
                    ):
                        if nnorm is None or nnorm.length <= 1e-6:
                            occ = True
                        else:
                            wn = nnorm.normalized()
                            if not _is_inside_mesh(nloc - wn * 0.40) and not _is_inside_mesh(nloc + wn * 0.40):
                                occ = True

                return int(poly_idx) if occ else None

            span_x = max_wx - min_wx
            span_y = max_wy - min_wy
            span_z = max_wz - min_wz
            occupied_cells: dict[tuple[int, int, int], int] = {}

            if from_boundary:
                nx = max(1, math.ceil(span_x - 1e-4))
                ny = max(1, math.ceil(span_y - 1e-4))
                nz = max(1, math.ceil(span_z - 1e-4))

                est_cells = nx * ny * nz
                if est_cells > 25000:
                    self.report({"ERROR"}, f"Bounding volume ({est_cells} cells) exceeds 25,000-cell limit.")
                    return {"CANCELLED"}

                base_bx = math.floor(min_wx + 0.5 + 1e-5)
                base_by = math.floor(min_wy + 0.5 + 1e-5)
                base_bz = math.floor(min_wz + 0.5 + 1e-5)

                tol_x = 0.5001 if (nx == 1 and span_x < 1.0) else 0.42
                tol_y = 0.5001 if (ny == 1 and span_y < 1.0) else 0.42
                tol_z = 0.5001 if (nz == 1 and span_z < 1.0) else 0.42

                for ix in range(nx):
                    cx = (0.5 * (min_wx + max_wx)) if (nx == 1 and span_x < 1.0) else (min_wx + ix + 0.5)
                    for iy in range(ny):
                        cy = (0.5 * (min_wy + max_wy)) if (ny == 1 and span_y < 1.0) else (min_wy + iy + 0.5)
                        for iz in range(nz):
                            cz = (0.5 * (min_wz + max_wz)) if (nz == 1 and span_z < 1.0) else (min_wz + iz + 0.5)
                            pidx = _cell_occupancy(cx, cy, cz, tol_x, tol_y, tol_z)
                            if pidx is not None:
                                occupied_cells[(base_bx + ix, base_by + iy, base_bz + iz)] = pidx
            else:
                min_x = math.floor(min_wx)
                min_y = math.floor(min_wy)
                min_z = math.floor(min_wz)
                max_x = math.ceil(max_wx)
                max_y = math.ceil(max_wy)
                max_z = math.ceil(max_wz)

                est_cells = (max_x - min_x + 1) * (max_y - min_y + 1) * (max_z - min_z + 1)
                if est_cells > 25000:
                    self.report({"ERROR"}, f"Bounding volume ({est_cells} cells) exceeds 25,000-cell limit.")
                    return {"CANCELLED"}

                mid_bx = grid_round(0.5 * (min_wx + max_wx))
                mid_by = grid_round(0.5 * (min_wy + max_wy))
                mid_bz = grid_round(0.5 * (min_wz + max_wz))
                flat_x = span_x < 0.16
                flat_y = span_y < 0.16
                flat_z = span_z < 0.16

                for bx in range(min_x, max_x + 1):
                    tol_x = 0.5001 if (flat_x and bx == mid_bx) else 0.42
                    for by in range(min_y, max_y + 1):
                        tol_y = 0.5001 if (flat_y and by == mid_by) else 0.42
                        for bz in range(min_z, max_z + 1):
                            tol_z = 0.5001 if (flat_z and bz == mid_bz) else 0.42
                            pidx = _cell_occupancy(float(bx), float(by), float(bz), tol_x, tol_y, tol_z)
                            if pidx is not None:
                                occupied_cells[(bx, by, bz)] = pidx

            if not fill_interior and occupied_cells:
                occupied_cells = {
                    cell: pidx
                    for cell, pidx in occupied_cells.items()
                    if not (
                        (cell[0] - 1, cell[1], cell[2]) in occupied_cells
                        and (cell[0] + 1, cell[1], cell[2]) in occupied_cells
                        and (cell[0], cell[1] - 1, cell[2]) in occupied_cells
                        and (cell[0], cell[1] + 1, cell[2]) in occupied_cells
                        and (cell[0], cell[1], cell[2] - 1) in occupied_cells
                        and (cell[0], cell[1], cell[2] + 1) in occupied_cells
                    )
                }

            if not occupied_cells:
                self.report({"WARNING"}, f"No occupied voxel cells found for '{source_obj.name}'.")
                return {"CANCELLED"}

            if group_output:
                tmp_col = bpy.data.collections.new("_OffsiteVoxTmp")
                spawned_objs: list[bpy.types.Object] = []
                try:
                    with suppress_glass_sync():
                        for (gx, gy, gz), pidx in sorted(occupied_cells.items()):
                            obj = spawn_block_object(
                                context,
                                block_for_poly(pidx),
                                location=(round(gx + ox, 4), round(gy + oy, 4), round(gz + oz, 4)),
                                collection=tmp_col,
                                select=False,
                                sync_rails=False,
                                sync_glass=False,
                            )
                            spawned_objs.append(obj)
                            added += 1
                    group_host = create_native_block_group(
                        context,
                        spawned_objs,
                        group_name=f"Vox_{source_obj.name}",
                    )
                finally:
                    bpy.data.collections.remove(tmp_col)
            else:
                vox_col = bpy.data.collections.new(f"Offsite_Vox_{source_name}")
                build_col.children.link(vox_col)
                with suppress_glass_sync():
                    for (gx, gy, gz), pidx in sorted(occupied_cells.items()):
                        obj = spawn_block_object(
                            context,
                            block_for_poly(pidx),
                            location=(round(gx + ox, 4), round(gy + oy, 4), round(gz + oz, 4)),
                            collection=vox_col,
                            select=False,
                            sync_rails=False,
                            sync_glass=False,
                        )
                        ungrouped_objs.append(obj)
                        added += 1
                sync_scene_glass(scene, force=True)
        finally:
            eval_obj.to_mesh_clear()

        if bool(settings.voxelize_remove_original):
            orig_mesh = source_obj.data if isinstance(source_obj.data, bpy.types.Mesh) else None
            bpy.data.objects.remove(source_obj, do_unlink=True)
            if orig_mesh is not None and orig_mesh.users == 0:
                bpy.data.meshes.remove(orig_mesh)
            if not group_output and ungrouped_objs:
                for o in ungrouped_objs:
                    o.select_set(True)
                context.view_layer.objects.active = ungrouped_objs[0]

        mode_lbl = "boundary-aligned" if settings.voxelize_from_boundary else "center-grid"
        if group_host is not None:
            self.report(
                {"INFO"},
                f"Voxelized '{source_name}' ({mode_lbl}) into Block Group '{group_host.name}' ({added} block(s)). "
                "Press Tab to edit or Ctrl+Alt+G to ungroup.",
            )
        else:
            self.report({"INFO"}, f"Voxelized '{source_name}' ({mode_lbl}) into {added} selectable Bedrock block(s).")
        return {"FINISHED"}


class OFFSITE_OT_load_sample_pavilion(bpy.types.Operator):
    bl_idname = "offsite.load_sample_pavilion"
    bl_label = "Load Starter Pavilion"
    bl_description = "Spawn the 327-block Offsite Starter Pavilion as native textured Blender objects"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context: bpy.types.Context):
        scene = context.scene
        configure_native_blender_environment(context, enable_snap=True)
        build_col = ensure_build_collection(scene)

        for obj in list(scene.objects):
            if is_offsite_block_object(obj):
                bpy.data.objects.remove(obj, do_unlink=True)

        spec: dict[tuple[int, int, int], tuple[str, str, int, int, int]] = {}

        def put(x: int, y: int, z: int, bid: str, shape: str = "CUBE", facing: int = 0, half: int = 0, axis: int = 0) -> None:
            spec[(x, y, z)] = (bid, shape, facing, half, axis)

        for x in range(0, 9):
            for y in range(0, 9):
                is_edge = x in (0, 8) or y in (0, 8)
                if x == 4 and y == 4:
                    put(x, y, 0, "minecraft:sea_lantern")
                elif is_edge:
                    bid = "minecraft:chiseled_stone_bricks" if (x in (0, 8) and y in (0, 8)) else "minecraft:stone_bricks"
                    put(x, y, 0, bid)
                else:
                    put(x, y, 0, "minecraft:oak_planks" if (x + y) % 2 == 0 else "minecraft:spruce_planks")

        for x in (3, 4, 5):
            put(x, -1, 0, "minecraft:stone_brick_stairs", "STAIR", facing=0, half=0)

        for x in (0, 8):
            for y in (0, 8):
                for z in range(1, 5):
                    put(x, y, z, "minecraft:oak_log", "PILLAR", axis=0)

        for x in range(1, 8):
            put(x, 0, 4, "minecraft:oak_log", "PILLAR", axis=1)
            put(x, 8, 4, "minecraft:oak_log", "PILLAR", axis=1)
        for y in range(1, 8):
            put(0, y, 4, "minecraft:oak_log", "PILLAR", axis=2)
            put(8, y, 4, "minecraft:oak_log", "PILLAR", axis=2)

        for x in range(1, 8):
            put(x, 8, 1, "minecraft:stone_bricks")
            for z in (2, 3):
                if x in (2, 3, 5, 6):
                    put(x, 8, z, "minecraft:glass_pane", "PANE", facing=0)
                else:
                    put(x, 8, z, "minecraft:oak_planks")
            if x not in (3, 4, 5):
                put(x, 0, 1, "minecraft:oak_fence", "FENCE")
                put(x, 0, 3, "minecraft:oak_stairs", "STAIR", facing=2, half=1)

        for y in range(1, 8):
            for x in (0, 8):
                put(x, y, 1, "minecraft:stone_bricks" if y in (1, 7) else "minecraft:oak_fence", "CUBE" if y in (1, 7) else "FENCE")
                if y in (1, 7):
                    put(x, y, 2, "minecraft:oak_planks")
                    put(x, y, 3, "minecraft:oak_planks")

        for y in range(-1, 10):
            put(-1, y, 4, "minecraft:oak_stairs", "STAIR", facing=1, half=0)
            put(0, y, 5, "minecraft:oak_stairs", "STAIR", facing=1, half=0)
            put(1, y, 6, "minecraft:oak_stairs", "STAIR", facing=1, half=0)
            put(2, y, 7, "minecraft:oak_stairs", "STAIR", facing=1, half=0)
            put(9, y, 4, "minecraft:oak_stairs", "STAIR", facing=3, half=0)
            put(8, y, 5, "minecraft:oak_stairs", "STAIR", facing=3, half=0)
            put(7, y, 6, "minecraft:oak_stairs", "STAIR", facing=3, half=0)
            put(6, y, 7, "minecraft:oak_stairs", "STAIR", facing=3, half=0)
            put(3, y, 7, "minecraft:spruce_slab", "SLAB", half=1)
            put(4, y, 8, "minecraft:spruce_slab", "SLAB", half=0)
            put(5, y, 7, "minecraft:spruce_slab", "SLAB", half=1)

        for y in (0, 8):
            for x in range(1, 8):
                put(x, y, 5, "minecraft:oak_planks")
            for x in range(2, 7):
                put(x, y, 6, "minecraft:oak_planks")
            for x in range(3, 6):
                put(x, y, 7, "minecraft:oak_planks")

        put(2, 0, 3, "minecraft:lantern", "LANTERN", half=1)
        put(6, 0, 3, "minecraft:lantern", "LANTERN", half=1)
        put(4, 4, 6, "minecraft:lantern", "LANTERN", half=1)

        ox, oy, oz = (round(float(v), 4) for v in scene.offsite.spawn_offset)
        with suppress_glass_sync():
            for (x, y, z), (bid, shape, facing, half, axis) in sorted(spec.items()):
                rot = compute_instance_euler(shape, facing=facing, vertical_half=half, pillar_axis=axis)
                spawn_block_object(
                    context,
                    bid,
                    location=(round(x + ox, 4), round(y + oy, 4), round(z + oz, 4)),
                    rotation_euler=rot,
                    collection=build_col,
                    select=False,
                    sync_glass=False,
                )
        sync_scene_glass(scene, force=True)

        scene.offsite.has_imported_region = False
        scene.offsite.replace_imported_region = False
        scene.offsite.pack_name = "Offsite Starter Pavilion"
        scene.offsite.build_slug = "starter_pavilion"
        self.report({"INFO"}, f"Spawned Offsite Starter Pavilion ({len(spec)} native textured block objects).")
        return {"FINISHED"}


class OFFSITE_OT_clear_build(bpy.types.Operator):
    bl_idname = "offsite.clear_build"
    bl_label = "Clear Build"
    bl_description = "Delete all Offsite block objects from the scene"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context: bpy.types.Context):
        removed = 0
        for obj in list(context.scene.objects):
            if is_offsite_exportable_object(obj):
                bpy.data.objects.remove(obj, do_unlink=True)
                removed += 1
        groups_root = bpy.data.collections.get(GROUPS_COLLECTION)
        if groups_root is not None:
            for sub in list(groups_root.children):
                for member in list(sub.objects):
                    bpy.data.objects.remove(member, do_unlink=True)
                bpy.data.collections.remove(sub)
        context.scene.offsite.editing_group_collection = ""
        context.scene.offsite.editing_group_host = ""
        lc_root = _find_layer_collection(context.view_layer.layer_collection, GROUPS_COLLECTION)
        if lc_root is not None:
            lc_root.exclude = True
        context.scene.offsite.has_imported_region = False
        context.scene.offsite.replace_imported_region = False
        clear_rail_snapshot(context.scene)
        clear_glass_snapshot(context.scene)
        self.report({"INFO"}, f"Cleared {removed} Offsite block/group object(s).")
        return {"FINISHED"}


# ---------------------------------------------------------------------------
# Map & Realm Region Import / Export Back Operators
# ---------------------------------------------------------------------------


class OFFSITE_OT_scan_local_worlds(bpy.types.Operator):
    bl_idname = "offsite.scan_local_worlds"
    bl_label = "Scan Local Bedrock Worlds"
    bl_description = "Discover local Bedrock worlds and downloaded Realm backups in Minecraft's minecraftWorlds folders"
    bl_options = {"INTERNAL"}

    def execute(self, context: bpy.types.Context):
        settings = context.scene.offsite
        worlds = discover_local_bedrock_worlds()
        settings.detected_worlds.clear()
        for wpath, wname in worlds:
            item = settings.detected_worlds.add()
            item.name = wname
            item.path = wpath
        if worlds and not settings.import_world_dir:
            settings.import_world_dir = worlds[0][0]
        self.report({"INFO"}, f"Found {len(worlds)} local Bedrock world(s).")
        return {"FINISHED"}


class OFFSITE_OT_use_detected_world(bpy.types.Operator):
    bl_idname = "offsite.use_detected_world"
    bl_label = "Select Detected World"
    bl_description = "Set this local/downloaded Realm world as the active import source"
    bl_options = {"INTERNAL"}

    world_path: StringProperty(name="World Path")

    def execute(self, context: bpy.types.Context):
        context.scene.offsite.import_world_dir = self.world_path
        return {"FINISHED"}


class OFFSITE_OT_import_map_region(bpy.types.Operator):
    bl_idname = "offsite.import_map_region"
    bl_label = "Import Map Region to Blender"
    bl_description = (
        "Import blocks and container statuses (chests, barrels, furnaces, signs, etc.) "
        "within the specified Minecraft coordinate range into Blender"
    )
    bl_options = {"REGISTER", "UNDO"}

    source_override: StringProperty(name="Source Path Override", default="")

    def execute(self, context: bpy.types.Context):
        settings = context.scene.offsite
        try:
            if self.source_override.strip():
                src_path = bpy.path.abspath(self.source_override.strip())
            elif settings.import_source_mode == "WORLD_DIR":
                src_path = bpy.path.abspath(settings.import_world_dir.strip())
            elif settings.import_source_mode == "ARCHIVE_FILE":
                src_path = bpy.path.abspath(settings.import_archive_path.strip())
            elif settings.import_source_mode == "REALM_CLOUD":
                src_path = bpy.path.abspath(settings.realm_cached_mcworld.strip())
                if not src_path:
                    raise ValueError("Download a Realm snapshot first using 'Download & Import Realm'.")
            else:
                raise ValueError(f"Unknown import source mode: {settings.import_source_mode}")

            if not src_path:
                raise ValueError("Specify a Bedrock world folder, .mcworld archive, or .mcstructure file first.")

            cmin = (int(settings.import_min[0]), int(settings.import_min[1]), int(settings.import_min[2]))
            cmax = (int(settings.import_max[0]), int(settings.import_max[1]), int(settings.import_max[2]))
            dim = int(settings.import_dimension)

            region = import_map_region(
                source_path=src_path,
                coord_min=cmin,
                coord_max=cmax,
                dimension=dim,
                use_structure_bounds=bool(settings.import_use_structure_bounds),
                source_kind_override="REALM_CLOUD" if settings.import_source_mode == "REALM_CLOUD" else None,
            )

            spawned, be_count = populate_imported_region(
                context,
                region,
                clear_existing=bool(settings.import_clear_existing),
            )
            self.report(
                {"INFO"},
                f"Imported {spawned} block(s) ({be_count} container/special status preserved) "
                f"from '{region.world_name}' [{region.bounds_min}..{region.bounds_max}].",
            )
            return {"FINISHED"}
        except Exception as exc:
            self.report({"ERROR"}, f"Map import failed: {exc}")
            return {"CANCELLED"}


class OFFSITE_OT_realm_start_login(bpy.types.Operator):
    bl_idname = "offsite.realm_start_login"
    bl_label = "Start Realm Sign-In"
    bl_description = "Request a Microsoft Xbox device code to connect to your Minecraft Bedrock Realms"
    bl_options = {"INTERNAL"}

    open_browser: BoolProperty(name="Open Browser", default=True)

    def execute(self, context: bpy.types.Context):
        settings = context.scene.offsite
        try:
            info = realms_client.start_device_code_login()
            code = info["user_code"]
            uri = info["verification_uri"]
            settings.realm_device_code = code
            settings.realm_device_uri = uri
            settings.realm_status_text = f"Enter code {code} at {uri}, then click 'Complete Sign-In'."
            context.window_manager.clipboard = code
            if self.open_browser:
                webbrowser.open(f"{uri}?otc={code}")
            self.report({"INFO"}, f"Code {code} copied to clipboard. Authorize at {uri} then click Complete Sign-In.")
            return {"FINISHED"}
        except Exception as exc:
            self.report({"ERROR"}, f"Realm sign-in start failed: {exc}")
            return {"CANCELLED"}


class OFFSITE_OT_realm_complete_login(bpy.types.Operator):
    bl_idname = "offsite.realm_complete_login"
    bl_label = "Complete Sign-In & Refresh Realms"
    bl_description = "Finish Microsoft sign-in (or reuse cached token) and list your Bedrock Realms"
    bl_options = {"INTERNAL"}

    def execute(self, context: bpy.types.Context):
        settings = context.scene.offsite
        try:
            if settings.realm_device_code:
                realms_client.complete_device_code_login()
                settings.realm_device_code = ""
            realms = realms_client.list_bedrock_realms()
            settings.cloud_realms.clear()
            for r in realms:
                item = settings.cloud_realms.add()
                item.realm_id = r["id"]
                item.name = r["name"]
                item.active_slot = r["active_slot"]
            if realms:
                settings.selected_realm_id = realms[0]["id"]
                settings.selected_realm_slot = realms[0]["active_slot"]
            settings.realm_status_text = f"Connected: found {len(realms)} Bedrock Realm(s)."
            self.report({"INFO"}, settings.realm_status_text)
            return {"FINISHED"}
        except Exception as exc:
            settings.realm_status_text = str(exc)[:140]
            self.report({"ERROR"}, f"Realm auth/list failed: {exc}")
            return {"CANCELLED"}


class OFFSITE_OT_select_cloud_realm(bpy.types.Operator):
    bl_idname = "offsite.select_cloud_realm"
    bl_label = "Select Cloud Realm"
    bl_options = {"INTERNAL"}

    realm_id: IntProperty(name="Realm ID")
    active_slot: IntProperty(name="Slot", default=1)

    def execute(self, context: bpy.types.Context):
        context.scene.offsite.selected_realm_id = self.realm_id
        context.scene.offsite.selected_realm_slot = self.active_slot
        return {"FINISHED"}


class OFFSITE_OT_realm_download_import(bpy.types.Operator):
    bl_idname = "offsite.realm_download_import"
    bl_label = "Download Realm & Import Range"
    bl_description = "Download the selected Bedrock Realm world snapshot and import the specified coordinate range"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context: bpy.types.Context):
        settings = context.scene.offsite
        if settings.selected_realm_id <= 0:
            self.report({"ERROR"}, "Sign in and select a Realm first.")
            return {"CANCELLED"}
        try:
            mcworld_path = realms_client.download_realm_mcworld(
                realm_id=int(settings.selected_realm_id),
                slot_id=int(settings.selected_realm_slot),
            )
            settings.realm_cached_mcworld = str(mcworld_path)
            settings.import_source_mode = "REALM_CLOUD"
            return bpy.ops.offsite.import_map_region(source_override=str(mcworld_path))
        except Exception as exc:
            self.report({"ERROR"}, f"Realm download failed: {exc}")
            return {"CANCELLED"}


class OFFSITE_OT_export_back_world(bpy.types.Operator):
    bl_idname = "offsite.export_back_world"
    bl_label = "Patch Local World / .mcworld Directly"
    bl_description = (
        "Write edited blocks and restored container inventories directly back into the source Bedrock world "
        "folder or .mcworld archive (close the world in Minecraft first)"
    )
    bl_options = {"REGISTER"}

    target_path_override: StringProperty(name="Target World Path Override", default="")

    def execute(self, context: bpy.types.Context):
        settings = context.scene.offsite
        try:
            target = self.target_path_override.strip() or settings.imported_source_path.strip()
            if not target:
                raise ValueError("No target local Bedrock world or .mcworld path recorded. Import a map first.")
            if not settings.has_imported_region:
                raise ValueError("No imported coordinate region recorded. Import a map region first.")

            voxels = collect_placed_voxels(context)
            target_mc = (int(settings.target_x), int(settings.target_y), int(settings.target_z))
            replace_bounds = (
                (int(settings.imported_min[0]), int(settings.imported_min[1]), int(settings.imported_min[2])),
                (int(settings.imported_max[0]), int(settings.imported_max[1]), int(settings.imported_max[2])),
            )
            dim = int(settings.imported_dimension)

            ops_written, subchunks_written, be_written = patch_world_region(
                target_path=bpy.path.abspath(target),
                voxels=voxels,
                target_mc=target_mc,
                replace_bounds=replace_bounds,
                dimension=dim,
            )
            settings.last_export_summary = (
                f"Patched world directly: {subchunks_written} subchunk(s), {be_written} container/BE(s) restored"
            )
            self.report({"INFO"}, f"{settings.last_export_summary} ({ops_written} LevelDB op(s)).")
            return {"FINISHED"}
        except Exception as exc:
            self.report({"ERROR"}, f"Direct world patch failed: {exc}")
            return {"CANCELLED"}


class OFFSITE_OT_copy_command(bpy.types.Operator):
    bl_idname = "offsite.copy_command"
    bl_label = "Copy Realm Command"
    bl_description = "Copy the in-game /function deploy command to the clipboard"
    bl_options = {"INTERNAL"}

    command: StringProperty(name="Command")

    def execute(self, context: bpy.types.Context):
        cmd = self.command.strip()
        if not cmd:
            slug = sanitize_slug(context.scene.offsite.build_slug or context.scene.offsite.pack_name)
            cmd = f"/function offsite/{slug}/deploy"
        context.window_manager.clipboard = cmd
        self.report({"INFO"}, f"Copied to clipboard: {cmd}")
        return {"FINISHED"}


class OFFSITE_OT_export_mcpack(bpy.types.Operator, ExportHelper):
    bl_idname = "offsite.export_mcpack"
    bl_label = "Export Realm Behavior Pack (.mcpack)"
    bl_description = (
        "Export all Offsite blocks (replacing edited/deleted blocks in imported regions and restoring container items) "
        "as a Realm Behavior Pack"
    )
    bl_options = {"REGISTER"}

    filename_ext = ".mcpack"
    filter_glob: StringProperty(default="*.mcpack", options={"HIDDEN"})
    unpacked_dir: StringProperty(
        name="Unpacked Behavior Pack Directory",
        description="Optional folder path to also emit the unpacked Behavior Pack files",
        default="",
        subtype="DIR_PATH",
    )

    def invoke(self, context: bpy.types.Context, event: bpy.types.Event):
        slug = sanitize_slug(context.scene.offsite.build_slug or context.scene.offsite.pack_name)
        self.filepath = f"Offsite_{slug}.mcpack"
        return super().invoke(context, event)

    def execute(self, context: bpy.types.Context):
        scene = context.scene
        settings = scene.offsite

        try:
            voxels = collect_placed_voxels(scene if isinstance(scene, bpy.types.Context) else context)
            slug = sanitize_slug(settings.build_slug or settings.pack_name, fallback="build")
            pack_name = settings.pack_name.strip() or f"Offsite {slug}"
            target_mc = (int(settings.target_x), int(settings.target_y), int(settings.target_z))

            replace_bounds = None
            if settings.has_imported_region and settings.replace_imported_region:
                replace_bounds = (
                    (int(settings.imported_min[0]), int(settings.imported_min[1]), int(settings.imported_min[2])),
                    (int(settings.imported_max[0]), int(settings.imported_max[1]), int(settings.imported_max[2])),
                )

            tiled = compile_tiled_structures(
                voxels=voxels,
                target_mc=target_mc,
                anchor_mode=settings.anchor_mode,
                empty_space_mode=settings.empty_space_mode,
                namespace="offsite",
                build_slug=slug,
                tile_size=(64, 64, 64),
                validate_overworld_height=bool(settings.validate_overworld_height),
                replace_bounds=replace_bounds,
            )

            files_map = build_behavior_pack_files(
                tiled_build=tiled,
                pack_name=pack_name,
                build_slug=slug,
                pack_version=(
                    int(settings.pack_version[0]),
                    int(settings.pack_version[1]),
                    int(settings.pack_version[2]),
                ),
                animation_mode=settings.animation_mode,
                animation_seconds=float(settings.animation_seconds),
                waterlogged=True,
                deterministic_uuid=bool(settings.deterministic_uuid),
            )

            out_mcpack = Path(bpy.path.abspath(self.filepath))
            if out_mcpack.suffix.lower() != ".mcpack":
                out_mcpack = out_mcpack.with_suffix(".mcpack")
            export_mcpack_archive(files_map, out_mcpack)

            unpacked_target = self.unpacked_dir.strip()
            if not unpacked_target and settings.also_export_unpacked:
                unpacked_target = str(out_mcpack.with_suffix(""))
            if unpacked_target:
                export_unpacked_bp(files_map, Path(bpy.path.abspath(unpacked_target)))

            deploy_cmd = f"/function offsite/{slug}/deploy"
            settings.last_export_path = str(out_mcpack)
            settings.last_deploy_command = deploy_cmd
            be_note = f" | {tiled.total_block_entities} container/BE" if tiled.total_block_entities else ""
            settings.last_export_summary = (
                f"{tiled.total_blocks} blocks{be_note} | {len(tiled.tiles)} tile(s) | "
                f"{tiled.world_min}..{tiled.world_max}"
            )
            self.report({"INFO"}, f"Exported {out_mcpack.name} ({settings.last_export_summary}). Run {deploy_cmd}")
            return {"FINISHED"}
        except Exception as exc:
            self.report({"ERROR"}, f"Offsite export failed: {exc}")
            return {"CANCELLED"}


class OFFSITE_OT_shortcut_group_blocks(bpy.types.Operator):
    bl_idname = "offsite.shortcut_group_blocks"
    bl_label = "Group Offsite Blocks (Ctrl+G)"
    bl_description = "Group selected Offsite blocks into a native modifier-ready Block Group (passes through for non-Offsite objects)"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context: bpy.types.Context) -> bool:
        if context.mode != "OBJECT" or context.scene is None:
            return False
        if is_group_edit_active(context.scene):
            return False
        sel = context.selected_objects
        if not sel:
            return False
        if not all(is_offsite_exportable_object(o) and not _is_object_in_groups_library(o) for o in sel):
            return False
        return len(sel) >= 2 or is_offsite_block_object(sel[0])

    def execute(self, context: bpy.types.Context):
        return bpy.ops.offsite.group_selected_blocks()


class OFFSITE_OT_shortcut_ungroup_blocks(bpy.types.Operator):
    bl_idname = "offsite.shortcut_ungroup_blocks"
    bl_label = "Ungroup Offsite Block Group (Ctrl+Alt+G)"
    bl_description = "Ungroup/bake selected Offsite Block Group(s) (passes through when no Block Group is selected)"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context: bpy.types.Context) -> bool:
        if context.mode != "OBJECT" or context.scene is None:
            return False
        return any(is_offsite_group_object(o) for o in context.selected_objects)

    def execute(self, context: bpy.types.Context):
        return bpy.ops.offsite.ungroup_blocks()


class OFFSITE_OT_shortcut_toggle_edit_group(bpy.types.Operator):
    bl_idname = "offsite.shortcut_toggle_edit_group"
    bl_label = "Edit Offsite Block Group (Tab)"
    bl_description = "Enter or exit in-place editing of an Offsite Block Group (passes through to Mesh Edit Mode for normal objects)"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context: bpy.types.Context) -> bool:
        if context.mode != "OBJECT" or context.scene is None:
            return False
        active = context.active_object
        if is_offsite_group_object(active):
            return True
        if is_group_edit_active(context.scene):
            if active is None or _is_object_in_groups_library(active):
                return True
        return False

    def execute(self, context: bpy.types.Context):
        return bpy.ops.offsite.toggle_edit_group()


_ADDON_KEYMAPS: list[tuple[bpy.types.KeyMap, bpy.types.KeyMapItem]] = []


def register_keymaps() -> None:
    """Bind native Object Mode Ctrl+G / Ctrl+Alt+G / Tab shortcuts for Offsite BlockGroups with pass-through poll()."""
    unregister_keymaps()
    wm = getattr(bpy.context, "window_manager", None)
    if wm is None or wm.keyconfigs.addon is None:
        return
    km = wm.keyconfigs.addon.keymaps.new(name="Object Mode", space_type="EMPTY")

    kmi_grp = km.keymap_items.new("offsite.shortcut_group_blocks", type="G", value="PRESS", ctrl=True)
    _ADDON_KEYMAPS.append((km, kmi_grp))

    kmi_ungrp = km.keymap_items.new(
        "offsite.shortcut_ungroup_blocks", type="G", value="PRESS", ctrl=True, alt=True
    )
    _ADDON_KEYMAPS.append((km, kmi_ungrp))

    kmi_tab = km.keymap_items.new("offsite.shortcut_toggle_edit_group", type="TAB", value="PRESS")
    _ADDON_KEYMAPS.append((km, kmi_tab))


def unregister_keymaps() -> None:
    for km, kmi in reversed(_ADDON_KEYMAPS):
        try:
            km.keymap_items.remove(kmi)
        except Exception:
            pass
    _ADDON_KEYMAPS.clear()


CLASSES = (
    OFFSITE_OT_init_session,
    OFFSITE_OT_toggle_grid_snap,
    OFFSITE_OT_select_block,
    OFFSITE_OT_spawn_block,
    OFFSITE_OT_reset_spawn_offset,
    OFFSITE_OT_palette_page,
    OFFSITE_OT_palette_click,
    OFFSITE_OT_replace_selected,
    OFFSITE_OT_snap_selected,
    OFFSITE_OT_group_selected_blocks,
    OFFSITE_OT_toggle_edit_group,
    OFFSITE_OT_ungroup_blocks,
    OFFSITE_OT_add_group_modifier,
    OFFSITE_OT_shortcut_group_blocks,
    OFFSITE_OT_shortcut_ungroup_blocks,
    OFFSITE_OT_shortcut_toggle_edit_group,
    OFFSITE_OT_add_custom_block,
    OFFSITE_OT_fill_box,
    OFFSITE_OT_voxelize_mesh,
    OFFSITE_OT_load_sample_pavilion,
    OFFSITE_OT_clear_build,
    OFFSITE_OT_scan_local_worlds,
    OFFSITE_OT_use_detected_world,
    OFFSITE_OT_import_map_region,
    OFFSITE_OT_realm_start_login,
    OFFSITE_OT_realm_complete_login,
    OFFSITE_OT_select_cloud_realm,
    OFFSITE_OT_realm_download_import,
    OFFSITE_OT_export_back_world,
    OFFSITE_OT_copy_command,
    OFFSITE_OT_export_mcpack,
)
