"""Pure-Python Minecraft Bedrock LevelDB, .mcworld, and .mcstructure region importer & offline patcher."""

from __future__ import annotations

import os
import shutil
import struct
import tempfile
import zipfile
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from .mcstructure import BLOCK_SERIALIZATION_VERSION, PlacedVoxel, flat_mcstructure_index
from .nbt_le import (
    TagByte,
    TagCompound,
    TagInt,
    TagList,
    TagString,
    canonical_tag_key,
    clone_nbt_compound,
    dumps_nbt_le,
    loads_nbt_le,
    loads_nbt_le_at,
    loads_nbt_le_sequence,
)

# LevelDB constants
_LEVELDB_MAGIC = 0xDB4775248B80FB57
_WAL_BLOCK_SIZE = 32768
_WAL_HEADER_SIZE = 7
_REC_FULL = 1
_REC_FIRST = 2
_REC_MIDDLE = 3
_REC_LAST = 4
_TYPE_DELETION = 0
_TYPE_VALUE = 1

# Bedrock chunk key tags
_TAG_SUBCHUNK = 0x2F  # 47
_TAG_BLOCK_ENTITY = 0x31  # 49

# Precompute Castagnoli CRC32C lookup table (polynomial 0x82F63B78)
_CRC32C_TABLE: list[int] = []
for _i in range(256):
    _c = _i
    for _ in range(8):
        _c = (_c >> 1) ^ 0x82F63B78 if (_c & 1) else (_c >> 1)
    _CRC32C_TABLE.append(_c)


def crc32c(data: bytes | bytearray | memoryview, init: int = 0) -> int:
    crc = (~init) & 0xFFFFFFFF
    for b in data:
        crc = _CRC32C_TABLE[(crc ^ b) & 0xFF] ^ (crc >> 8)
    return (~crc) & 0xFFFFFFFF


def mask_crc32c(crc: int) -> int:
    return ((((crc >> 15) | ((crc << 17) & 0xFFFFFFFF)) & 0xFFFFFFFF) + 0xA282EAD8) & 0xFFFFFFFF


def _read_varint(buf: bytes | memoryview, pos: int) -> tuple[int, int]:
    shift = 0
    val = 0
    while True:
        b = buf[pos]
        pos += 1
        val |= (b & 0x7F) << shift
        if not (b & 0x80):
            return val, pos
        shift += 7


def _encode_varint(val: int) -> bytes:
    if val < 0:
        raise ValueError(f"Negative varint: {val}")
    out = bytearray()
    while True:
        byte = val & 0x7F
        val >>= 7
        if val:
            out.append(byte | 0x80)
        else:
            out.append(byte)
            return bytes(out)


def _encode_len_prefixed(data: bytes) -> bytes:
    return _encode_varint(len(data)) + data


def _read_len_prefixed(buf: bytes | memoryview, pos: int) -> tuple[bytes, int]:
    length, pos = _read_varint(buf, pos)
    return bytes(buf[pos : pos + length]), pos + length


def _iter_log_records(data: bytes) -> Iterable[bytes]:
    """Decode LevelDB 32KB-framed WAL / MANIFEST physical records into logical records."""
    n = len(data)
    block_start = 0
    frag_buf = bytearray()
    in_fragment = False

    while block_start < n:
        block_end = min(n, block_start + _WAL_BLOCK_SIZE)
        pos = block_start
        while pos + _WAL_HEADER_SIZE <= block_end:
            _crc, length, rtype = struct.unpack_from("<IHB", data, pos)
            pos += _WAL_HEADER_SIZE
            if rtype == 0 and length == 0:
                break  # zero-padded trailer
            if pos + length > block_end:
                break
            payload = data[pos : pos + length]
            pos += length
            if rtype == _REC_FULL:
                frag_buf.clear()
                in_fragment = False
                yield payload
            elif rtype == _REC_FIRST:
                frag_buf = bytearray(payload)
                in_fragment = True
            elif rtype == _REC_MIDDLE:
                if in_fragment:
                    frag_buf.extend(payload)
            elif rtype == _REC_LAST:
                if in_fragment:
                    frag_buf.extend(payload)
                    yield bytes(frag_buf)
                    frag_buf.clear()
                    in_fragment = False
        block_start += _WAL_BLOCK_SIZE


def _encode_log_record_framed(payload: bytes, existing_file_size: int = 0) -> bytes:
    """Frame one logical LevelDB WAL/MANIFEST record across 32KB block boundaries with masked CRC32C."""
    out = bytearray()
    block_offset = existing_file_size % _WAL_BLOCK_SIZE
    leftover = _WAL_BLOCK_SIZE - block_offset
    if leftover < _WAL_HEADER_SIZE:
        out.extend(b"\x00" * leftover)
        block_offset = 0

    pos = 0
    total = len(payload)
    first = True
    while True:
        avail = _WAL_BLOCK_SIZE - block_offset - _WAL_HEADER_SIZE
        chunk_len = min(avail, total - pos)
        frag = payload[pos : pos + chunk_len]
        pos += chunk_len
        last = pos >= total
        if first and last:
            rtype = _REC_FULL
        elif first:
            rtype = _REC_FIRST
        elif last:
            rtype = _REC_LAST
        else:
            rtype = _REC_MIDDLE

        crc = crc32c(bytes((rtype,)) + frag)
        masked = mask_crc32c(crc)
        out.extend(struct.pack("<IHB", masked, len(frag), rtype))
        out.extend(frag)

        block_offset += _WAL_HEADER_SIZE + len(frag)
        if last:
            break
        if _WAL_BLOCK_SIZE - block_offset < _WAL_HEADER_SIZE:
            out.extend(b"\x00" * (_WAL_BLOCK_SIZE - block_offset))
            block_offset = 0
        first = False
    return bytes(out)


