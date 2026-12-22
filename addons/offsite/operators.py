"""Blender operators for interactive voxel building, mesh voxelization, presets, and Realm .mcpack export."""

from __future__ import annotations

import math
from pathlib import Path

import bpy
from bpy.props import BoolProperty, IntProperty, IntVectorProperty, StringProperty
from bpy_extras.io_utils import ExportHelper
from bpy_extras.view3d_utils import region_2d_to_origin_3d, region_2d_to_vector_3d
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from .catalog import CATALOG, nearest_catalog_block
from .mcpack import (
    build_behavior_pack_files,
    export_mcpack_archive,
    export_unpacked_bp,
    sanitize_slug,
)
from .mcstructure import compile_tiled_structures
from .scene_grid import (
    CURSOR_OBJECT_NAME,
    GRID_OBJECT_NAME,
    VoxelRecord,
    collect_placed_voxels,
    ensure_cursor,
    ensure_prototypes,
    ensure_voxel_grid,
    get_all_block_defs,
    raycast_voxel_scene,
    read_voxel_dict,
    resolve_block_index,
    write_voxel_dict,
)

_FACING_LABELS = ("North (+Y / -Z)", "East (+X)", "South (-Y / +Z)", "West (-X)")
_HALF_LABELS = ("Bottom", "Top")
_AXIS_LABELS = ("Y (Vertical)", "X (East-West)", "Z (North-South)")


class OFFSITE_OT_init_session(bpy.types.Operator):
    bl_idname = "offsite.init_session"
    bl_label = "Initialize Offsite Session"
    bl_description = "Set up Offsite collections, block prototypes, voxel grid, and North/Origin compass"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context: bpy.types.Context):
        ensure_voxel_grid(context.scene)
        # Configure viewport grid scale to 1.0m = 1 Minecraft block when a 3D view is open
        if context.screen is not None:
            for area in context.screen.areas:
                if area.type == "VIEW_3D":
                    for space in area.spaces:
                        if space.type == "VIEW_3D":
                            space.overlay.grid_scale = 1.0
                            if space.shading.type == "SOLID":
                                space.shading.color_type = "MATERIAL"
        self.report({"INFO"}, "Offsite session initialized (1m = 1 Bedrock block; +Y = North).")
        return {"FINISHED"}


class OFFSITE_OT_select_block(bpy.types.Operator):
    bl_idname = "offsite.select_block"
    bl_label = "Select Block"
    bl_description = "Select this Minecraft Bedrock block as the active placement block"
    bl_options = {"INTERNAL"}

    block_id: StringProperty(name="Block ID")

    def execute(self, context: bpy.types.Context):
        context.scene.offsite.active_block_id = self.block_id
        return {"FINISHED"}


class OFFSITE_OT_add_custom_block(bpy.types.Operator):
    bl_idname = "offsite.add_custom_block"
    bl_label = "Add Custom Bedrock Block"
    bl_description = "Register any custom Bedrock namespaced block ID into the scene palette"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context: bpy.types.Context):
        settings = context.scene.offsite
        raw_id = settings.custom_block_id.strip().lower()
        if not raw_id:
            self.report({"ERROR"}, "Enter a Bedrock block ID (e.g. minecraft:amethyst_block).")
            return {"CANCELLED"}
        if ":" not in raw_id:
            raw_id = f"minecraft:{raw_id}"

        # Check duplicates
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

        ensure_prototypes(context.scene)
        ensure_voxel_grid(context.scene)
        settings.active_block_id = raw_id
        self.report({"INFO"}, f"Added custom block '{raw_id}' to palette.")
        return {"FINISHED"}


