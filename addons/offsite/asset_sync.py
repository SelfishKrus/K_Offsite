"""Official Mojang Bedrock texture fetcher, TGA/PNG normalizer, and 64x64 Minecraft icon renderer."""

from __future__ import annotations

import json
import math
import re
import struct
import tempfile
import urllib.error
import urllib.request
import zlib
from pathlib import Path

from .catalog import CATALOG, OFFICIAL_TEXTURE_PATHS, BlockDef, FaceTextures
from .mcpack import sanitize_slug

ASSETS_DIR = Path(__file__).parent / "assets"
TEXTURES_DIR = ASSETS_DIR / "textures"
ICONS_DIR = ASSETS_DIR / "icons"

MOJANG_RP_BASE = "https://raw.githubusercontent.com/Mojang/bedrock-samples/main/resource_pack"


def texture_path_for_key(tex_key: str) -> Path:
    return TEXTURES_DIR / f"{sanitize_slug(tex_key)}.png"


def icon_path_for_block(block_id: str) -> Path:
    return ICONS_DIR / f"{sanitize_slug(block_id)}.png"


def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", crc)


def encode_rgba_png(width: int, height: int, rgba_top_down: bytes | bytearray) -> bytes:
    """Encode top-down RGBA bytes (width * height * 4) into a valid 32-bit RGBA PNG."""
    stride = width * 4
    rows = bytearray()
    for y in range(height):
        rows.append(0)
        start = y * stride
        rows.extend(rgba_top_down[start : start + stride])
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    idat = zlib.compress(bytes(rows), level=9)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", idat)
        + _png_chunk(b"IEND", b"")
    )