def _decompress_sstable_block(data: bytes, comp_type: int) -> bytes:
    if comp_type == 0:
        return data
    if comp_type in (2, 4):
        try:
            return zlib.decompress(data, -15)
        except zlib.error:
            return zlib.decompress(data)
    raise ValueError(f"Unsupported LevelDB SSTable compression type: {comp_type}")


def _read_sstable_block(file_bytes: bytes, offset: int, size: int) -> bytes:
    raw = file_bytes[offset : offset + size]
    comp_type = file_bytes[offset + size]
    return _decompress_sstable_block(raw, comp_type)


def _iter_sstable_block_entries(block_bytes: bytes) -> Iterable[tuple[bytes, bytes]]:
    if len(block_bytes) < 4:
        return
    (num_restarts,) = struct.unpack_from("<I", block_bytes, len(block_bytes) - 4)
    entries_end = len(block_bytes) - 4 * (num_restarts + 1)
    if entries_end <= 0:
        return
    pos = 0
    prev_key = b""
    while pos < entries_end:
        shared, pos = _read_varint(block_bytes, pos)
        unshared, pos = _read_varint(block_bytes, pos)
        val_len, pos = _read_varint(block_bytes, pos)
        key = prev_key[:shared] + block_bytes[pos : pos + unshared]
        pos += unshared
        val = block_bytes[pos : pos + val_len]
        pos += val_len
        prev_key = key
        yield key, val


def _parse_manifest(db_dir: Path) -> tuple[set[int], int, int, int, str]:
    """Parse CURRENT -> MANIFEST-* returning (active_file_nums, log_num, next_file_num, last_seq, manifest_name)."""
    current_path = db_dir / "CURRENT"
    active_files: set[int] = set()
    log_num = 0
    next_file_num = 1
    last_seq = 0
    manifest_name = ""

    if current_path.is_file():
        manifest_name = current_path.read_text(encoding="utf-8", errors="ignore").strip()
        manifest_path = db_dir / manifest_name
        if manifest_path.is_file():
            for rec in _iter_log_records(manifest_path.read_bytes()):
                pos = 0
                n = len(rec)
                while pos < n:
                    tag, pos = _read_varint(rec, pos)
                    if tag == 1:  # kComparator
                        _, pos = _read_len_prefixed(rec, pos)
                    elif tag == 2:  # kLogNumber
                        log_num, pos = _read_varint(rec, pos)
                    elif tag == 3:  # kNextFileNumber
                        next_file_num, pos = _read_varint(rec, pos)
                    elif tag == 4:  # kLastSequence
                        last_seq, pos = _read_varint(rec, pos)
                    elif tag == 5:  # kCompactPointer
                        _, pos = _read_varint(rec, pos)
                        _, pos = _read_len_prefixed(rec, pos)
                    elif tag == 6:  # kDeletedFile
                        _, pos = _read_varint(rec, pos)
                        fnum, pos = _read_varint(rec, pos)
                        active_files.discard(fnum)
                    elif tag == 7:  # kNewFile
                        _, pos = _read_varint(rec, pos)
                        fnum, pos = _read_varint(rec, pos)
                        _, pos = _read_varint(rec, pos)  # file_size
                        _, pos = _read_len_prefixed(rec, pos)  # smallest
                        _, pos = _read_len_prefixed(rec, pos)  # largest
                        active_files.add(fnum)
                    elif tag == 9:  # kPrevLogNumber
                        _, pos = _read_varint(rec, pos)
                    else:
                        break

    if not active_files:
        for p in db_dir.iterdir():
            if p.suffix.lower() in (".ldb", ".sst") and p.stem.isdigit():
                active_files.add(int(p.stem))
                next_file_num = max(next_file_num, int(p.stem) + 1)

    return active_files, log_num, next_file_num, last_seq, manifest_name