class OFFSITE_OT_place_block(bpy.types.Operator):
    bl_idname = "offsite.place_block"
    bl_label = "Place / Remove Block"
    bl_description = "Place or remove one block at the 3D cursor (or explicit integer grid coordinate)"
    bl_options = {"REGISTER", "UNDO"}

    use_explicit_coord: BoolProperty(name="Use Explicit Coord", default=False)
    coord: IntVectorProperty(name="Grid Coord", size=3, default=(0, 0, 0))
    remove: BoolProperty(name="Remove Block", default=False)

    def execute(self, context: bpy.types.Context):
        scene = context.scene
        settings = scene.offsite
        ensure_voxel_grid(scene)

        if self.use_explicit_coord:
            cell = (int(self.coord[0]), int(self.coord[1]), int(self.coord[2]))
        else:
            cur = scene.cursor.location
            cell = (math.floor(cur.x), math.floor(cur.y), math.floor(cur.z))

        voxel_map = read_voxel_dict(scene)
        if self.remove:
            removed = voxel_map.pop(cell, None)
            write_voxel_dict(scene, voxel_map)
            msg = f"Removed block at {cell}." if removed else f"No block at {cell}."
            self.report({"INFO"}, msg)
            return {"FINISHED"}

        proto_idx = resolve_block_index(scene, settings.active_block_id)
        voxel_map[cell] = VoxelRecord(
            proto_idx=proto_idx,
            facing=int(settings.active_facing),
            vertical_half=int(settings.active_vertical_half),
            pillar_axis=int(settings.active_pillar_axis),
            waterlogged=bool(settings.active_waterlogged),
        )
        write_voxel_dict(scene, voxel_map)
        self.report({"INFO"}, f"Placed {settings.active_block_id} at {cell}.")
        return {"FINISHED"}


class OFFSITE_OT_fill_box(bpy.types.Operator):
    bl_idname = "offsite.fill_box"
    bl_label = "Fill / Hollow Box"
    bl_description = "Fill, hollow, or clear a 3D box in Blender grid coordinates"
    bl_options = {"REGISTER", "UNDO"}

    mode: StringProperty(name="Mode", default="SOLID")  # SOLID, HOLLOW, CLEAR

    def execute(self, context: bpy.types.Context):
        scene = context.scene
        settings = scene.offsite
        ensure_voxel_grid(scene)

        x0, x1 = sorted((int(settings.box_min[0]), int(settings.box_max[0])))
        y0, y1 = sorted((int(settings.box_min[1]), int(settings.box_max[1])))
        z0, z1 = sorted((int(settings.box_min[2]), int(settings.box_max[2])))

        volume = (x1 - x0 + 1) * (y1 - y0 + 1) * (z1 - z0 + 1)
        if volume > 250000:
            self.report({"ERROR"}, f"Box volume ({volume} blocks) exceeds 250,000-block safety limit.")
            return {"CANCELLED"}

        voxel_map = read_voxel_dict(scene)
        proto_idx = resolve_block_index(scene, settings.active_block_id)
        facing = int(settings.active_facing)
        half = int(settings.active_vertical_half)
        axis = int(settings.active_pillar_axis)
        wl = bool(settings.active_waterlogged)

        changed = 0
        for bx in range(x0, x1 + 1):
            for by in range(y0, y1 + 1):
                for bz in range(z0, z1 + 1):
                    if self.mode == "HOLLOW":
                        is_shell = bx in (x0, x1) or by in (y0, y1) or bz in (z0, z1)
                        if not is_shell:
                            continue
                    if self.mode == "CLEAR":
                        if (bx, by, bz) in voxel_map:
                            del voxel_map[(bx, by, bz)]
                            changed += 1
                    else:
                        voxel_map[(bx, by, bz)] = VoxelRecord(
                            proto_idx=proto_idx,
                            facing=facing,
                            vertical_half=half,
                            pillar_axis=axis,
                            waterlogged=wl,
                        )
                        changed += 1

        write_voxel_dict(scene, voxel_map)
        self.report({"INFO"}, f"Box {self.mode.lower()}: updated {changed} voxel(s).")
        return {"FINISHED"}