def decode_rgba_png(data: bytes) -> tuple[int, int, bytearray]:
    """Decode an uncompressed/standard 8-bit PNG (RGBA, RGB, Gray, Gray+Alpha, or Palette) into top-down RGBA."""
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("Not a PNG file")
    pos = 8
    width = height = bit_depth = color_type = 0
    idat_chunks: list[bytes] = []
    palette: list[tuple[int, int, int]] = []
    trns: bytes = b""

    while pos + 8 <= len(data):
        length, ctype = struct.unpack_from(">I4s", data, pos)
        pos += 8
        cdata = data[pos : pos + length]
        pos += length + 4  # skip CRC
        if ctype == b"IHDR":
            width, height, bit_depth, color_type, _comp, _filt, interlace = struct.unpack(">IIBBBBB", cdata)
            if bit_depth not in (1, 2, 4, 8) or interlace != 0:
                raise ValueError(f"Unsupported PNG bit_depth={bit_depth} interlace={interlace}")
        elif ctype == b"PLTE":
            palette = [(cdata[i], cdata[i + 1], cdata[i + 2]) for i in range(0, len(cdata), 3)]
        elif ctype == b"tRNS":
            trns = cdata
        elif ctype == b"IDAT":
            idat_chunks.append(cdata)
        elif ctype == b"IEND":
            break

    raw = zlib.decompress(b"".join(idat_chunks))
    channels_map = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}
    channels = channels_map[color_type]
    bits_per_pixel = channels * bit_depth
    bpp = max(1, (bits_per_pixel + 7) // 8)
    stride = (width * bits_per_pixel + 7) // 8
    recon = bytearray(height * stride)

    def paeth(a: int, b: int, c: int) -> int:
        p = a + b - c
        pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
        if pa <= pb and pa <= pc:
            return a
        return b if pb <= pc else c

    in_pos = 0
    for y in range(height):
        filt = raw[in_pos]
        in_pos += 1
        row_off = y * stride
        prev_off = (y - 1) * stride
        for x in range(stride):
            val = raw[in_pos]
            in_pos += 1
            left = recon[row_off + x - bpp] if x >= bpp else 0
            up = recon[prev_off + x] if y > 0 else 0
            up_left = recon[prev_off + x - bpp] if (y > 0 and x >= bpp) else 0
            if filt == 0:
                out_v = val
            elif filt == 1:
                out_v = (val + left) & 0xFF
            elif filt == 2:
                out_v = (val + up) & 0xFF
            elif filt == 3:
                out_v = (val + ((left + up) >> 1)) & 0xFF
            elif filt == 4:
                out_v = (val + paeth(left, up, up_left)) & 0xFF
            else:
                raise ValueError(f"Unknown PNG filter {filt}")
            recon[row_off + x] = out_v

    rgba = bytearray(width * height * 4)
    if bit_depth < 8:
        mask = (1 << bit_depth) - 1
        px_per_byte = 8 // bit_depth
        for y in range(height):
            row_off = y * stride
            for x in range(width):
                byte_val = recon[row_off + (x // px_per_byte)]
                shift = 8 - bit_depth * ((x % px_per_byte) + 1)
                sample = (byte_val >> shift) & mask
                di = (y * width + x) * 4
                if color_type == 3:
                    r, g, b = palette[sample]
                    a = trns[sample] if sample < len(trns) else 255
                    rgba[di : di + 4] = bytes((r, g, b, a))
                else:
                    v = int(round((sample * 255) / mask))
                    rgba[di : di + 4] = bytes((v, v, v, 255))
        return width, height, rgba

    if color_type == 6:
        rgba[:] = recon
    elif color_type == 2:
        for i in range(width * height):
            rgba[i * 4] = recon[i * 3]
            rgba[i * 4 + 1] = recon[i * 3 + 1]
            rgba[i * 4 + 2] = recon[i * 3 + 2]
            rgba[i * 4 + 3] = 255
    elif color_type == 3:
        for i in range(width * height):
            pidx = recon[i]
            r, g, b = palette[pidx]
            a = trns[pidx] if pidx < len(trns) else 255
            rgba[i * 4 : i * 4 + 4] = bytes((r, g, b, a))
    elif color_type == 0:
        for i in range(width * height):
            v = recon[i]
            rgba[i * 4 : i * 4 + 4] = bytes((v, v, v, 255))
    elif color_type == 4:
        for i in range(width * height):
            v = recon[i * 2]
            a = recon[i * 2 + 1]
            rgba[i * 4 : i * 4 + 4] = bytes((v, v, v, a))
    return width, height, rgba


def decode_rgba_tga(data: bytes) -> tuple[int, int, bytearray]:
    """Decode uncompressed or RLE 24/32-bit TGA (used by some Mojang Bedrock textures) into top-down RGBA."""
    id_len = data[0]
    color_map_type = data[1]
    image_type = data[2]
    width, height, bpp, desc = struct.unpack_from("<HHBB", data, 12)
    if color_map_type != 0 or image_type not in (2, 10) or bpp not in (24, 32):
        raise ValueError(f"Unsupported TGA format type={image_type} bpp={bpp}")

    bytes_pp = bpp // 8
    pos = 18 + id_len
    total_px = width * height
    pixels = bytearray(total_px * 4)

    def read_bgra_at(offset: int) -> tuple[int, int, int, int]:
        b = data[offset]
        g = data[offset + 1]
        r = data[offset + 2]
        a = data[offset + 3] if bytes_pp == 4 else 255
        return r, g, b, a

    idx = 0
    if image_type == 2:
        while idx < total_px:
            r, g, b, a = read_bgra_at(pos)
            pos += bytes_pp
            pixels[idx * 4 : idx * 4 + 4] = bytes((r, g, b, a))
            idx += 1
    else:  # RLE truecolor
        while idx < total_px:
            header = data[pos]
            pos += 1
            count = (header & 0x7F) + 1
            if header & 0x80:
                r, g, b, a = read_bgra_at(pos)
                pos += bytes_pp
                px = bytes((r, g, b, a))
                for _ in range(count):
                    pixels[idx * 4 : idx * 4 + 4] = px
                    idx += 1
            else:
                for _ in range(count):
                    r, g, b, a = read_bgra_at(pos)
                    pos += bytes_pp
                    pixels[idx * 4 : idx * 4 + 4] = bytes((r, g, b, a))
                    idx += 1

    # Bit 5 of descriptor: 0 = bottom-left origin (flip vertically), 1 = top-left origin
    top_origin = bool(desc & 0x20)
    if not top_origin:
        stride = width * 4
        flipped = bytearray(total_px * 4)
        for y in range(height):
            src_y = height - 1 - y
            flipped[y * stride : (y + 1) * stride] = pixels[src_y * stride : (src_y + 1) * stride]
        pixels = flipped

    return width, height, pixels


def _normalize_to_square_rgba(raw_bytes: bytes, ext: str) -> tuple[int, int, bytearray]:
    """Decode PNG/TGA (falling back to bpy.data.images if needed) and crop animated vertical strips to Frame 0."""
    try:
        if ext == ".tga":
            w, h, rgba = decode_rgba_tga(raw_bytes)
        else:
            w, h, rgba = decode_rgba_png(raw_bytes)
    except Exception:
        import bpy

        with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as tf:
            tf.write(raw_bytes)
            tmp_path = Path(tf.name)
        try:
            img = bpy.data.images.load(str(tmp_path))
            w, h = int(img.size[0]), int(img.size[1])
            px = list(img.pixels)
            bpy.data.images.remove(img)
            rgba = bytearray(w * h * 4)
            # bpy pixels are bottom-up float RGBA
            for y in range(h):
                src_y = h - 1 - y
                for x in range(w):
                    si = (src_y * w + x) * 4
                    di = (y * w + x) * 4
                    rgba[di] = max(0, min(255, int(round(px[si] * 255.0))))
                    rgba[di + 1] = max(0, min(255, int(round(px[si + 1] * 255.0))))
                    rgba[di + 2] = max(0, min(255, int(round(px[si + 2] * 255.0))))
                    rgba[di + 3] = max(0, min(255, int(round(px[si + 3] * 255.0))))
        finally:
            tmp_path.unlink(missing_ok=True)

    # Crop Minecraft animated vertical flipbook strips (e.g. sea_lantern 16x80, lantern 16x48) to Frame 0
    if h > w and (h % w == 0):
        rgba = bytearray(rgba[: w * w * 4])
        h = w
    return w, h, rgba


def _download_mojang_texture(rel_path_no_ext: str, timeout: float = 15.0) -> tuple[int, int, bytearray]:
    last_err: Exception | None = None
    for ext in (".png", ".tga"):
        url = f"{MOJANG_RP_BASE}/{rel_path_no_ext}{ext}"
        req = urllib.request.Request(url, headers={"User-Agent": "K_Offsite/0.2"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = resp.read()
            return _normalize_to_square_rgba(data, ext)
        except Exception as exc:
            last_err = exc
    raise RuntimeError(f"Failed to download {rel_path_no_ext} (.png/.tga): {last_err}")


def _upscale_nearest_rgba(
    w: int,
    h: int,
    rgba: bytearray,
    out_size: int = 64,
    margin: int = 0,
) -> bytearray:
    out = bytearray(out_size * out_size * 4)
    inner = out_size - margin * 2
    for py in range(inner):
        sy = min(h - 1, (py * h) // inner)
        for px in range(inner):
            sx = min(w - 1, (px * w) // inner)
            si = (sy * w + sx) * 4
            di = ((py + margin) * out_size + (px + margin)) * 4
            out[di : di + 4] = rgba[si : si + 4]
    return out


def _sample_tex(tex: tuple[int, int, bytearray], u: float, v: float) -> tuple[int, int, int, int]:
    """Nearest-neighbor sample (u in [0,1] left->right, v in [0,1] bottom->top)."""
    w, h, rgba = tex
    tx = max(0, min(w - 1, int(u * w)))
    ty = max(0, min(h - 1, int((1.0 - v) * h)))
    idx = (ty * w + tx) * 4
    return rgba[idx], rgba[idx + 1], rgba[idx + 2], rgba[idx + 3]


def _render_isometric_icon(
    shape: str,
    top_tex: tuple[int, int, bytearray],
    left_tex: tuple[int, int, bytearray],
    right_tex: tuple[int, int, bytearray],
    size: int = 64,
) -> bytearray:
    """Render an authentic 64x64 Minecraft GUI orthographic isometric block icon from official face textures."""
    # Sub-boxes in [0, 1]^3
    if shape == "SLAB":
        boxes = [((0.0, 0.0, 0.0), (1.0, 1.0, 0.5))]
    elif shape == "STAIR":
        boxes = [
            ((0.0, 0.0, 0.0), (1.0, 1.0, 0.5)),
            ((0.0, 0.5, 0.5), (1.0, 1.0, 1.0)),
        ]
    elif shape == "FENCE":
        boxes = [
            ((0.375, 0.375, 0.0), (0.625, 0.625, 1.0)),
            ((0.0, 0.4375, 0.68), (1.0, 0.5625, 0.84)),
            ((0.0, 0.4375, 0.28), (1.0, 0.5625, 0.44)),
        ]
    elif shape == "WALL":
        boxes = [
            ((0.25, 0.25, 0.0), (0.75, 0.75, 1.0)),
            ((0.0, 0.3125, 0.0), (1.0, 0.6875, 0.875)),
        ]
    elif shape == "FENCE_GATE":
        boxes = [
            ((0.0, 0.4375, 0.3125), (0.125, 0.5625, 1.0)),
            ((0.875, 0.4375, 0.3125), (1.0, 0.5625, 1.0)),
            ((0.125, 0.4375, 0.375), (0.875, 0.5625, 0.9375)),
        ]
    elif shape == "TRAPDOOR":
        boxes = [((0.0, 0.0, 0.0), (1.0, 1.0, 0.1875))]
    elif shape == "CHAIN":
        boxes = [((0.40625, 0.40625, 0.0), (0.59375, 0.59375, 1.0))]
    elif shape == "ROD":
        boxes = [
            ((0.25, 0.25, 0.0), (0.75, 0.75, 0.125)),
            ((0.4375, 0.4375, 0.125), (0.5625, 0.5625, 1.0)),
        ]
    else:
        boxes = [((0.0, 0.0, 0.0), (1.0, 1.0, 1.0))]

    # Isometric orthographic camera in (+X, -Y, +Z) octant looking at (0.5, 0.5, 0.5)
    # Visible faces: +Z (top, 1.00), -Y (left-front / south, 0.82), +X (right-front / east, 0.64)
    s2 = 1.0 / math.sqrt(2.0)
    cos30 = math.sqrt(3.0) * 0.5
    sin30 = 0.5

    dx, dy, dz = -cos30 * s2, cos30 * s2, -sin30
    rx, ry, rz = s2, s2, 0.0
    ux, uy, uz = -sin30 * s2, sin30 * s2, cos30

    inv_dx = 1.0 / dx
    inv_dy = 1.0 / dy
    inv_dz = 1.0 / dz

    half_span = 0.86
    out = bytearray(size * size * 4)

    for py in range(size):
        ndc_y = 1.0 - 2.0 * (py + 0.5) / size
        sv = ndc_y * half_span
        for px in range(size):
            ndc_x = 2.0 * (px + 0.5) / size - 1.0
            su = ndc_x * half_span

            # Ray origin far behind camera plane
            ox = 0.5 + su * rx + sv * ux - 5.0 * dx
            oy = 0.5 + su * ry + sv * uy - 5.0 * dy
            oz = 0.5 + su * rz + sv * uz - 5.0 * dz

            best_t = 1e9
            best_rgba: tuple[int, int, int, int] | None = None

            for (bx0, by0, bz0), (bx1, by1, bz1) in boxes:
                # Slab intersection along X, Y, Z
                tx1 = (bx0 - ox) * inv_dx
                tx2 = (bx1 - ox) * inv_dx
                tmin_x, tmax_x = (tx1, tx2) if tx1 < tx2 else (tx2, tx1)

                ty1 = (by0 - oy) * inv_dy
                ty2 = (by1 - oy) * inv_dy
                tmin_y, tmax_y = (ty1, ty2) if ty1 < ty2 else (ty2, ty1)

                tz1 = (bz0 - oz) * inv_dz
                tz2 = (bz1 - oz) * inv_dz
                tmin_z, tmax_z = (tz1, tz2) if tz1 < tz2 else (tz2, tz1)

                t_enter = max(tmin_x, tmin_y, tmin_z)
                t_exit = min(tmax_x, tmax_y, tmax_z)
                if t_exit < t_enter or t_enter >= best_t or t_exit < 0.0:
                    continue

                hx = ox + t_enter * dx
                hy = oy + t_enter * dy
                hz = oz + t_enter * dz

                if t_enter == tmin_z:
                    # Top face (+Z)
                    r, g, b, a = _sample_tex(top_tex, hx, hy)
                    shade = 1.00
                elif t_enter == tmin_y:
                    # Left-front face (-Y, South)
                    r, g, b, a = _sample_tex(left_tex, hx, hz)
                    shade = 0.82
                else:
                    # Right-front face (+X, East)
                    r, g, b, a = _sample_tex(right_tex, hy, hz)
                    shade = 0.64

                if a < 10:
                    continue
                best_t = t_enter
                best_rgba = (
                    min(255, int(r * shade)),
                    min(255, int(g * shade)),
                    min(255, int(b * shade)),
                    a,
                )

            if best_rgba is not None:
                di = (py * size + px) * 4
                out[di : di + 4] = bytes(best_rgba)

    return out


def generate_block_icon_file(
    block_def: BlockDef,
    tex_cache: dict[str, tuple[int, int, bytearray]],
) -> Path:
    """Generate and save a 64x64 official Minecraft icon PNG for block_def."""
    ICONS_DIR.mkdir(parents=True, exist_ok=True)
    ft = block_def.textures

    if (block_def.shape in ("LANTERN", "TORCH", "CHAIN", "RAIL") or ft.item_icon == "item_hopper") and ft.item_icon and ft.item_icon in tex_cache:
        w, h, rgba = tex_cache[ft.item_icon]
        icon_rgba = _upscale_nearest_rgba(w, h, rgba, out_size=64, margin=4)
    elif block_def.shape == "PANE":
        key = ft.item_icon or ft.south
        w, h, rgba = tex_cache[key]
        icon_rgba = _upscale_nearest_rgba(w, h, rgba, out_size=64, margin=8)
    else:
        top_tex = tex_cache[ft.top]
        left_tex = tex_cache[ft.south]
        right_tex = tex_cache[ft.east]
        icon_rgba = _render_isometric_icon(block_def.shape, top_tex, left_tex, right_tex, size=64)

    out_path = icon_path_for_block(block_def.block_id)
    out_path.write_bytes(encode_rgba_png(64, 64, icon_rgba))
    return out_path


def sync_all_catalog_assets(force: bool = False) -> tuple[int, int]:
    """Download all official Mojang Bedrock textures for CATALOG and render all 80 official 64x64 icons."""
    TEXTURES_DIR.mkdir(parents=True, exist_ok=True)
    ICONS_DIR.mkdir(parents=True, exist_ok=True)

    needed_keys: set[str] = set()
    for bdef in CATALOG:
        needed_keys.update(bdef.textures.unique_keys())

    tex_cache: dict[str, tuple[int, int, bytearray]] = {}
    downloaded = 0

    for key in sorted(needed_keys):
        dst = texture_path_for_key(key)
        if dst.is_file() and not force:
            tex_cache[key] = decode_rgba_png(dst.read_bytes())
            continue
        rel_path = OFFICIAL_TEXTURE_PATHS[key]
        w, h, rgba = _download_mojang_texture(rel_path)
        dst.write_bytes(encode_rgba_png(w, h, rgba))
        tex_cache[key] = (w, h, rgba)
        downloaded += 1

    icons_written = 0
    for bdef in CATALOG:
        generate_block_icon_file(bdef, tex_cache)
        icons_written += 1

    return downloaded, icons_written


def _load_jsonc(url: str, timeout: float = 12.0) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "K_Offsite/0.2"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        txt = resp.read().decode("utf-8-sig")
    txt = re.sub(r"/\*.*?\*/", "", txt, flags=re.S)
    txt = re.sub(r"(?m)^\s*//.*$", "", txt)
    return json.loads(txt)


def _make_solid_texture(rgba: tuple[float, float, float, float], size: int = 16) -> tuple[int, int, bytearray]:
    r = max(0, min(255, int(round(rgba[0] * 255.0))))
    g = max(0, min(255, int(round(rgba[1] * 255.0))))
    b = max(0, min(255, int(round(rgba[2] * 255.0))))
    buf = bytearray(size * size * 4)
    for y in range(size):
        for x in range(size):
            border = x == 0 or y == 0 or x == size - 1 or y == size - 1
            scale = 0.86 if border else 1.0
            i = (y * size + x) * 4
            buf[i] = int(r * scale)
            buf[i + 1] = int(g * scale)
            buf[i + 2] = int(b * scale)
            buf[i + 3] = 255
    return size, size, buf


def ensure_custom_block_assets(block_def: BlockDef, allow_network: bool = True) -> FaceTextures:
    """Fetch official Mojang texture (when online) or generate fallback texture + 64x64 icon for a custom block."""
    TEXTURES_DIR.mkdir(parents=True, exist_ok=True)
    ICONS_DIR.mkdir(parents=True, exist_ok=True)
    short = block_def.block_id.split(":", 1)[-1]
    tex_key = sanitize_slug(block_def.block_id)
    dst = texture_path_for_key(tex_key)

    tex_data: tuple[int, int, bytearray] | None = None
    if dst.is_file():
        tex_data = decode_rgba_png(dst.read_bytes())
    elif allow_network:
        try:
            blocks_json = _load_jsonc(f"{MOJANG_RP_BASE}/blocks.json")
            terrain_json = _load_jsonc(f"{MOJANG_RP_BASE}/textures/terrain_texture.json")["texture_data"]
            entry = blocks_json.get(short)
            if entry:
                raw_tex = entry.get("carried_textures") or entry.get("textures")
                if isinstance(raw_tex, dict):
                    tname = raw_tex.get("side") or raw_tex.get("up") or next(iter(raw_tex.values()))
                else:
                    tname = raw_tex
                if tname and tname in terrain_json:
                    tdata = terrain_json[tname]["textures"]
                    if isinstance(tdata, list):
                        first = tdata[0]
                        rel = first["path"] if isinstance(first, dict) else first
                    elif isinstance(tdata, dict):
                        rel = tdata["path"]
                    else:
                        rel = tdata
                    tex_data = _download_mojang_texture(rel)
                    dst.write_bytes(encode_rgba_png(*tex_data))
        except (urllib.error.URLError, TimeoutError, KeyError, ValueError, RuntimeError):
            tex_data = None

    if tex_data is None:
        tex_data = _make_solid_texture(block_def.color)
        dst.write_bytes(encode_rgba_png(*tex_data))

    ft = FaceTextures.uniform(tex_key)
    temp_def = BlockDef(
        block_id=block_def.block_id,
        label=block_def.label,
        category=block_def.category,
        shape=block_def.shape,
        state_schema=block_def.state_schema,
        color=block_def.color,
        textures=ft,
        emission=block_def.emission,
        alpha_mode=block_def.alpha_mode,
    )
    generate_block_icon_file(temp_def, {tex_key: tex_data})
    return ft
