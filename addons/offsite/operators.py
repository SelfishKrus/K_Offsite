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
from .catalog import CATALOG, BlockDef, FaceTextures, compute_instance_euler, nearest_catalog_block
from .icons import reload_icons
from .mcpack import (
    build_behavior_pack_files,
    export_mcpack_archive,
    export_unpacked_bp,
    sanitize_slug,
)
from .mcstructure import compile_tiled_structures
from .scene_grid import (
    collect_placed_voxels,
    configure_native_blender_environment,
    ensure_block_mesh,
    ensure_build_collection,
    get_all_block_defs,
    is_offsite_block_object,
    populate_imported_region,
    replace_block_object_type,
    spawn_block_object,
)


def _snapped_cursor_grid(scene: bpy.types.Scene) -> tuple[int, int, int]:
    cur = scene.cursor.location
    return (round(cur.x), round(cur.y), round(cur.z))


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


class OFFSITE_OT_palette_click(bpy.types.Operator):
    bl_idname = "offsite.palette_click"
    bl_label = "Use Bedrock Block"
    bl_description = (
        "Click to add this official-textured block at the 3D Cursor (native Shift+A workflow), "
        "or Alt/Shift+Click (or Swap mode) to replace selected Offsite blocks"
    )
    bl_options = {"REGISTER", "UNDO"}

    block_id: StringProperty(name="Block ID")
    force_replace: BoolProperty(name="Force Replace", default=False)
    force_add: BoolProperty(name="Force Add", default=False)

    def invoke(self, context: bpy.types.Context, event: bpy.types.Event):
        self._modifier_replace = bool(event.alt or event.shift)
        return self.execute(context)

    def execute(self, context: bpy.types.Context):
        scene = context.scene
        settings = scene.offsite
        bid = self.block_id.strip() or settings.active_block_id
        settings.active_block_id = bid

        if context.screen is not None:
            for area in context.screen.areas:
                if area.type == "VIEW_3D":
                    for space in area.spaces:
                        if space.type == "VIEW_3D" and space.shading.type == "SOLID":
                            space.shading.color_type = "TEXTURE"

        selected_blocks = [o for o in context.selected_objects if is_offsite_block_object(o)]
        do_replace = (
            self.force_replace
            or (not self.force_add and (getattr(self, "_modifier_replace", False) or settings.click_action == "REPLACE"))
        )

        if do_replace and selected_blocks:
            for obj in selected_blocks:
                replace_block_object_type(scene, obj, bid)
            self.report({"INFO"}, f"Swapped {len(selected_blocks)} block(s) to {bid}.")
            return {"FINISHED"}

        loc = _snapped_cursor_grid(scene)
        spawn_block_object(context, bid, location=loc, select=True)
        self.report({"INFO"}, f"Added {bid} at {loc}. Use native G / R / Shift+D / Alt+D.")
        return {"FINISHED"}


