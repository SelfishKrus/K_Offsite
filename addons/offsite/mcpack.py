"""Minecraft Bedrock & Realms Behavior Pack (.mcpack) generator with chunk-safe tickingarea staging."""

from __future__ import annotations

import json
import re
import struct
import uuid
import zipfile
import zlib
from collections import defaultdict
from pathlib import Path

from .mcstructure import StructureTile, TiledBuild

_OFFSITE_UUID_NAMESPACE = uuid.UUID("8f6e5c3e-4450-4a8e-9b7a-0f517e0ff517")

ANIMATION_MODES: list[tuple[str, str, str]] = [
    ("none", "Instant (None)", "Place blocks immediately with no animation"),
    ("layer_by_layer", "Layer by Layer", "Animate placement bottom-to-top"),
    ("block_by_block", "Block by Block", "Animate placement one block at a time"),
]


def sanitize_slug(text: str, fallback: str = "build") -> str:
    """Convert a human-readable build name into a Bedrock-safe lowercase slug."""
    cleaned = re.sub(r"[^a-z0-9_]+", "_", text.strip().lower())
    cleaned = re.sub(r"_+", "_", cleaned).strip("_")
    if not cleaned:
        return fallback
    if cleaned[0].isdigit():
        cleaned = f"b_{cleaned}"
    return cleaned[:40]


def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", crc)


def generate_pack_icon_png(size: int = 64) -> bytes:
    """Generate a crisp 64x64 RGBA PNG blueprint-cube icon using only Python stdlib."""
    rows = bytearray()
    cx = size * 0.5
    cy = size * 0.5
    radius = size * 0.34

    for y in range(size):
        rows.append(0)  # Filter type 0 (None)
        for x in range(size):
            # Subtle blueprint grid background
            is_border = x < 3 or y < 3 or x >= size - 3 or y >= size - 3
            is_grid = (x % 8 == 0) or (y % 8 == 0)
            if is_border:
                r, g, b, a = 32, 74, 114, 255
            elif is_grid:
                r, g, b, a = 28, 56, 86, 255
            else:
                r, g, b, a = 20, 42, 68, 255

            # Isometric architectural cube in the center
            dx = (x - cx) / radius
            dy = (y - cy) / radius
            # Top diamond: |dx| <= 1, -1.0 <= dy <= 0.0, |dx| + 2*|dy + 0.5| <= 1
            in_top = abs(dx) + 2.0 * abs(dy + 0.5) <= 1.0
            # Left face: -1 <= dx <= 0, 0.5*dx <= dy <= 0.5*dx + 1.0
            in_left = (-1.0 <= dx <= 0.0) and (0.5 * dx <= dy <= 0.5 * dx + 1.0)
            # Right face: 0 <= dx <= 1, -0.5*dx <= dy <= -0.5*dx + 1.0
            in_right = (0.0 <= dx <= 1.0) and (-0.5 * dx <= dy <= -0.5 * dx + 1.0)

            if in_top:
                r, g, b, a = 122, 214, 152, 255
            elif in_left:
                r, g, b, a = 216, 174, 114, 255
            elif in_right:
                r, g, b, a = 164, 122, 74, 255

            rows.extend((r, g, b, a))

    ihdr = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    idat = zlib.compress(bytes(rows), level=9)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", idat)
        + _png_chunk(b"IEND", b"")
    )


def _tellraw_line(message: str) -> str:
    payload = json.dumps({"rawtext": [{"text": message}]}, ensure_ascii=False)
    return f"tellraw @a {payload}"


def _structure_load_cmd(
    tile: StructureTile,
    animation_mode: str,
    animation_seconds: float,
    waterlogged: bool,
) -> str:
    wx, wy, wz = tile.world_pos
    wl = "true" if waterlogged else "false"
    if animation_mode == "none":
        return f"structure load {tile.structure_id} {wx} {wy} {wz} 0_degrees none false true {wl}"
    sec_str = f"{max(0.0, float(animation_seconds)):.2f}"
    return (
        f"structure load {tile.structure_id} {wx} {wy} {wz} "
        f"0_degrees none {animation_mode} {sec_str} false true {wl}"
    )


def _column_tickingarea_cmd(tiles_in_column: list[StructureTile], area_name: str = "offsite_ta") -> str:
    x1 = min(t.world_pos[0] for t in tiles_in_column)
    z1 = min(t.world_pos[2] for t in tiles_in_column)
    x2 = max(t.world_pos[0] + t.size[0] - 1 for t in tiles_in_column)
    z2 = max(t.world_pos[2] + t.size[2] - 1 for t in tiles_in_column)
    return f"tickingarea add {x1} 0 {z1} {x2} 0 {z2} {area_name} true"