class BedrockLevelDB:
    """Pure-Python reader and WAL writer for Mojang's Bedrock LevelDB (db/) directory."""

    def __init__(self, db_dir: str | Path) -> None:
        self.db_dir = Path(db_dir)
        if not self.db_dir.is_dir():
            raise FileNotFoundError(f"Bedrock LevelDB directory not found: {self.db_dir}")
        (
            self.active_files,
            self.log_number,
            self.next_file_number,
            self.last_sequence,
            self.manifest_name,
        ) = _parse_manifest(self.db_dir)

    def _sstable_path(self, file_num: int) -> Path | None:
        for ext in (".ldb", ".sst"):
            p = self.db_dir / f"{file_num:06d}{ext}"
            if p.is_file():
                return p
        return None

    def get_keys_by_prefixes(self, prefixes: set[bytes]) -> dict[bytes, bytes]:
        """Fast prefix-filtered lookup returning latest live key -> value bytes across SSTables + WAL logs."""
        if not prefixes:
            return {}
        sorted_prefixes = sorted(prefixes)
        prefix_lens = {len(p) for p in sorted_prefixes}

        # Map user_key -> (sequence, value_type, value_bytes)
        latest: dict[bytes, tuple[int, int, bytes]] = {}
        max_seen_seq = self.last_sequence

        def record_entry(ukey: bytes, seq: int, vtype: int, val: bytes) -> None:
            nonlocal max_seen_seq
            if seq > max_seen_seq:
                max_seen_seq = seq
            matched = False
            for plen in prefix_lens:
                if len(ukey) >= plen and ukey[:plen] in prefixes:
                    matched = True
                    break
            if not matched:
                return
            prev = latest.get(ukey)
            if prev is None or seq > prev[0]:
                latest[ukey] = (seq, vtype, val)

        # 1. Read matching blocks from active SSTables
        for fnum in sorted(self.active_files):
            sst_path = self._sstable_path(fnum)
            if sst_path is None:
                continue
            fbytes = sst_path.read_bytes()
            if len(fbytes) < 48:
                continue
            footer = fbytes[-48:]
            (magic,) = struct.unpack_from("<Q", footer, 40)
            if magic != _LEVELDB_MAGIC:
                continue
            pos = 0
            _, pos = _read_varint(footer, pos)  # metaindex offset
            _, pos = _read_varint(footer, pos)  # metaindex size
            idx_off, pos = _read_varint(footer, pos)
            idx_size, _ = _read_varint(footer, pos)

            idx_block = _read_sstable_block(fbytes, idx_off, idx_size)
            prev_sep_ukey: bytes | None = None
            for sep_ikey, handle_bytes in _iter_sstable_block_entries(idx_block):
                if len(sep_ikey) < 8:
                    continue
                sep_ukey = sep_ikey[:-8]
                # Check if any wanted prefix could reside in (prev_sep_ukey, sep_ukey]
                overlaps = False
                for pref in sorted_prefixes:
                    upper_pref = pref + b"\xff\xff\xff\xff\xff\xff"
                    if sep_ukey < pref:
                        continue
                    if prev_sep_ukey is not None and prev_sep_ukey > upper_pref:
                        continue
                    overlaps = True
                    break
                prev_sep_ukey = sep_ukey
                if not overlaps:
                    continue

                boff, hpos = _read_varint(handle_bytes, 0)
                bsize, _ = _read_varint(handle_bytes, hpos)
                data_block = _read_sstable_block(fbytes, boff, bsize)
                for ikey, val in _iter_sstable_block_entries(data_block):
                    if len(ikey) < 8:
                        continue
                    ukey = ikey[:-8]
                    (tag_word,) = struct.unpack_from("<Q", ikey, len(ikey) - 8)
                    record_entry(ukey, tag_word >> 8, tag_word & 0xFF, val)

        # 2. Overlay active WAL *.log files
        log_files = sorted(
            (int(p.stem), p)
            for p in self.db_dir.iterdir()
            if p.suffix.lower() == ".log" and p.stem.isdigit() and int(p.stem) >= self.log_number
        )
        for _lnum, log_path in log_files:
            for batch in _iter_log_records(log_path.read_bytes()):
                if len(batch) < 12:
                    continue
                seq_start, count = struct.unpack_from("<QI", batch, 0)
                pos = 12
                for i in range(count):
                    if pos >= len(batch):
                        break
                    vtype = batch[pos]
                    pos += 1
                    ukey, pos = _read_len_prefixed(batch, pos)
                    if vtype == _TYPE_VALUE:
                        val, pos = _read_len_prefixed(batch, pos)
                    else:
                        val = b""
                    record_entry(ukey, seq_start + i, vtype, val)

        self.last_sequence = max_seen_seq
        return {k: v for k, (_seq, vt, v) in latest.items() if vt == _TYPE_VALUE}

    def max_sequence(self) -> int:
        """Scan active log files to determine the highest existing sequence number before appending writes."""
        max_seq = self.last_sequence
        for p in self.db_dir.iterdir():
            if p.suffix.lower() == ".log" and p.stem.isdigit() and int(p.stem) >= self.log_number:
                for batch in _iter_log_records(p.read_bytes()):
                    if len(batch) >= 12:
                        seq_start, count = struct.unpack_from("<QI", batch, 0)
                        max_seq = max(max_seq, seq_start + count)
        return max_seq

    def write_batch(self, puts: dict[bytes, bytes], deletes: Iterable[bytes] = ()) -> int:
        """Append an atomic LevelDB WAL WriteBatch record with CRC32C framing into the active .log file."""
        del_list = list(deletes)
        total_ops = len(puts) + len(del_list)
        if total_ops == 0:
            return 0

        # Pick active .log file matching log_number (creating if absent)
        target_log_num = self.log_number if self.log_number > 0 else self.next_file_number
        log_path = self.db_dir / f"{target_log_num:06d}.log"

        seq_start = self.max_sequence() + 1
        body = bytearray(struct.pack("<QI", seq_start, total_ops))
        for key in del_list:
            body.append(_TYPE_DELETION)
            body.extend(_encode_len_prefixed(key))
        for key, val in puts.items():
            body.append(_TYPE_VALUE)
            body.extend(_encode_len_prefixed(key))
            body.extend(_encode_len_prefixed(val))

        existing_size = log_path.stat().st_size if log_path.is_file() else 0
        framed = _encode_log_record_framed(bytes(body), existing_file_size=existing_size)
        with open(log_path, "ab") as f:
            f.write(framed)

        # If we created a brand-new log file beyond MANIFEST's log_number, record it in MANIFEST
        if self.log_number == 0 and self.manifest_name:
            manifest_path = self.db_dir / self.manifest_name
            if manifest_path.is_file():
                ve = bytearray()
                ve.extend(_encode_varint(2) + _encode_varint(target_log_num))
                ve.extend(_encode_varint(3) + _encode_varint(max(self.next_file_number, target_log_num + 1)))
                ve.extend(_encode_varint(4) + _encode_varint(seq_start + total_ops - 1))
                m_size = manifest_path.stat().st_size
                with open(manifest_path, "ab") as mf:
                    mf.write(_encode_log_record_framed(bytes(ve), existing_file_size=m_size))
                self.log_number = target_log_num

        self.last_sequence = seq_start + total_ops - 1
        return total_ops


# ---------------------------------------------------------------------------
# Bedrock SubChunk (0x2F) & BlockEntity (0x31) codecs
# ---------------------------------------------------------------------------


def subchunk_block_index(lx: int, ly: int, lz: int) -> int:
    """Bedrock 16x16x16 SubChunk XZY index: (x << 8) | (z << 4) | y."""
    return (lx << 8) | (lz << 4) | ly