class OFFSITE_OT_voxelize_mesh(bpy.types.Operator):
    bl_idname = "offsite.voxelize_mesh"
    bl_label = "Voxelize Selected Mesh"
    bl_description = "Convert the active selected Blender mesh object into Minecraft Bedrock blocks"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context: bpy.types.Context):
        scene = context.scene
        settings = scene.offsite
        source_obj = context.active_object
        if source_obj is None or source_obj.type != "MESH" or source_obj.name == GRID_OBJECT_NAME:
            self.report({"ERROR"}, "Select a standard Blender Mesh object to voxelize.")
            return {"CANCELLED"}

        ensure_voxel_grid(scene)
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
        if est_cells > 200000:
            self.report(
                {"ERROR"},
                f"Bounding volume ({est_cells} voxels) exceeds 200,000-cell limit. Scale down the mesh first.",
            )
            return {"CANCELLED"}

        bvh = BVHTree.FromObject(eval_obj, depsgraph)
        eval_mesh = eval_obj.to_mesh()
        try:
            mats = list(eval_mesh.materials)
            poly_mat_indices = [p.material_index for p in eval_mesh.polygons]
            mat_proto_cache: dict[int, int] = {}

            def proto_for_poly(poly_idx: int) -> int:
                if not settings.voxelize_match_color:
                    return resolve_block_index(scene, settings.active_block_id)
                if poly_idx < 0 or poly_idx >= len(poly_mat_indices):
                    return resolve_block_index(scene, settings.active_block_id)
                mat_slot = poly_mat_indices[poly_idx]
                if mat_slot not in mat_proto_cache:
                    rgba = (0.5, 0.5, 0.5, 1.0)
                    if 0 <= mat_slot < len(mats) and mats[mat_slot] is not None:
                        rgba = tuple(mats[mat_slot].diffuse_color)
                    mat_proto_cache[mat_slot] = nearest_catalog_block(rgba)
                return mat_proto_cache[mat_slot]

            voxel_map = read_voxel_dict(scene)
            added = 0
            fill_interior = bool(settings.voxelize_fill_interior)
            shell_threshold = 0.72
            ray_dir_local = (inv_mat.to_3x3() @ Vector((1.0, 0.137, 0.071))).normalized()

            for bx in range(min_x, max_x):
                for by in range(min_y, max_y):
                    for bz in range(min_z, max_z):
                        world_center = Vector((bx + 0.5, by + 0.5, bz + 0.5))
                        local_center = inv_mat @ world_center
                        nearest_loc, _normal, poly_idx, _dist = bvh.find_nearest(local_center)
                        if nearest_loc is None:
                            continue
                        world_dist = ((world_mat @ nearest_loc) - world_center).length
                        occupied = world_dist <= shell_threshold

                        if not occupied and fill_interior:
                            # Odd-even ray parity test in local object space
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
                            voxel_map[(bx, by, bz)] = VoxelRecord(proto_idx=proto_for_poly(poly_idx))
                            added += 1

            write_voxel_dict(scene, voxel_map)
        finally:
            eval_obj.to_mesh_clear()

        self.report({"INFO"}, f"Voxelized '{source_obj.name}' into {added} Bedrock block(s).")
        return {"FINISHED"}


