"""Bedrock .mcstructure (format_version=1) builder, coordinate transformer, and 64x64x64 tiler."""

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
    dumps_nbt_le,
)

# Packed Bedrock 1.21.0.0 block serialization version: (1 << 24) | (21 << 16) | (0 << 8) | 0
BLOCK_SERIALIZATION_VERSION = 18153472

OVERWORLD_MIN_Y = -64
OVERWORLD_MAX_Y = 319


@dataclass(frozen=True)
class PlacedVoxel:
    """Single placed block in Blender integer grid space."""

    bx: int
    by: int
    bz: int
    block_id: str
    states: TagCompound
    waterlogged: bool = False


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


def _serialize_tile(
    tile_voxels: list[tuple[int, int, int, PlacedVoxel]],
    tile_size: tuple[int, int, int],
    world_origin: tuple[int, int, int],
    empty_space_mode: str,
    block_version: int,
) -> bytes:
    tsx, tsy, tsz = tile_size
    flat_len = tsx * tsy * tsz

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

    layer1 = [-1] * flat_len
    water_idx: int | None = None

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
                                    "block_position_data": TagCompound({}),
                                }
                            )
                        }
                    ),
                }
            ),
            "structure_world_origin": TagList(
                TAG_INT,
                [TagInt(world_origin[0]), TagInt(world_origin[1]), TagInt(world_origin[2])],
            ),
        }
    )
    return dumps_nbt_le(root, root_name="")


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
) -> TiledBuild:
    """Compile Blender voxels into coordinate-anchored 64x64x64 Bedrock .mcstructure tiles."""
    deduped: dict[tuple[int, int, int], PlacedVoxel] = {}
    for v in voxels:
        rx, ry, rz = blender_to_mc_offset(v.bx, v.by, v.bz)
        deduped[(rx, ry, rz)] = v

    if not deduped:
        raise ValueError("Cannot export an empty build: place at least one block first.")

    max_tx, max_ty, max_tz = int(tile_size[0]), int(tile_size[1]), int(tile_size[2])
    if max_tx < 1 or max_tx > 64 or max_tz < 1 or max_tz > 64 or max_ty < 1 or max_ty > 384:
        raise ValueError(
            f"Invalid tile_size {tile_size}: Bedrock structure tiles must fit within (1..64, 1..384, 1..64)."
        )

    coords = list(deduped.keys())
    min_rx = min(c[0] for c in coords)
    min_ry = min(c[1] for c in coords)
    min_rz = min(c[2] for c in coords)
    max_rx = max(c[0] for c in coords)
    max_ry = max(c[1] for c in coords)
    max_rz = max(c[2] for c in coords)

    size_x = max_rx - min_rx + 1
    size_y = max_ry - min_ry + 1
    size_z = max_rz - min_rz + 1

    tx_target, ty_target, tz_target = int(target_mc[0]), int(target_mc[1]), int(target_mc[2])
    if anchor_mode == "ORIGIN":
        world_min = (tx_target + min_rx, ty_target + min_ry, tz_target + min_rz)
    elif anchor_mode == "BOUNDS_MIN":
        world_min = (tx_target, ty_target, tz_target)
    else:
        raise ValueError(f"Unsupported anchor_mode: {anchor_mode!r}")

    world_max = (
        world_min[0] + size_x - 1,
        world_min[1] + size_y - 1,
        world_min[2] + size_z - 1,
    )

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
    for (rx, ry, rz), voxel in deduped.items():
        lx = rx - min_rx
        ly = ry - min_ry
        lz = rz - min_rz
        tx = lx // max_tx
        ty = ly // max_ty
        tz = lz // max_tz
        ix = lx - tx * max_tx
        iy = ly - ty * max_ty
        iz = lz - tz * max_tz
        buckets.setdefault((tx, ty, tz), []).append((ix, iy, iz, voxel))

    tiles: list[StructureTile] = []
    for tx in range(num_tx):
        for tz in range(num_tz):
            for ty in range(num_ty):
                tile_voxels = buckets.get((tx, ty, tz), [])
                if not tile_voxels and empty_space_mode == "KEEP_TERRAIN":
                    continue
                ox = tx * max_tx
                oy = ty * max_ty
                oz = tz * max_tz
                tsx = min(max_tx, size_x - ox)
                tsy = min(max_ty, size_y - oy)
                tsz = min(max_tz, size_z - oz)
                tile_world_pos = (world_min[0] + ox, world_min[1] + oy, world_min[2] + oz)
                nbt_bytes = _serialize_tile(
                    tile_voxels=tile_voxels,
                    tile_size=(tsx, tsy, tsz),
                    world_origin=tile_world_pos,
                    empty_space_mode=empty_space_mode,
                    block_version=block_version,
                )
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
        total_blocks=len(deduped),
        tiles=tiles,
    )