def decode_subchunk(payload: bytes) -> list[tuple[list[int], list[TagCompound]]]:
    """Decode Bedrock SubChunk v1/v8/v9 payload into [(4096_indices, palette_compounds), ...]."""
    if not payload:
        return []
    version = payload[0]
    if version == 9:
        storage_count = payload[1]
        pos = 3  # Byte 2 is signed subchunk_y
    elif version == 8:
        storage_count = payload[1]
        pos = 2
    elif version == 1:
        storage_count = 1
        pos = 1
    else:
        raise ValueError(f"Unsupported Bedrock SubChunk version: {version}")

    layers: list[tuple[list[int], list[TagCompound]]] = []
    for _ in range(storage_count):
        if pos >= len(payload):
            break
        header = payload[pos]
        pos += 1
        bpb = header >> 1
        if bpb == 0:
            indices = [0] * 4096
            # Handle both omitted palette_size (immediate TAG_Compound 0x0A 0x00 0x00) and explicit int32=1
            if payload[pos : pos + 3] == b"\x0a\x00\x00":
                palette_size = 1
            else:
                (palette_size,) = struct.unpack_from("<i", payload, pos)
                pos += 4
            palette: list[TagCompound] = []
            for _p in range(palette_size):
                _, comp, pos = loads_nbt_le_at(payload, pos)
                palette.append(comp)
            layers.append((indices, palette))
        else:
            blocks_per_word = 32 // bpb
            word_count = (4096 + blocks_per_word - 1) // blocks_per_word
            words = struct.unpack_from(f"<{word_count}I", payload, pos)
            pos += word_count * 4
            mask = (1 << bpb) - 1
            indices = [0] * 4096
            bi = 0
            for w in words:
                for shift_i in range(blocks_per_word):
                    if bi >= 4096:
                        break
                    indices[bi] = (w >> (shift_i * bpb)) & mask
                    bi += 1
            (palette_size,) = struct.unpack_from("<i", payload, pos)
            pos += 4
            palette = []
            for _p in range(palette_size):
                _, comp, pos = loads_nbt_le_at(payload, pos)
                palette.append(comp)
            layers.append((indices, palette))
    return layers


def encode_subchunk_v9(
    subchunk_y: int,
    layers: list[tuple[list[int], list[TagCompound]]],
) -> bytes:
    """Encode 1 or 2 block layers into a Bedrock SubChunk Version 9 payload."""
    out = bytearray()
    out.append(9)
    out.append(len(layers))
    out.extend(struct.pack("<b", int(subchunk_y)))

    for indices, palette in layers:
        if len(indices) != 4096:
            raise ValueError(f"SubChunk layer must have 4096 indices, got {len(indices)}")
        n_pal = len(palette)
        if n_pal <= 1:
            # Single-value optimization (bpb=0, immediate NBT compound)
            out.append(0)
            entry = palette[0] if n_pal == 1 else TagCompound(
                {"name": TagString("minecraft:air"), "states": TagCompound({}), "version": TagInt(BLOCK_SERIALIZATION_VERSION)}
            )
            out.extend(dumps_nbt_le(entry, root_name=""))
            continue

        # Choose smallest valid Bedrock bits_per_block from {1, 2, 3, 4, 5, 6, 8, 16}
        needed_bits = (n_pal - 1).bit_length()
        bpb = next(b for b in (1, 2, 3, 4, 5, 6, 8, 16) if b >= needed_bits)
        out.append(bpb << 1)

        blocks_per_word = 32 // bpb
        word_count = (4096 + blocks_per_word - 1) // blocks_per_word
        words = [0] * word_count
        bi = 0
        for wi in range(word_count):
            w = 0
            for slot in range(blocks_per_word):
                if bi >= 4096:
                    break
                w |= (indices[bi] & ((1 << bpb) - 1)) << (slot * bpb)
                bi += 1
            words[wi] = w
        out.extend(struct.pack(f"<{word_count}I", *words))
        out.extend(struct.pack("<i", n_pal))
        for comp in palette:
            out.extend(dumps_nbt_le(comp, root_name=""))
    return bytes(out)


def decode_chunk_block_entities(payload: bytes) -> dict[tuple[int, int, int], TagCompound]:
    """Decode Bedrock chunk BlockEntity record (tag 0x31) into {(x, y, z): TagCompound}."""
    out: dict[tuple[int, int, int], TagCompound] = {}
    for comp in loads_nbt_le_sequence(payload):
        if "x" in comp and "y" in comp and "z" in comp:
            key = (int(comp["x"].value), int(comp["y"].value), int(comp["z"].value))
            out[key] = comp
    return out


def encode_chunk_block_entities(entities: Iterable[TagCompound]) -> bytes:
    """Serialize chunk BlockEntity compounds into concatenated Little-Endian root NBT."""
    out = bytearray()
    for comp in entities:
        out.extend(dumps_nbt_le(comp, root_name=""))
    return bytes(out)


def summarize_block_entity(be: TagCompound | None) -> str:
    """Create a concise human-readable summary of a container/sign/special block entity for Blender UI."""
    if be is None or len(be) == 0:
        return ""
    be_id = str(be["id"].value) if "id" in be else "BlockEntity"
    parts: list[str] = []
    if "CustomName" in be and str(be["CustomName"].value).strip():
        parts.append(f"'{be['CustomName'].value}'")
    if "Items" in be and isinstance(be["Items"], TagList):
        items = be["Items"].items
        non_empty = [
            it for it in items if isinstance(it, TagCompound) and "Name" in it and str(it["Name"].value)
        ]
        if non_empty:
            preview = []
            for it in non_empty[:3]:
                iname = str(it["Name"].value).split(":", 1)[-1]
                cnt = int(it["Count"].value) if "Count" in it else 1
                preview.append(f"{iname}x{cnt}")
            suffix = ", ..." if len(non_empty) > 3 else ""
            parts.append(f"{len(non_empty)} stack(s): {', '.join(preview)}{suffix}")
        else:
            parts.append("empty")
    elif "FrontText" in be and isinstance(be["FrontText"], TagCompound) and "Text" in be["FrontText"]:
        txt = str(be["FrontText"]["Text"].value).replace("\n", " / ").strip()
        if txt:
            parts.append(f"'{txt[:36]}'")
    elif "Text" in be and str(be["Text"].value).strip():
        txt = str(be["Text"].value).replace("\n", " / ").strip()
        parts.append(f"'{txt[:36]}'")
    elif "Command" in be and str(be["Command"].value).strip():
        parts.append(f"cmd: {str(be['Command'].value)[:32]}")

    return f"{be_id} ({'; '.join(parts)})" if parts else be_id