class OFFSITE_OT_load_sample_pavilion(bpy.types.Operator):
    bl_idname = "offsite.load_sample_pavilion"
    bl_label = "Load Starter Pavilion"
    bl_description = "Generate a multi-block Offsite Starter Pavilion showcasing stairs, slabs, pillars, glass, and hanging lanterns"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context: bpy.types.Context):
        scene = context.scene
        ensure_voxel_grid(scene)

        def pid(block_id: str) -> int:
            return resolve_block_index(scene, block_id)

        stone_bricks = pid("minecraft:stone_bricks")
        chiseled = pid("minecraft:chiseled_stone_bricks")
        stone_stairs = pid("minecraft:stone_brick_stairs")
        oak_planks = pid("minecraft:oak_planks")
        spruce_planks = pid("minecraft:spruce_planks")
        oak_log = pid("minecraft:oak_log")
        oak_stairs = pid("minecraft:oak_stairs")
        spruce_slab = pid("minecraft:spruce_slab")
        glass_pane = pid("minecraft:glass_pane")
        oak_fence = pid("minecraft:oak_fence")
        lantern = pid("minecraft:lantern")
        sea_lantern = pid("minecraft:sea_lantern")

        voxels: dict[tuple[int, int, int], VoxelRecord] = {}

        # 1. Foundation platform: x in [0..8], y in [0..8], z = 0
        for x in range(0, 9):
            for y in range(0, 9):
                is_edge = x in (0, 8) or y in (0, 8)
                is_center = x == 4 and y == 4
                if is_center:
                    voxels[(x, y, 0)] = VoxelRecord(sea_lantern)
                elif is_edge:
                    voxels[(x, y, 0)] = VoxelRecord(chiseled if (x in (0, 8) and y in (0, 8)) else stone_bricks)
                else:
                    checker = (x + y) % 2 == 0
                    voxels[(x, y, 0)] = VoxelRecord(oak_planks if checker else spruce_planks)

        # 2. South entrance stairs at y = -1 ascending toward North (+Y -> facing=0)
        for x in (3, 4, 5):
            voxels[(x, -1, 0)] = VoxelRecord(stone_stairs, facing=0, vertical_half=0)

        # 3. Four vertical oak log corner pillars: z in [1..4]
        for x in (0, 8):
            for y in (0, 8):
                for z in range(1, 5):
                    voxels[(x, y, z)] = VoxelRecord(oak_log, pillar_axis=0)

        # 4. Horizontal timber tie-beams at z = 4
        for x in range(1, 8):
            voxels[(x, 0, 4)] = VoxelRecord(oak_log, pillar_axis=1)  # East-West (X)
            voxels[(x, 8, 4)] = VoxelRecord(oak_log, pillar_axis=1)
        for y in range(1, 8):
            voxels[(0, y, 4)] = VoxelRecord(oak_log, pillar_axis=2)  # North-South (Z)
            voxels[(8, y, 4)] = VoxelRecord(oak_log, pillar_axis=2)

        # 5. Perimeter walls, railings, and glass windows (z in [1..3])
        for x in range(1, 8):
            # North back wall (y = 8)
            voxels[(x, 8, 1)] = VoxelRecord(stone_bricks)
            voxels[(x, 8, 2)] = VoxelRecord(glass_pane if x in (2, 3, 5, 6) else oak_planks, facing=0)
            voxels[(x, 8, 3)] = VoxelRecord(glass_pane if x in (2, 3, 5, 6) else oak_planks, facing=0)
            # South front entrance (y = 0, doorway open at x in 3..5)
            if x not in (3, 4, 5):
                voxels[(x, 0, 1)] = VoxelRecord(oak_fence)
                voxels[(x, 0, 3)] = VoxelRecord(oak_stairs, facing=2, vertical_half=1)

        for y in range(1, 8):
            for x in (0, 8):
                voxels[(x, y, 1)] = VoxelRecord(stone_bricks if y in (1, 7) else oak_fence)
                if y in (1, 7):
                    voxels[(x, y, 2)] = VoxelRecord(oak_planks)
                    voxels[(x, y, 3)] = VoxelRecord(oak_planks)

        # 6. Pitched gable roof along X with East/West stair slopes and spruce ridge slabs
        # Eaves at z=5 (x=-1..9), steps rising inward to ridge at x=4, z=7
        for y in range(-1, 10):
            # West slope (ascending East -> facing=1)
            voxels[(-1, y, 4)] = VoxelRecord(oak_stairs, facing=1, vertical_half=0)
            voxels[(0, y, 5)] = VoxelRecord(oak_stairs, facing=1, vertical_half=0)
            voxels[(1, y, 6)] = VoxelRecord(oak_stairs, facing=1, vertical_half=0)
            voxels[(2, y, 7)] = VoxelRecord(oak_stairs, facing=1, vertical_half=0)
            # East slope (ascending West -> facing=3)
            voxels[(9, y, 4)] = VoxelRecord(oak_stairs, facing=3, vertical_half=0)
            voxels[(8, y, 5)] = VoxelRecord(oak_stairs, facing=3, vertical_half=0)
            voxels[(7, y, 6)] = VoxelRecord(oak_stairs, facing=3, vertical_half=0)
            voxels[(6, y, 7)] = VoxelRecord(oak_stairs, facing=3, vertical_half=0)
            # Center flat roof deck + crown slabs
            voxels[(3, y, 7)] = VoxelRecord(spruce_slab, vertical_half=1)
            voxels[(4, y, 8)] = VoxelRecord(spruce_slab, vertical_half=0)
            voxels[(5, y, 7)] = VoxelRecord(spruce_slab, vertical_half=1)

        # Gable infill triangles on North (y=8) and South (y=0)
        for y in (0, 8):
            for x in range(1, 8):
                voxels[(x, y, 5)] = VoxelRecord(oak_planks)
            for x in range(2, 7):
                voxels[(x, y, 6)] = VoxelRecord(oak_planks)
            for x in range(3, 6):
                voxels[(x, y, 7)] = VoxelRecord(oak_planks)

        # 7. Hanging lanterns inside and at the front entrance
        voxels[(2, 0, 3)] = VoxelRecord(lantern, vertical_half=1)
        voxels[(6, 0, 3)] = VoxelRecord(lantern, vertical_half=1)
        voxels[(4, 4, 6)] = VoxelRecord(lantern, vertical_half=1)

        write_voxel_dict(scene, voxels)
        scene.offsite.pack_name = "Offsite Starter Pavilion"
        scene.offsite.build_slug = "starter_pavilion"
        self.report({"INFO"}, f"Loaded Offsite Starter Pavilion ({len(voxels)} blocks).")
        return {"FINISHED"}


