"""Bedrock .mcstructure (format_version=1) builder, coordinate transformer, 64x64x64 tiler, and BlockEntity serializer."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Iterable

from .nbt_le import (
    TAG_COMPOUND,
    TAG_INT,
    TAG_LIST,
    TagCompound,
    TagInt,
    TagList,
    TagString,
    canonical_tag_key,
    clone_nbt_compound,
    dumps_nbt_le,
)

# Packed Bedrock 1.21.0.0 block serialization version: (1 << 24) | (21 << 16) | (0 << 8) | 0
BLOCK_SERIALIZATION_VERSION = 18153472

OVERWORLD_MIN_Y = -64
OVERWORLD_MAX_Y = 319


@dataclass(frozen=True)
class PlacedVoxel:
    """Single placed block in Blender integer grid space, with optional lossless Bedrock BlockEntity NBT."""

    bx: int
    by: int
    bz: int
    block_id: str
    states: TagCompound
    waterlogged: bool = False
    block_entity: TagCompound | None = None


@dataclass(frozen=True)
class StructureTile:
    """One serialized .mcstructure tile positioned in Minecraft world space."""

    tx: int
    ty: int
    tz: int
    structure_rel_path: str
    structure_id: str
    world_pos: tuple[int, int, int]
    size: tuple[int, int, int]
    block_count: int
    block_entity_count: int
    nbt_bytes: bytes


@dataclass(frozen=True)
class TiledBuild:
    """Complete compiled build ready for Behavior Pack packaging."""

    namespace: str
    build_slug: str
    target_mc: tuple[int, int, int]
    anchor_mode: str
    empty_space_mode: str
    world_min: tuple[int, int, int]
    world_max: tuple[int, int, int]
    total_size: tuple[int, int, int]
    total_blocks: int
    total_block_entities: int
    tiles: list[StructureTile]


def blender_to_mc_offset(bx: int, by: int, bz: int) -> tuple[int, int, int]:
    """Proper right-handed rotation (det=+1): Blender (+X East, +Y North, +Z Up) -> MC (+X East, +Y Up, +Z South)."""
    return (int(bx), int(bz), -int(by))


def flat_mcstructure_index(x: int, y: int, z: int, size_y: int, size_z: int) -> int:
    """Map 3D tile-local (x, y, z) to Bedrock .mcstructure 1D ZYX-stride index."""
    return (size_z * size_y * x) + (size_z * y) + z


def _make_palette_entry(
    block_id: str,
    states: TagCompound,
    block_version: int = BLOCK_SERIALIZATION_VERSION,
) -> TagCompound:
    return TagCompound(
        {
            "name": TagString(block_id),
            "states": states,
            "version": TagInt(block_version),
        }
    )


def _prepare_block_entity_for_world_pos(
    be: TagCompound,
    wx: int,
    wy: int,
    wz: int,
    all_world_blocks: dict[tuple[int, int, int], PlacedVoxel],
) -> TagCompound:
    """Clone BlockEntity NBT, update x/y/z to (wx, wy, wz), and fix Double Chest pairx/pairz if moved."""
    cloned = clone_nbt_compound(be)
    old_x = int(cloned["x"].value) if "x" in cloned else wx
    old_z = int(cloned["z"].value) if "z" in cloned else wz
    dx = wx - old_x
    dz = wz - old_z

    cloned["x"] = TagInt(wx)
    cloned["y"] = TagInt(wy)
    cloned["z"] = TagInt(wz)

    if "pairx" in cloned and "pairz" in cloned:
        new_px = int(cloned["pairx"].value) + dx
        new_pz = int(cloned["pairz"].value) + dz
        partner = all_world_blocks.get((new_px, wy, new_pz))
        if partner is not None and "chest" in partner.block_id:
            cloned["pairx"] = TagInt(new_px)
            cloned["pairz"] = TagInt(new_pz)
        else:
            cloned.value.pop("pairx", None)
            cloned.value.pop("pairz", None)
            cloned.value.pop("pairlead", None)
    return cloned


def _serialize_tile(
    tile_voxels: list[tuple[int, int, int, PlacedVoxel]],
    tile_size: tuple[int, int, int],
    world_origin: tuple[int, int, int],
    empty_space_mode: str,
    block_version: int,
    replace_bounds: tuple[tuple[int, int, int], tuple[int, int, int]] | None,
    all_world_blocks: dict[tuple[int, int, int], PlacedVoxel],
) -> tuple[bytes, int]:
    tsx, tsy, tsz = tile_size
    flat_len = tsx * tsy * tsz
    wox, woy, woz = world_origin

    palette: list[TagCompound] = []
    palette_lookup: dict[tuple[str, object], int] = {}

    def get_palette_index(block_id: str, states: TagCompound) -> int:
        key = (block_id, canonical_tag_key(states))
        idx = palette_lookup.get(key)
        if idx is None:
            idx = len(palette)
            palette.append(_make_palette_entry(block_id, states, block_version))
            palette_lookup[key] = idx
        return idx

    if empty_space_mode == "CARVE_AIR":
        air_idx = get_palette_index("minecraft:air", TagCompound({}))
        layer0 = [air_idx] * flat_len
    elif empty_space_mode == "KEEP_TERRAIN":
        layer0 = [-1] * flat_len
    else:
        raise ValueError(f"Unsupported empty_space_mode: {empty_space_mode!r}")

    # For imported-region replacement: empty cells INSIDE replace_bounds become minecraft:air
    # so blocks deleted in Blender cleanly replace & erase old blocks on the Realm,
    # while empty cells OUTSIDE replace_bounds stay Structure Void (-1).
    if replace_bounds is not None and empty_space_mode == "KEEP_TERRAIN":
        (rx0, ry0, rz0), (rx1, ry1, rz1) = replace_bounds
        ov_x0 = max(0, rx0 - wox)
        ov_x1 = min(tsx - 1, rx1 - wox)
        ov_y0 = max(0, ry0 - woy)
        ov_y1 = min(tsy - 1, ry1 - woy)
        ov_z0 = max(0, rz0 - woz)
        ov_z1 = min(tsz - 1, rz1 - woz)
        if ov_x0 <= ov_x1 and ov_y0 <= ov_y1 and ov_z0 <= ov_z1:
            air_idx = get_palette_index("minecraft:air", TagCompound({}))
            for ix in range(ov_x0, ov_x1 + 1):
                for iy in range(ov_y0, ov_y1 + 1):
                    base_idx = (tsz * tsy * ix) + (tsz * iy)
                    for iz in range(ov_z0, ov_z1 + 1):
                        layer0[base_idx + iz] = air_idx

    layer1 = [-1] * flat_len
    water_idx: int | None = None
    block_pos_data = TagCompound({})
    be_count = 0

    for ix, iy, iz, voxel in tile_voxels:
        flat_idx = flat_mcstructure_index(ix, iy, iz, tsy, tsz)
        layer0[flat_idx] = get_palette_index(voxel.block_id, voxel.states)
        if voxel.waterlogged:
            if water_idx is None:
                water_idx = get_palette_index(
                    "minecraft:water",
                    TagCompound({"liquid_depth": TagInt(0)}),
                )
            layer1[flat_idx] = water_idx
        if voxel.block_entity is not None:
            be_out = _prepare_block_entity_for_world_pos(
                voxel.block_entity,
                wox + ix,
                woy + iy,
                woz + iz,
                all_world_blocks,
            )
            block_pos_data[str(flat_idx)] = TagCompound({"block_entity_data": be_out})
            be_count += 1

    root = TagCompound(
        {
            "format_version": TagInt(1),
            "size": TagList(TAG_INT, [TagInt(tsx), TagInt(tsy), TagInt(tsz)]),
            "structure": TagCompound(
                {
                    "block_indices": TagList(
                        TAG_LIST,
                        [
                            TagList(TAG_INT, layer0),
                            TagList(TAG_INT, layer1),
                        ],
                    ),
                    "entities": TagList(TAG_COMPOUND, []),
                    "palette": TagCompound(
                        {
                            "default": TagCompound(
                                {
                                    "block_palette": TagList(TAG_COMPOUND, palette),
                                    "block_position_data": block_pos_data,
                                }
                            )
                        }
                    ),
                }
            ),
            "structure_world_origin": TagList(
                TAG_INT,
                [TagInt(wox), TagInt(woy), TagInt(woz)],
            ),
        }
    )
    return dumps_nbt_le(root, root_name=""), be_count


def _tile_overlaps_bounds(
    wox: int,
    woy: int,
    woz: int,
    tsx: int,
    tsy: int,
    tsz: int,
    bounds: tuple[tuple[int, int, int], tuple[int, int, int]] | None,
) -> bool:
    if bounds is None:
        return False
    (rx0, ry0, rz0), (rx1, ry1, rz1) = bounds
    return not (
        wox + tsx - 1 < rx0
        or wox > rx1
        or woy + tsy - 1 < ry0
        or woy > ry1
        or woz + tsz - 1 < rz0
        or woz > rz1
    )


def compile_tiled_structures(
    voxels: Iterable[PlacedVoxel],
    target_mc: tuple[int, int, int] = (0, 64, 0),
    anchor_mode: str = "ORIGIN",
    empty_space_mode: str = "KEEP_TERRAIN",
    namespace: str = "offsite",
    build_slug: str = "build",
    tile_size: tuple[int, int, int] = (64, 64, 64),
    validate_overworld_height: bool = True,
    block_version: int = BLOCK_SERIALIZATION_VERSION,
    replace_bounds: tuple[tuple[int, int, int], tuple[int, int, int]] | None = None,
) -> TiledBuild:
    """Compile Blender voxels into coordinate-anchored 64x64x64 Bedrock .mcstructure tiles."""
    deduped: dict[tuple[int, int, int], PlacedVoxel] = {}
    for v in voxels:
        rx, ry, rz = blender_to_mc_offset(v.bx, v.by, v.bz)
        deduped[(rx, ry, rz)] = v

    if not deduped and replace_bounds is None:
        raise ValueError("Cannot export an empty build: place at least one block first.")

    max_tx, max_ty, max_tz = int(tile_size[0]), int(tile_size[1]), int(tile_size[2])
    if max_tx < 1 or max_tx > 64 or max_tz < 1 or max_tz > 64 or max_ty < 1 or max_ty > 384:
        raise ValueError(
            f"Invalid tile_size {tile_size}: Bedrock structure tiles must fit within (1..64, 1..384, 1..64)."
        )

    tx_target, ty_target, tz_target = int(target_mc[0]), int(target_mc[1]), int(target_mc[2])

    # Resolve world coordinates for every placed voxel
    all_world_blocks: dict[tuple[int, int, int], PlacedVoxel] = {}
    if deduped:
        coords = list(deduped.keys())
        min_rx = min(c[0] for c in coords)
        min_ry = min(c[1] for c in coords)
        min_rz = min(c[2] for c in coords)
        if anchor_mode == "ORIGIN":
            shift = (tx_target, ty_target, tz_target)
        elif anchor_mode == "BOUNDS_MIN":
            shift = (tx_target - min_rx, ty_target - min_ry, tz_target - min_rz)
        else:
            raise ValueError(f"Unsupported anchor_mode: {anchor_mode!r}")
        for (rx, ry, rz), voxel in deduped.items():
            all_world_blocks[(rx + shift[0], ry + shift[1], rz + shift[2])] = voxel

    # World bounding box = union(all_world_blocks, replace_bounds)
    xs = [p[0] for p in all_world_blocks]
    ys = [p[1] for p in all_world_blocks]
    zs = [p[2] for p in all_world_blocks]
    if replace_bounds is not None:
        (rx0, ry0, rz0), (rx1, ry1, rz1) = replace_bounds
        xs.extend((rx0, rx1))
        ys.extend((ry0, ry1))
        zs.extend((rz0, rz1))

    world_min = (min(xs), min(ys), min(zs))
    world_max = (max(xs), max(ys), max(zs))
    size_x = world_max[0] - world_min[0] + 1
    size_y = world_max[1] - world_min[1] + 1
    size_z = world_max[2] - world_min[2] + 1

    if validate_overworld_height:
        if world_min[1] < OVERWORLD_MIN_Y or world_max[1] > OVERWORLD_MAX_Y:
            raise ValueError(
                f"Target Y span [{world_min[1]}, {world_max[1]}] exceeds Bedrock Overworld build limits "
                f"[{OVERWORLD_MIN_Y}, {OVERWORLD_MAX_Y}]. Adjust Target Y or disable Overworld Height Guard."
            )

    num_tx = math.ceil(size_x / max_tx)
    num_ty = math.ceil(size_y / max_ty)
    num_tz = math.ceil(size_z / max_tz)

    buckets: dict[tuple[int, int, int], list[tuple[int, int, int, PlacedVoxel]]] = {}
    for (wx, wy, wz), voxel in all_world_blocks.items():
        lx = wx - world_min[0]
        ly = wy - world_min[1]
        lz = wz - world_min[2]
        tx = lx // max_tx
        ty = ly // max_ty
        tz = lz // max_tz
        ix = lx - tx * max_tx
        iy = ly - ty * max_ty
        iz = lz - tz * max_tz
        buckets.setdefault((tx, ty, tz), []).append((ix, iy, iz, voxel))

    tiles: list[StructureTile] = []
    total_be = 0
    for tx in range(num_tx):
        for tz in range(num_tz):
            for ty in range(num_ty):
                ox = tx * max_tx
                oy = ty * max_ty
                oz = tz * max_tz
                tsx = min(max_tx, size_x - ox)
                tsy = min(max_ty, size_y - oy)
                tsz = min(max_tz, size_z - oz)
                tile_world_pos = (world_min[0] + ox, world_min[1] + oy, world_min[2] + oz)

                tile_voxels = buckets.get((tx, ty, tz), [])
                must_keep = (
                    bool(tile_voxels)
                    or empty_space_mode == "CARVE_AIR"
                    or _tile_overlaps_bounds(tile_world_pos[0], tile_world_pos[1], tile_world_pos[2], tsx, tsy, tsz, replace_bounds)
                )
                if not must_keep:
                    continue

                nbt_bytes, tile_be_count = _serialize_tile(
                    tile_voxels=tile_voxels,
                    tile_size=(tsx, tsy, tsz),
                    world_origin=tile_world_pos,
                    empty_space_mode=empty_space_mode,
                    block_version=block_version,
                    replace_bounds=replace_bounds,
                    all_world_blocks=all_world_blocks,
                )
                total_be += tile_be_count
                tile_name = f"{build_slug}_{tx}_{ty}_{tz}"
                rel_path = f"structures/{namespace}/{tile_name}.mcstructure"
                structure_id = f"{namespace}:{tile_name}"
                tiles.append(
                    StructureTile(
                        tx=tx,
                        ty=ty,
                        tz=tz,
                        structure_rel_path=rel_path,
                        structure_id=structure_id,
                        world_pos=tile_world_pos,
                        size=(tsx, tsy, tsz),
                        block_count=len(tile_voxels),
                        block_entity_count=tile_be_count,
                        nbt_bytes=nbt_bytes,
                    )
                )

    return TiledBuild(
        namespace=namespace,
        build_slug=build_slug,
        target_mc=(tx_target, ty_target, tz_target),
        anchor_mode=anchor_mode,
        empty_space_mode=empty_space_mode,
        world_min=world_min,
        world_max=world_max,
        total_size=(size_x, size_y, size_z),
        total_blocks=len(all_world_blocks),
        total_block_entities=total_be,
        tiles=tiles,
    )