# ---------------------------------------------------------------------------
# Unified Region Import & Offline Patch API
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ImportedVoxel:
    """One non-air block imported from a Bedrock world, .mcworld, or .mcstructure."""

    wx: int
    wy: int
    wz: int
    block_id: str
    states: TagCompound
    waterlogged: bool = False
    block_entity: TagCompound | None = None


@dataclass(frozen=True)
class ImportedMapRegion:
    """Result of importing a coordinate range from a local world, Realm backup, .mcworld, or .mcstructure."""

    world_name: str
    source_kind: str  # WORLD_DIR, MCWORLD, MCSTRUCTURE, REALM_CLOUD
    source_path: str
    dimension: int
    bounds_min: tuple[int, int, int]
    bounds_max: tuple[int, int, int]
    voxels: list[ImportedVoxel]
    block_entity_count: int


def _chunk_prefix(cx: int, cz: int, dimension: int) -> bytes:
    if dimension == 0:
        return struct.pack("<ii", cx, cz)
    return struct.pack("<iii", cx, cz, int(dimension))


def _read_world_name(world_dir: Path) -> str:
    ln = world_dir / "levelname.txt"
    if ln.is_file():
        txt = ln.read_text(encoding="utf-8", errors="ignore").strip()
        if txt:
            return txt
    return world_dir.name


def discover_local_bedrock_worlds() -> list[tuple[str, str]]:
    """Scan standard Windows Minecraft Bedrock UWP and GDK folders for local & downloaded Realm worlds."""
    roots: list[Path] = []
    local_app = os.environ.get("LOCALAPPDATA")
    roaming_app = os.environ.get("APPDATA")
    if local_app:
        roots.append(
            Path(local_app)
            / "Packages"
            / "Microsoft.MinecraftUWP_8wekyb3d8bbwe"
            / "LocalState"
            / "games"
            / "com.mojang"
            / "minecraftWorlds"
        )
    if roaming_app:
        gdk_users = Path(roaming_app) / "Minecraft Bedrock" / "Users"
        if gdk_users.is_dir():
            for user_dir in gdk_users.iterdir():
                cand = user_dir / "games" / "com.mojang" / "minecraftWorlds"
                if cand.is_dir():
                    roots.append(cand)

    found: list[tuple[str, str]] = []
    seen: set[str] = set()
    for root in roots:
        if not root.is_dir():
            continue
        for wdir in sorted(root.iterdir()):
            if not (wdir / "db").is_dir():
                continue
            key = str(wdir.resolve())
            if key in seen:
                continue
            seen.add(key)
            found.append((key, _read_world_name(wdir)))
    return found


def _import_from_db_dir(
    db_dir: Path,
    world_name: str,
    source_kind: str,
    source_path: str,
    bounds_min: tuple[int, int, int],
    bounds_max: tuple[int, int, int],
    dimension: int = 0,
    max_blocks: int = 30000,
) -> ImportedMapRegion:
    x0, y0, z0 = bounds_min
    x1, y1, z1 = bounds_max

    cx0, cx1 = x0 >> 4, x1 >> 4
    cz0, cz1 = z0 >> 4, z1 >> 4
    sy0, sy1 = y0 >> 4, y1 >> 4

    prefixes = {_chunk_prefix(cx, cz, dimension) for cx in range(cx0, cx1 + 1) for cz in range(cz0, cz1 + 1)}
    ldb = BedrockLevelDB(db_dir)
    kv = ldb.get_keys_by_prefixes(prefixes)

    voxels: list[ImportedVoxel] = []
    be_count = 0

    for cx in range(cx0, cx1 + 1):
        for cz in range(cz0, cz1 + 1):
            cpref = _chunk_prefix(cx, cz, dimension)
            be_raw = kv.get(cpref + bytes((_TAG_BLOCK_ENTITY,)))
            chunk_bes = decode_chunk_block_entities(be_raw) if be_raw else {}

            lx_start = max(0, x0 - (cx << 4))
            lx_end = min(15, x1 - (cx << 4))
            lz_start = max(0, z0 - (cz << 4))
            lz_end = min(15, z1 - (cz << 4))

            for sy in range(sy0, sy1 + 1):
                if sy < -128 or sy > 127:
                    continue
                skey = cpref + bytes((_TAG_SUBCHUNK,)) + struct.pack("<b", sy)
                sraw = kv.get(skey)
                if not sraw:
                    continue
                layers = decode_subchunk(sraw)
                if not layers:
                    continue
                l0_indices, l0_pal = layers[0]
                has_l1 = len(layers) >= 2
                l1_indices, l1_pal = layers[1] if has_l1 else ([], [])

                ly_start = max(0, y0 - (sy << 4))
                ly_end = min(15, y1 - (sy << 4))

                for lx in range(lx_start, lx_end + 1):
                    wx = (cx << 4) + lx
                    for lz in range(lz_start, lz_end + 1):
                        wz = (cz << 4) + lz
                        for ly in range(ly_start, ly_end + 1):
                            wy = (sy << 4) + ly
                            sidx = subchunk_block_index(lx, ly, lz)
                            pidx = l0_indices[sidx]
                            if pidx < 0 or pidx >= len(l0_pal):
                                continue
                            entry = l0_pal[pidx]
                            block_id = str(entry["name"].value) if "name" in entry else "minecraft:air"
                            if block_id in ("minecraft:air", "minecraft:structure_void"):
                                continue

                            states = entry["states"] if "states" in entry and isinstance(entry["states"], TagCompound) else TagCompound({})
                            waterlogged = False
                            if has_l1:
                                l1_pidx = l1_indices[sidx]
                                if 0 <= l1_pidx < len(l1_pal):
                                    l1_name = str(l1_pal[l1_pidx]["name"].value) if "name" in l1_pal[l1_pidx] else ""
                                    if "water" in l1_name:
                                        waterlogged = True

                            be = chunk_bes.get((wx, wy, wz))
                            if be is not None:
                                be_count += 1

                            voxels.append(
                                ImportedVoxel(
                                    wx=wx,
                                    wy=wy,
                                    wz=wz,
                                    block_id=block_id,
                                    states=states,
                                    waterlogged=waterlogged,
                                    block_entity=be,
                                )
                            )
                            if len(voxels) > max_blocks:
                                raise ValueError(
                                    f"Selected region exceeds {max_blocks:,} non-air blocks. "
                                    f"Narrow the coordinate range (X1..X2, Y1..Y2, Z1..Z2)."
                                )

    return ImportedMapRegion(
        world_name=world_name,
        source_kind=source_kind,
        source_path=source_path,
        dimension=dimension,
        bounds_min=bounds_min,
        bounds_max=bounds_max,
        voxels=voxels,
        block_entity_count=be_count,
    )