class OFFSITE_OT_clear_build(bpy.types.Operator):
    bl_idname = "offsite.clear_build"
    bl_label = "Clear Build"
    bl_description = "Remove all placed blocks from Offsite_VoxelGrid"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context: bpy.types.Context):
        write_voxel_dict(context.scene, {})
        self.report({"INFO"}, "Cleared Offsite build.")
        return {"FINISHED"}


class OFFSITE_OT_modal_builder(bpy.types.Operator):
    bl_idname = "offsite.modal_builder"
    bl_label = "Interactive Block Builder"
    bl_description = (
        "Click in the 3D Viewport to place/break Minecraft Bedrock blocks on the 1m voxel grid "
        "(LMB: Place, RMB/X: Break, Alt+LMB: Pick Block, R: Rotate, V: Flip Half, A: Pillar Axis, Esc/Q: Exit)"
    )
    bl_options = {"REGISTER", "UNDO"}

    _hit_cell: tuple[int, int, int] | None = None
    _place_cell: tuple[int, int, int] | None = None

    def _update_header(self, context: bpy.types.Context) -> None:
        settings = context.scene.offsite
        area = context.area
        if area is None:
            return
        facing_txt = _FACING_LABELS[int(settings.active_facing) % 4]
        half_txt = _HALF_LABELS[1 if int(settings.active_vertical_half) else 0]
        axis_txt = _AXIS_LABELS[int(settings.active_pillar_axis) % 3]
        area.header_text_set(
            f"Offsite Builder | Block: {settings.active_block_id} | Facing[R]: {facing_txt} | "
            f"Half[V]: {half_txt} | Axis[A]: {axis_txt} | "
            f"LMB: Place | RMB/X: Break | Alt+LMB: Pick | Esc/Q: Done"
        )

    def _update_cursor(self, context: bpy.types.Context, event: bpy.types.Event) -> None:
        region = context.region
        rv3d = context.region_data
        if region is None or rv3d is None:
            return
        coord = (event.mouse_region_x, event.mouse_region_y)
        ray_origin = region_2d_to_origin_3d(region, rv3d, coord)
        ray_dir = region_2d_to_vector_3d(region, rv3d, coord).normalized()
        self._hit_cell, self._place_cell = raycast_voxel_scene(context, ray_origin, ray_dir)

        cursor_obj = ensure_cursor(context.scene)
        if self._place_cell is not None:
            cursor_obj.hide_viewport = False
            cursor_obj.location = (
                float(self._place_cell[0]),
                float(self._place_cell[1]),
                float(self._place_cell[2]),
            )
        else:
            cursor_obj.hide_viewport = True

    def _finish(self, context: bpy.types.Context) -> None:
        cursor_obj = bpy.data.objects.get(CURSOR_OBJECT_NAME)
        if cursor_obj is not None:
            cursor_obj.hide_viewport = True
        if context.area is not None:
            context.area.header_text_set(None)

    def invoke(self, context: bpy.types.Context, event: bpy.types.Event):
        if context.area is None or context.area.type != "VIEW_3D":
            self.report({"WARNING"}, "Launch the Interactive Block Builder from a 3D Viewport.")
            return {"CANCELLED"}
        ensure_voxel_grid(context.scene)
        self._update_cursor(context, event)
        self._update_header(context)
        context.window_manager.modal_handler_add(self)
        return {"RUNNING_MODAL"}

    def modal(self, context: bpy.types.Context, event: bpy.types.Event):
        scene = context.scene
        settings = scene.offsite

        # Pass viewport navigation straight through to Blender
        if event.type in {"MIDDLEMOUSE", "WHEELUPMOUSE", "WHEELDOWNMOUSE", "TRACKPADPAN", "TRACKPADZOOM"}:
            return {"PASS_THROUGH"}

        if event.type in {"ESC", "Q"} and event.value == "PRESS":
            self._finish(context)
            return {"FINISHED"}

        if event.type == "MOUSEMOVE":
            self._update_cursor(context, event)
            return {"RUNNING_MODAL"}

        if event.type == "R" and event.value == "PRESS":
            settings.active_facing = str((int(settings.active_facing) + 1) % 4)
            self._update_header(context)
            return {"RUNNING_MODAL"}

        if event.type == "V" and event.value == "PRESS":
            settings.active_vertical_half = "0" if int(settings.active_vertical_half) else "1"
            self._update_header(context)
            return {"RUNNING_MODAL"}

        if event.type == "A" and event.value == "PRESS":
            settings.active_pillar_axis = str((int(settings.active_pillar_axis) + 1) % 3)
            self._update_header(context)
            return {"RUNNING_MODAL"}

        # Eyedropper Pick Block: Alt + LMB
        if event.type == "LEFTMOUSE" and event.value == "PRESS" and event.alt:
            self._update_cursor(context, event)
            if self._hit_cell is not None:
                voxel_map = read_voxel_dict(scene)
                rec = voxel_map.get(self._hit_cell)
                all_defs = get_all_block_defs(scene)
                if rec is not None and 0 <= rec.proto_idx < len(all_defs):
                    settings.active_block_id = all_defs[rec.proto_idx].block_id
                    settings.active_facing = str(rec.facing % 4)
                    settings.active_vertical_half = str(1 if rec.vertical_half else 0)
                    settings.active_pillar_axis = str(rec.pillar_axis % 3)
                    settings.active_waterlogged = bool(rec.waterlogged)
                    self._update_header(context)
            return {"RUNNING_MODAL"}

        # Place block: LMB (not Alt)
        if event.type == "LEFTMOUSE" and event.value == "PRESS" and not event.alt:
            self._update_cursor(context, event)
            if self._place_cell is not None:
                voxel_map = read_voxel_dict(scene)
                proto_idx = resolve_block_index(scene, settings.active_block_id)
                voxel_map[self._place_cell] = VoxelRecord(
                    proto_idx=proto_idx,
                    facing=int(settings.active_facing),
                    vertical_half=int(settings.active_vertical_half),
                    pillar_axis=int(settings.active_pillar_axis),
                    waterlogged=bool(settings.active_waterlogged),
                )
                write_voxel_dict(scene, voxel_map)
                self._update_cursor(context, event)
            return {"RUNNING_MODAL"}

        # Break block: RMB or X
        if event.type in {"RIGHTMOUSE", "X"} and event.value == "PRESS":
            self._update_cursor(context, event)
            if self._hit_cell is not None:
                voxel_map = read_voxel_dict(scene)
                if self._hit_cell in voxel_map:
                    del voxel_map[self._hit_cell]
                    write_voxel_dict(scene, voxel_map)
                    self._update_cursor(context, event)
            return {"RUNNING_MODAL"}

        return {"PASS_THROUGH"}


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
    bl_description = "Export the current Offsite build as a coordinate-targeted Bedrock & Realm Behavior Pack"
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
            voxels = collect_placed_voxels(scene)
            slug = sanitize_slug(settings.build_slug or settings.pack_name, fallback="build")
            pack_name = settings.pack_name.strip() or f"Offsite {slug}"
            target_mc = (int(settings.target_x), int(settings.target_y), int(settings.target_z))

            tiled = compile_tiled_structures(
                voxels=voxels,
                target_mc=target_mc,
                anchor_mode=settings.anchor_mode,
                empty_space_mode=settings.empty_space_mode,
                namespace="offsite",
                build_slug=slug,
                tile_size=(64, 64, 64),
                validate_overworld_height=bool(settings.validate_overworld_height),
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
            settings.last_export_summary = (
                f"{tiled.total_blocks} blocks | {len(tiled.tiles)} tile(s) | "
                f"MC bounds {tiled.world_min}..{tiled.world_max}"
            )
            self.report({"INFO"}, f"Exported {out_mcpack.name} ({settings.last_export_summary}). Run {deploy_cmd}")
            return {"FINISHED"}
        except Exception as exc:
            self.report({"ERROR"}, f"Offsite export failed: {exc}")
            return {"CANCELLED"}


CLASSES = (
    OFFSITE_OT_init_session,
    OFFSITE_OT_select_block,
    OFFSITE_OT_add_custom_block,
    OFFSITE_OT_place_block,
    OFFSITE_OT_fill_box,
    OFFSITE_OT_voxelize_mesh,
    OFFSITE_OT_load_sample_pavilion,
    OFFSITE_OT_clear_build,
    OFFSITE_OT_modal_builder,
    OFFSITE_OT_copy_command,
    OFFSITE_OT_export_mcpack,
)