def build_behavior_pack_files(
    tiled_build: TiledBuild,
    pack_name: str,
    build_slug: str | None = None,
    pack_version: tuple[int, int, int] = (1, 0, 0),
    animation_mode: str = "none",
    animation_seconds: float = 0.0,
    waterlogged: bool = True,
    deterministic_uuid: bool = True,
    min_engine_version: tuple[int, int, int] = (1, 21, 0),
) -> dict[str, bytes]:
    """Assemble all Behavior Pack files (manifest, icon, tick state machine, functions, structures)."""
    if animation_mode not in ("none", "layer_by_layer", "block_by_block"):
        raise ValueError(f"Unsupported animation_mode: {animation_mode!r}")

    ns = sanitize_slug(tiled_build.namespace, fallback="offsite")
    slug = sanitize_slug(build_slug or tiled_build.build_slug, fallback="build")
    ver = [int(pack_version[0]), int(pack_version[1]), int(pack_version[2])]
    min_ver = [int(min_engine_version[0]), int(min_engine_version[1]), int(min_engine_version[2])]

    if deterministic_uuid:
        header_uuid = str(uuid.uuid5(_OFFSITE_UUID_NAMESPACE, f"{ns}:{slug}:header"))
        module_uuid = str(uuid.uuid5(_OFFSITE_UUID_NAMESPACE, f"{ns}:{slug}:data"))
    else:
        header_uuid = str(uuid.uuid4())
        module_uuid = str(uuid.uuid4())

    tx, ty, tz = tiled_build.target_mc
    manifest = {
        "format_version": 2,
        "header": {
            "name": pack_name.strip() or f"Offsite - {slug}",
            "description": (
                f"Offsite prefabrication pack for '{pack_name}'. "
                f"Run /function {ns}/{slug}/deploy to place {tiled_build.total_blocks} blocks at ({tx}, {ty}, {tz})."
            ),
            "uuid": header_uuid,
            "version": ver,
            "min_engine_version": min_ver,
        },
        "modules": [
            {
                "description": "Offsite structures and Realm chunk-safe deployment functions",
                "type": "data",
                "uuid": module_uuid,
                "version": ver,
            }
        ],
    }

    # Group tiles by horizontal (tx, tz) column so each tickingarea stays <= 25 chunks (64x64 blocks)
    columns_map: dict[tuple[int, int], list[StructureTile]] = defaultdict(list)
    for tile in tiled_build.tiles:
        columns_map[(tile.tx, tile.tz)].append(tile)

    ordered_columns: list[list[StructureTile]] = []
    for col_key in sorted(columns_map.keys()):
        col_tiles = sorted(columns_map[col_key], key=lambda t: t.ty)
        ordered_columns.append(col_tiles)

    num_batches = len(ordered_columns)
    files: dict[str, bytes] = {}
    files["manifest.json"] = (json.dumps(manifest, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    files["pack_icon.png"] = generate_pack_icon_png(64)

    # Structure files
    for tile in tiled_build.tiles:
        files[tile.structure_rel_path] = tile.nbt_bytes

    # tick.json (runs offsite/tick every server tick)
    files["functions/tick.json"] = (
        json.dumps({"values": [f"{ns}/tick"]}, indent=2) + "\n"
    ).encode("utf-8")

    # Scoreboard keys (compact, valid Bedrock fake-player names)
    active_key = f"#{slug}_active"
    wait_key = f"#{slug}_wait"
    batch_key = f"#{slug}_batch"
    obj_name = "offsite_state"

    # Global tick dispatcher
    tick_lines = [
        "# Offsite Realm chunk-safe deployment tick loop (auto-generated)",
        f"execute if score {active_key} {obj_name} matches 1 if score {wait_key} {obj_name} matches 1.. run scoreboard players remove {wait_key} {obj_name} 1",
    ]
    for batch_idx in range(num_batches):
        tick_lines.append(
            f"execute if score {active_key} {obj_name} matches 1 if score {wait_key} {obj_name} matches 0 "
            f"if score {batch_key} {obj_name} matches {batch_idx} run function {ns}/{slug}/batch_{batch_idx}"
        )
    files[f"functions/{ns}/tick.mcfunction"] = ("\n".join(tick_lines) + "\n").encode("utf-8")

    # Status helper function
    status_lines = [
        _tellraw_line(
            f"[Offsite] Pack '{pack_name}' ready: {tiled_build.total_blocks} blocks "
            f"({len(tiled_build.tiles)} tile(s), {num_batches} column batch(es)) targeting ({tx}, {ty}, {tz}). "
            f"Run /function {ns}/{slug}/deploy"
        )
    ]
    files[f"functions/{ns}/status.mcfunction"] = ("\n".join(status_lines) + "\n").encode("utf-8")

    # Deploy entry function (starts tickingarea warm-up for batch 0)
    deploy_lines = [
        f"# Deploy '{pack_name}' safely across unloaded Realm chunks",
        f"scoreboard objectives add {obj_name} dummy",
        "tickingarea remove offsite_ta",
        _column_tickingarea_cmd(ordered_columns[0], "offsite_ta"),
        f"scoreboard players set {batch_key} {obj_name} 0",
        f"scoreboard players set {wait_key} {obj_name} 20",
        f"scoreboard players set {active_key} {obj_name} 1",
        _tellraw_line(
            f"[Offsite] Preparing Realm chunks for '{pack_name}' "
            f"({tiled_build.total_blocks} blocks, {num_batches} batch(es)) at ({tx}, {ty}, {tz})..."
        ),
    ]
    files[f"functions/{ns}/{slug}/deploy.mcfunction"] = ("\n".join(deploy_lines) + "\n").encode("utf-8")

    # Per-column batch functions
    for batch_idx, col_tiles in enumerate(ordered_columns):
        batch_lines = [f"# Offsite batch {batch_idx + 1}/{num_batches}"]
        for tile in col_tiles:
            batch_lines.append(
                _structure_load_cmd(tile, animation_mode, animation_seconds, waterlogged)
            )
        batch_lines.append("tickingarea remove offsite_ta")

        if batch_idx + 1 < num_batches:
            next_col = ordered_columns[batch_idx + 1]
            batch_lines.append(_column_tickingarea_cmd(next_col, "offsite_ta"))
            batch_lines.append(f"scoreboard players set {batch_key} {obj_name} {batch_idx + 1}")
            batch_lines.append(f"scoreboard players set {wait_key} {obj_name} 15")
            batch_lines.append(
                _tellraw_line(
                    f"[Offsite] Placed batch {batch_idx + 1}/{num_batches}; warming next chunk column..."
                )
            )
        else:
            batch_lines.append(f"scoreboard players set {active_key} {obj_name} 0")
            batch_lines.append(f"scoreboard players set {wait_key} {obj_name} -1")
            batch_lines.append(
                _tellraw_line(
                    f"[Offsite] Completed '{pack_name}' ({tiled_build.total_blocks} blocks across "
                    f"{len(tiled_build.tiles)} tile(s)) at ({tx}, {ty}, {tz})!"
                )
            )
        files[f"functions/{ns}/{slug}/batch_{batch_idx}.mcfunction"] = (
            "\n".join(batch_lines) + "\n"
        ).encode("utf-8")

    # Instant placement function (when admin is already standing at target coordinates)
    place_now_lines = [
        f"# Instant placement for '{pack_name}' (requires destination chunks to be loaded)"
    ]
    for col_tiles in ordered_columns:
        for tile in col_tiles:
            place_now_lines.append(
                _structure_load_cmd(tile, animation_mode, animation_seconds, waterlogged)
            )
    place_now_lines.append(
        _tellraw_line(
            f"[Offsite] Placed '{pack_name}' ({tiled_build.total_blocks} blocks) at ({tx}, {ty}, {tz})."
        )
    )
    files[f"functions/{ns}/{slug}/place_now.mcfunction"] = (
        "\n".join(place_now_lines) + "\n"
    ).encode("utf-8")

    # Cancel / cleanup function
    cancel_lines = [
        f"scoreboard players set {active_key} {obj_name} 0",
        f"scoreboard players set {wait_key} {obj_name} -1",
        "tickingarea remove offsite_ta",
        _tellraw_line(f"[Offsite] Cancelled deployment for '{pack_name}' and cleared temporary ticking area."),
    ]
    files[f"functions/{ns}/{slug}/cancel.mcfunction"] = ("\n".join(cancel_lines) + "\n").encode("utf-8")

    return files


def export_mcpack_archive(files_map: dict[str, bytes], mcpack_path: str | Path) -> Path:
    """Write a root-level .mcpack ZIP archive (manifest.json at archive root, forward slashes)."""
    out_path = Path(mcpack_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out_path, mode="w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for rel_path in sorted(files_map.keys()):
            arcname = rel_path.replace("\\", "/").lstrip("/")
            zf.writestr(arcname, files_map[rel_path])
    return out_path


def export_unpacked_bp(files_map: dict[str, bytes], folder_path: str | Path) -> Path:
    """Write the Behavior Pack files into an unpacked directory layout."""
    root = Path(folder_path)
    root.mkdir(parents=True, exist_ok=True)
    for rel_path, content in files_map.items():
        target = root / Path(rel_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
    return root