def _locate_db_dir_in_extracted(root: Path) -> Path:
    if (root / "db").is_dir():
        return root
    for cand in root.rglob("db"):
        if cand.is_dir():
            return cand.parent
    raise FileNotFoundError(f"No Bedrock 'db/' directory found inside {root}")


def import_map_region(
    source_path: str | Path,
    coord_min: tuple[int, int, int],
    coord_max: tuple[int, int, int],
    dimension: int = 0,
    use_structure_bounds: bool = False,
    max_blocks: int = 30000,
    source_kind_override: str | None = None,
) -> ImportedMapRegion:
    """Import a Bedrock coordinate range from a world folder, .mcworld zip, or .mcstructure file."""
    src = Path(source_path)
    if not src.exists():
        raise FileNotFoundError(f"Map source does not exist: {src}")

    bmin = (min(int(coord_min[0]), int(coord_max[0])), min(int(coord_min[1]), int(coord_max[1])), min(int(coord_min[2]), int(coord_max[2])))
    bmax = (max(int(coord_min[0]), int(coord_max[0])), max(int(coord_min[1]), int(coord_max[1])), max(int(coord_min[2]), int(coord_max[2])))

    if src.is_dir():
        db_dir = src if src.name.lower() == "db" else src / "db"
        world_root = db_dir.parent
        return _import_from_db_dir(
            db_dir=db_dir,
            world_name=_read_world_name(world_root),
            source_kind=source_kind_override or "WORLD_DIR",
            source_path=str(world_root),
            bounds_min=bmin,
            bounds_max=bmax,
            dimension=dimension,
            max_blocks=max_blocks,
        )

    suffix = src.suffix.lower()
    if suffix in (".mcworld", ".zip"):
        with tempfile.TemporaryDirectory(prefix="offsite_mcworld_") as td:
            td_path = Path(td)
            with zipfile.ZipFile(src, "r") as zf:
                for member in zf.namelist():
                    norm = member.replace("\\", "/")
                    if "/db/" in f"/{norm}" or norm.endswith("levelname.txt") or norm.endswith("level.dat"):
                        zf.extract(member, td_path)
            world_root = _locate_db_dir_in_extracted(td_path)
            wname = _read_world_name(world_root)
            if wname == world_root.name:
                wname = src.stem
            return _import_from_db_dir(
                db_dir=world_root / "db",
                world_name=wname,
                source_kind=source_kind_override or "MCWORLD",
                source_path=str(src),
                bounds_min=bmin,
                bounds_max=bmax,
                dimension=dimension,
                max_blocks=max_blocks,
            )

    if suffix == ".mcstructure":
        _, root = loads_nbt_le(src.read_bytes())
        sx, sy, sz = [int(v.value) for v in root["size"]]
        ox, oy, oz = (
            [int(v.value) for v in root["structure_world_origin"]]
            if "structure_world_origin" in root
            else [0, 0, 0]
        )
        if use_structure_bounds:
            bmin = (ox, oy, oz)
            bmax = (ox + sx - 1, oy + sy - 1, oz + sz - 1)

        struct_comp = root["structure"]
        indices_list = struct_comp["block_indices"]
        layer0 = [int(v.value) for v in indices_list[0]]
        layer1 = [int(v.value) for v in indices_list[1]] if len(indices_list) >= 2 else []
        pal_default = struct_comp["palette"]["default"]
        palette = list(pal_default["block_palette"])
        bpd = pal_default["block_position_data"] if "block_position_data" in pal_default else TagCompound({})

        voxels: list[ImportedVoxel] = []
        be_count = 0
        for ix in range(sx):
            wx = ox + ix
            if wx < bmin[0] or wx > bmax[0]:
                continue
            for iy in range(sy):
                wy = oy + iy
                if wy < bmin[1] or wy > bmax[1]:
                    continue
                for iz in range(sz):
                    wz = oz + iz
                    if wz < bmin[2] or wz > bmax[2]:
                        continue
                    fidx = flat_mcstructure_index(ix, iy, iz, sy, sz)
                    pidx = layer0[fidx]
                    if pidx < 0 or pidx >= len(palette):
                        continue
                    entry = palette[pidx]
                    block_id = str(entry["name"].value)
                    if block_id in ("minecraft:air", "minecraft:structure_void"):
                        continue
                    states = entry["states"] if "states" in entry and isinstance(entry["states"], TagCompound) else TagCompound({})
                    waterlogged = False
                    if layer1 and 0 <= layer1[fidx] < len(palette):
                        if "water" in str(palette[layer1[fidx]]["name"].value):
                            waterlogged = True
                    be = None
                    pos_entry = bpd.get(str(fidx))
                    if isinstance(pos_entry, TagCompound) and "block_entity_data" in pos_entry:
                        be = pos_entry["block_entity_data"]
                        be_count += 1
                    voxels.append(
                        ImportedVoxel(
                            wx=wx,
                            wy=wy,
                            wz=wz,
                            block_id=block_id,
                            states=states,
                            waterlogged=waterlogged,
                            block_entity=be,
                        )
                    )
                    if len(voxels) > max_blocks:
                        raise ValueError(f"Structure exceeds {max_blocks:,} non-air blocks.")

        return ImportedMapRegion(
            world_name=src.stem,
            source_kind="MCSTRUCTURE",
            source_path=str(src),
            dimension=dimension,
            bounds_min=bmin,
            bounds_max=bmax,
            voxels=voxels,
            block_entity_count=be_count,
        )

    raise ValueError(f"Unsupported map source '{src}'. Choose a Bedrock world folder, .mcworld, or .mcstructure.")