class OFFSITE_OT_replace_selected(bpy.types.Operator):
    bl_idname = "offsite.replace_selected"
    bl_label = "Replace Selected Blocks"
    bl_description = "Swap all selected Offsite block objects to the active block type while preserving transforms"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context: bpy.types.Context):
        scene = context.scene
        bid = scene.offsite.active_block_id
        selected = [o for o in context.selected_objects if is_offsite_block_object(o)]
        if not selected:
            self.report({"WARNING"}, "Select one or more Offsite block objects first.")
            return {"CANCELLED"}
        for obj in selected:
            replace_block_object_type(scene, obj, bid)
        self.report({"INFO"}, f"Replaced {len(selected)} selected block(s) with {bid}.")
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
            obj.location = (round(obj.location.x), round(obj.location.y), round(obj.location.z))
            obj.rotation_euler = (
                round(obj.rotation_euler.x / half_pi) * half_pi,
                round(obj.rotation_euler.y / half_pi) * half_pi,
                round(obj.rotation_euler.z / half_pi) * half_pi,
            )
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
                existing_map[(round(obj.location.x), round(obj.location.y), round(obj.location.z))] = obj

        bid = settings.active_block_id
        changed = 0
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
                            replace_block_object_type(scene, old, bid)
                        else:
                            spawn_block_object(context, bid, location=(bx, by, bz), collection=build_col, select=False)
                        changed += 1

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
        if source_obj is None or source_obj.type != "MESH" or is_offsite_block_object(source_obj):
            self.report({"ERROR"}, "Select a standard Blender Mesh object to voxelize.")
            return {"CANCELLED"}

        build_col = ensure_build_collection(scene)
        vox_col = bpy.data.collections.new(f"Offsite_Vox_{source_obj.name}")
        build_col.children.link(vox_col)

        depsgraph = context.evaluated_depsgraph_get()
        eval_obj = source_obj.evaluated_get(depsgraph)
        world_mat = eval_obj.matrix_world.copy()
        inv_mat = world_mat.inverted()

        corners = [world_mat @ Vector(corner) for corner in eval_obj.bound_box]
        min_x = math.floor(min(c.x for c in corners))
        min_y = math.floor(min(c.y for c in corners))
        min_z = math.floor(min(c.z for c in corners))
        max_x = math.ceil(max(c.x for c in corners))
        max_y = math.ceil(max(c.y for c in corners))
        max_z = math.ceil(max(c.z for c in corners))

        est_cells = (max_x - min_x + 1) * (max_y - min_y + 1) * (max_z - min_z + 1)
        if est_cells > 25000:
            self.report({"ERROR"}, f"Bounding volume ({est_cells} cells) exceeds 25,000-cell limit.")
            return {"CANCELLED"}

        bvh = BVHTree.FromObject(eval_obj, depsgraph)
        eval_mesh = eval_obj.to_mesh()
        added = 0
        try:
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
            shell_threshold = 0.72
            ray_dir_local = (inv_mat.to_3x3() @ Vector((1.0, 0.137, 0.071))).normalized()

            for bx in range(min_x, max_x + 1):
                for by in range(min_y, max_y + 1):
                    for bz in range(min_z, max_z + 1):
                        world_center = Vector((float(bx), float(by), float(bz)))
                        local_center = inv_mat @ world_center
                        nearest_loc, _normal, poly_idx, _dist = bvh.find_nearest(local_center)
                        if nearest_loc is None:
                            continue
                        world_dist = ((world_mat @ nearest_loc) - world_center).length
                        occupied = world_dist <= shell_threshold
                        if not occupied and fill_interior:
                            hits = 0
                            probe = local_center.copy()
                            for _ in range(32):
                                h_loc, _h_norm, _h_idx, _h_dist = bvh.ray_cast(probe, ray_dir_local)
                                if h_loc is None:
                                    break
                                hits += 1
                                probe = h_loc + ray_dir_local * 1e-4
                            occupied = (hits % 2) == 1
                        if occupied:
                            spawn_block_object(
                                context,
                                block_for_poly(poly_idx),
                                location=(bx, by, bz),
                                collection=vox_col,
                                select=False,
                            )
                            added += 1
        finally:
            eval_obj.to_mesh_clear()

        self.report({"INFO"}, f"Voxelized '{source_obj.name}' into {added} selectable Bedrock block object(s).")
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

        for (x, y, z), (bid, shape, facing, half, axis) in sorted(spec.items()):
            rot = compute_instance_euler(shape, facing=facing, vertical_half=half, pillar_axis=axis)
            spawn_block_object(context, bid, location=(x, y, z), rotation_euler=rot, collection=build_col, select=False)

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
            if is_offsite_block_object(obj):
                bpy.data.objects.remove(obj, do_unlink=True)
                removed += 1
        context.scene.offsite.has_imported_region = False
        context.scene.offsite.replace_imported_region = False
        self.report({"INFO"}, f"Cleared {removed} Offsite block object(s).")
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


CLASSES = (
    OFFSITE_OT_init_session,
    OFFSITE_OT_toggle_grid_snap,
    OFFSITE_OT_palette_click,
    OFFSITE_OT_replace_selected,
    OFFSITE_OT_snap_selected,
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