def _patch_db_dir_in_place(
    db_dir: Path,
    voxels: Iterable[PlacedVoxel],
    target_mc: tuple[int, int, int],
    replace_bounds: tuple[tuple[int, int, int], tuple[int, int, int]],
    dimension: int = 0,
) -> tuple[int, int, int]:
    """Patch modified SubChunks (0x2F) and BlockEntities (0x31) in db_dir via WAL WriteBatch."""
    rx0, ry0, rz0 = replace_bounds[0]
    rx1, ry1, rz1 = replace_bounds[1]
    tx, ty, tz = target_mc

    # Map world coordinate -> (block_id, states, waterlogged, block_entity)
    placed_world: dict[tuple[int, int, int], tuple[str, TagCompound, bool, TagCompound | None]] = {}
    for v in voxels:
        wx = tx + int(v.bx)
        wy = ty + int(v.bz)
        wz = tz - int(v.by)
        placed_world[(wx, wy, wz)] = (v.block_id, v.states, v.waterlogged, v.block_entity)

    # Compute full affected bounds = union(replace_bounds, placed_world)
    all_xs = [rx0, rx1] + [p[0] for p in placed_world]
    all_ys = [ry0, ry1] + [p[1] for p in placed_world]
    all_zs = [rz0, rz1] + [p[2] for p in placed_world]
    ax0, ax1 = min(all_xs), max(all_xs)
    ay0, ay1 = min(all_ys), max(all_ys)
    az0, az1 = min(all_zs), max(all_zs)

    cx0, cx1 = ax0 >> 4, ax1 >> 4
    cz0, cz1 = az0 >> 4, az1 >> 4
    sy0, sy1 = ay0 >> 4, ay1 >> 4

    prefixes = {_chunk_prefix(cx, cz, dimension) for cx in range(cx0, cx1 + 1) for cz in range(cz0, cz1 + 1)}
    ldb = BedrockLevelDB(db_dir)
    existing_kv = ldb.get_keys_by_prefixes(prefixes)

    air_comp = TagCompound(
        {
            "name": TagString("minecraft:air"),
            "states": TagCompound({}),
            "version": TagInt(BLOCK_SERIALIZATION_VERSION),
        }
    )
    water_comp = TagCompound(
        {
            "name": TagString("minecraft:water"),
            "states": TagCompound({"liquid_depth": TagInt(0)}),
            "version": TagInt(BLOCK_SERIALIZATION_VERSION),
        }
    )

    puts: dict[bytes, bytes] = {}
    deletes: list[bytes] = []
    subchunks_written = 0
    be_written = 0

    for cx in range(cx0, cx1 + 1):
        for cz in range(cz0, cz1 + 1):
            cpref = _chunk_prefix(cx, cz, dimension)

            # 1. Update SubChunks touched by replace_bounds or placed_world
            for sy in range(sy0, sy1 + 1):
                if sy < -128 or sy > 127:
                    continue
                skey = cpref + bytes((_TAG_SUBCHUNK,)) + struct.pack("<b", sy)
                sraw = existing_kv.get(skey)
                if sraw:
                    layers = decode_subchunk(sraw)
                    l0_idx, l0_pal = layers[0]
                    l1_idx, l1_pal = layers[1] if len(layers) >= 2 else ([0] * 4096, [clone_nbt_compound(air_comp)])
                else:
                    l0_idx, l0_pal = [0] * 4096, [clone_nbt_compound(air_comp)]
                    l1_idx, l1_pal = [0] * 4096, [clone_nbt_compound(air_comp)]

                l0_lookup = {(str(e["name"].value), canonical_tag_key(e.get("states", TagCompound({})))): i for i, e in enumerate(l0_pal)}
                l1_lookup = {(str(e["name"].value), canonical_tag_key(e.get("states", TagCompound({})))): i for i, e in enumerate(l1_pal)}

                def get_pal_idx(pal: list[TagCompound], lookup: dict, bid: str, states: TagCompound) -> int:
                    k = (bid, canonical_tag_key(states))
                    idx = lookup.get(k)
                    if idx is None:
                        idx = len(pal)
                        pal.append(
                            TagCompound(
                                {
                                    "name": TagString(bid),
                                    "states": clone_nbt_compound(states),
                                    "version": TagInt(BLOCK_SERIALIZATION_VERSION),
                                }
                            )
                        )
                        lookup[k] = idx
                    return idx

                dirty = False
                has_water = any(str(e["name"].value) != "minecraft:air" for e in l1_pal)

                for lx in range(16):
                    wx = (cx << 4) + lx
                    if wx < ax0 or wx > ax1:
                        continue
                    for lz in range(16):
                        wz = (cz << 4) + lz
                        if wz < az0 or wz > az1:
                            continue
                        for ly in range(16):
                            wy = (sy << 4) + ly
                            if wy < ay0 or wy > ay1:
                                continue
                            in_replace = rx0 <= wx <= rx1 and ry0 <= wy <= ry1 and rz0 <= wz <= rz1
                            entry = placed_world.get((wx, wy, wz))
                            if entry is None and not in_replace:
                                continue

                            sidx = subchunk_block_index(lx, ly, lz)
                            if entry is not None:
                                bid, states, wl, _be = entry
                                l0_idx[sidx] = get_pal_idx(l0_pal, l0_lookup, bid, states)
                                if wl:
                                    l1_idx[sidx] = get_pal_idx(
                                        l1_pal, l1_lookup, "minecraft:water", TagCompound({"liquid_depth": TagInt(0)})
                                    )
                                    has_water = True
                                else:
                                    l1_idx[sidx] = get_pal_idx(l1_pal, l1_lookup, "minecraft:air", TagCompound({}))
                            else:
                                l0_idx[sidx] = get_pal_idx(l0_pal, l0_lookup, "minecraft:air", TagCompound({}))
                                l1_idx[sidx] = get_pal_idx(l1_pal, l1_lookup, "minecraft:air", TagCompound({}))
                            dirty = True

                if dirty:
                    out_layers = [(l0_idx, l0_pal)]
                    if has_water:
                        out_layers.append((l1_idx, l1_pal))
                    puts[skey] = encode_subchunk_v9(sy, out_layers)
                    subchunks_written += 1

            # 2. Update BlockEntities (0x31): keep untouched BEs outside replace_bounds, merge updated BEs inside/added
            be_key = cpref + bytes((_TAG_BLOCK_ENTITY,))
            be_raw = existing_kv.get(be_key)
            existing_bes = decode_chunk_block_entities(be_raw) if be_raw else {}

            merged_bes: dict[tuple[int, int, int], TagCompound] = {}
            for pos_xyz, comp in existing_bes.items():
                bx_w, by_w, bz_w = pos_xyz
                in_replace = rx0 <= bx_w <= rx1 and ry0 <= by_w <= ry1 and rz0 <= bz_w <= rz1
                if not in_replace and pos_xyz not in placed_world:
                    merged_bes[pos_xyz] = comp

            for (wx, wy, wz), (_bid, _st, _wl, be) in placed_world.items():
                if (wx >> 4) != cx or (wz >> 4) != cz or be is None:
                    continue
                cloned = clone_nbt_compound(be)
                old_x = int(cloned["x"].value) if "x" in cloned else wx
                old_z = int(cloned["z"].value) if "z" in cloned else wz
                dx, dz = wx - old_x, wz - old_z
                cloned["x"] = TagInt(wx)
                cloned["y"] = TagInt(wy)
                cloned["z"] = TagInt(wz)
                if "pairx" in cloned and "pairz" in cloned:
                    new_px = int(cloned["pairx"].value) + dx
                    new_pz = int(cloned["pairz"].value) + dz
                    if (new_px, wy, new_pz) in placed_world and "chest" in placed_world[(new_px, wy, new_pz)][0]:
                        cloned["pairx"] = TagInt(new_px)
                        cloned["pairz"] = TagInt(new_pz)
                    else:
                        cloned.value.pop("pairx", None)
                        cloned.value.pop("pairz", None)
                        cloned.value.pop("pairlead", None)
                merged_bes[(wx, wy, wz)] = cloned
                be_written += 1

            if merged_bes:
                puts[be_key] = encode_chunk_block_entities(merged_bes.values())
            elif be_raw is not None:
                deletes.append(be_key)

    ops_written = ldb.write_batch(puts, deletes)
    return ops_written, subchunks_written, be_written


def patch_world_region(
    target_path: str | Path,
    voxels: Iterable[PlacedVoxel],
    target_mc: tuple[int, int, int],
    replace_bounds: tuple[tuple[int, int, int], tuple[int, int, int]],
    dimension: int = 0,
) -> tuple[int, int, int]:
    """Patch edited blocks and restored BlockEntities directly into a Bedrock world folder or .mcworld file."""
    dst = Path(target_path)
    if not dst.exists():
        raise FileNotFoundError(f"Target Bedrock world does not exist: {dst}")

    if dst.is_dir():
        db_dir = dst if dst.name.lower() == "db" else dst / "db"
        return _patch_db_dir_in_place(db_dir, voxels, target_mc, replace_bounds, dimension=dimension)

    if dst.suffix.lower() in (".mcworld", ".zip"):
        with tempfile.TemporaryDirectory(prefix="offsite_patch_") as td:
            td_path = Path(td)
            with zipfile.ZipFile(dst, "r") as zf:
                zf.extractall(td_path)
            world_root = _locate_db_dir_in_extracted(td_path)
            stats = _patch_db_dir_in_place(world_root / "db", voxels, target_mc, replace_bounds, dimension=dimension)
            tmp_zip = dst.with_suffix(dst.suffix + ".tmp")
            with zipfile.ZipFile(tmp_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zout:
                for p in sorted(td_path.rglob("*")):
                    if p.is_file():
                        arc = str(p.relative_to(td_path)).replace("\\", "/")
                        zout.write(p, arc)
            shutil.move(str(tmp_zip), str(dst))
            return stats

    raise ValueError(f"Direct world patching requires a Bedrock world folder or .mcworld archive, got: {dst}")
