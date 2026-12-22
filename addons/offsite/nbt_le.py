"""Pure-Python Little-Endian Named Binary Tag (NBT) encoder and decoder for Minecraft Bedrock."""

from __future__ import annotations

import struct
from typing import Any, Iterator

TAG_END = 0
TAG_BYTE = 1
TAG_SHORT = 2
TAG_INT = 3
TAG_LONG = 4
TAG_FLOAT = 5
TAG_DOUBLE = 6
TAG_BYTE_ARRAY = 7
TAG_STRING = 8
TAG_LIST = 9
TAG_COMPOUND = 10
TAG_INT_ARRAY = 11
TAG_LONG_ARRAY = 12


class TagBase:
    """Base class for strongly typed Bedrock NBT tags."""

    tag_id: int = -1

    def encode_payload(self, out: bytearray) -> None:
        raise NotImplementedError


class TagByte(TagBase):
    tag_id = TAG_BYTE

    def __init__(self, value: int | bool) -> None:
        self.value = int(value)
        if not -128 <= self.value <= 127:
            raise ValueError(f"TagByte out of signed 8-bit range: {self.value}")

    def encode_payload(self, out: bytearray) -> None:
        out.extend(struct.pack("<b", self.value))

    def __eq__(self, other: object) -> bool:
        return isinstance(other, TagByte) and self.value == other.value

    def __repr__(self) -> str:
        return f"TagByte({self.value})"


class TagShort(TagBase):
    tag_id = TAG_SHORT

    def __init__(self, value: int) -> None:
        self.value = int(value)
        if not -32768 <= self.value <= 32767:
            raise ValueError(f"TagShort out of signed 16-bit range: {self.value}")

    def encode_payload(self, out: bytearray) -> None:
        out.extend(struct.pack("<h", self.value))

    def __eq__(self, other: object) -> bool:
        return isinstance(other, TagShort) and self.value == other.value

    def __repr__(self) -> str:
        return f"TagShort({self.value})"


class TagInt(TagBase):
    tag_id = TAG_INT

    def __init__(self, value: int) -> None:
        self.value = int(value)
        if not -2147483648 <= self.value <= 2147483647:
            raise ValueError(f"TagInt out of signed 32-bit range: {self.value}")

    def encode_payload(self, out: bytearray) -> None:
        out.extend(struct.pack("<i", self.value))

    def __eq__(self, other: object) -> bool:
        return isinstance(other, TagInt) and self.value == other.value

    def __repr__(self) -> str:
        return f"TagInt({self.value})"


class TagLong(TagBase):
    tag_id = TAG_LONG

    def __init__(self, value: int) -> None:
        self.value = int(value)

    def encode_payload(self, out: bytearray) -> None:
        out.extend(struct.pack("<q", self.value))

    def __eq__(self, other: object) -> bool:
        return isinstance(other, TagLong) and self.value == other.value

    def __repr__(self) -> str:
        return f"TagLong({self.value})"


class TagFloat(TagBase):
    tag_id = TAG_FLOAT

    def __init__(self, value: float) -> None:
        self.value = float(value)

    def encode_payload(self, out: bytearray) -> None:
        out.extend(struct.pack("<f", self.value))

    def __eq__(self, other: object) -> bool:
        return isinstance(other, TagFloat) and self.value == other.value

    def __repr__(self) -> str:
        return f"TagFloat({self.value})"


class TagDouble(TagBase):
    tag_id = TAG_DOUBLE

    def __init__(self, value: float) -> None:
        self.value = float(value)

    def encode_payload(self, out: bytearray) -> None:
        out.extend(struct.pack("<d", self.value))

    def __eq__(self, other: object) -> bool:
        return isinstance(other, TagDouble) and self.value == other.value

    def __repr__(self) -> str:
        return f"TagDouble({self.value})"


class TagByteArray(TagBase):
    tag_id = TAG_BYTE_ARRAY

    def __init__(self, value: bytes | bytearray) -> None:
        self.value = bytes(value)

    def encode_payload(self, out: bytearray) -> None:
        out.extend(struct.pack("<i", len(self.value)))
        out.extend(self.value)

    def __eq__(self, other: object) -> bool:
        return isinstance(other, TagByteArray) and self.value == other.value

    def __repr__(self) -> str:
        return f"TagByteArray(len={len(self.value)})"


class TagString(TagBase):
    tag_id = TAG_STRING

    def __init__(self, value: str) -> None:
        self.value = str(value)

    def encode_payload(self, out: bytearray) -> None:
        encoded = self.value.encode("utf-8")
        if len(encoded) > 0xFFFF:
            raise ValueError(f"TagString UTF-8 length exceeds 65535 bytes: {len(encoded)}")
        out.extend(struct.pack("<H", len(encoded)))
        out.extend(encoded)

    def __eq__(self, other: object) -> bool:
        return isinstance(other, TagString) and self.value == other.value

    def __repr__(self) -> str:
        return f"TagString({self.value!r})"


class TagList(TagBase):
    tag_id = TAG_LIST

    def __init__(self, elem_tag_id: int, items: list[Any]) -> None:
        self.elem_tag_id = int(elem_tag_id)
        self.items = list(items)

    def encode_payload(self, out: bytearray) -> None:
        count = len(self.items)
        if count == 0:
            out.extend(struct.pack("<Bi", self.elem_tag_id, 0))
            return

        if self.elem_tag_id == TAG_INT:
            if isinstance(self.items[0], TagInt):
                raw_ints = [item.value for item in self.items]
            else:
                raw_ints = [int(item) for item in self.items]
            out.extend(struct.pack(f"<Bi{count}i", TAG_INT, count, *raw_ints))
            return

        out.extend(struct.pack("<Bi", self.elem_tag_id, count))
        for item in self.items:
            if not isinstance(item, TagBase) or item.tag_id != self.elem_tag_id:
                raise TypeError(
                    f"TagList expected element tag_id={self.elem_tag_id}, got {type(item).__name__}"
                )
            item.encode_payload(out)

    def __len__(self) -> int:
        return len(self.items)

    def __getitem__(self, index: int) -> Any:
        return self.items[index]

    def __iter__(self) -> Iterator[Any]:
        return iter(self.items)

    def __eq__(self, other: object) -> bool:
        return (
            isinstance(other, TagList)
            and self.elem_tag_id == other.elem_tag_id
            and self.items == other.items
        )

    def __repr__(self) -> str:
        return f"TagList(elem_tag_id={self.elem_tag_id}, len={len(self.items)})"


class TagCompound(TagBase):
    tag_id = TAG_COMPOUND

    def __init__(self, mapping: dict[str, TagBase] | None = None) -> None:
        self.value: dict[str, TagBase] = dict(mapping) if mapping else {}

    def encode_payload(self, out: bytearray) -> None:
        for key, tag in self.value.items():
            if not isinstance(tag, TagBase):
                raise TypeError(f"Compound entry '{key}' must be a TagBase, got {type(tag).__name__}")
            key_bytes = key.encode("utf-8")
            if len(key_bytes) > 0xFFFF:
                raise ValueError(f"Compound key exceeds 65535 UTF-8 bytes: {key!r}")
            out.extend(struct.pack("<BH", tag.tag_id, len(key_bytes)))
            out.extend(key_bytes)
            tag.encode_payload(out)
        out.append(TAG_END)

    def __getitem__(self, key: str) -> TagBase:
        return self.value[key]

    def __setitem__(self, key: str, val: TagBase) -> None:
        self.value[key] = val

    def __contains__(self, key: object) -> bool:
        return key in self.value

    def __len__(self) -> int:
        return len(self.value)

    def items(self):
        return self.value.items()

    def keys(self):
        return self.value.keys()

    def get(self, key: str, default: Any = None) -> Any:
        return self.value.get(key, default)

    def __eq__(self, other: object) -> bool:
        return isinstance(other, TagCompound) and self.value == other.value

    def __repr__(self) -> str:
        return f"TagCompound({self.value!r})"


class TagIntArray(TagBase):
    tag_id = TAG_INT_ARRAY

    def __init__(self, values: list[int]) -> None:
        self.value = [int(v) for v in values]

    def encode_payload(self, out: bytearray) -> None:
        count = len(self.value)
        out.extend(struct.pack(f"<i{count}i", count, *self.value))

    def __eq__(self, other: object) -> bool:
        return isinstance(other, TagIntArray) and self.value == other.value

    def __repr__(self) -> str:
        return f"TagIntArray(len={len(self.value)})"


class TagLongArray(TagBase):
    tag_id = TAG_LONG_ARRAY

    def __init__(self, values: list[int]) -> None:
        self.value = [int(v) for v in values]

    def encode_payload(self, out: bytearray) -> None:
        count = len(self.value)
        out.extend(struct.pack(f"<i{count}q", count, *self.value))

    def __eq__(self, other: object) -> bool:
        return isinstance(other, TagLongArray) and self.value == other.value

    def __repr__(self) -> str:
        return f"TagLongArray(len={len(self.value)})"


def canonical_tag_key(tag: TagBase) -> Any:
    """Return a hashable canonical representation of any TagBase for deduplication."""
    if isinstance(tag, (TagByte, TagShort, TagInt, TagLong, TagFloat, TagDouble, TagString, TagByteArray)):
        return (tag.tag_id, tag.value)
    if isinstance(tag, (TagIntArray, TagLongArray)):
        return (tag.tag_id, tuple(tag.value))
    if isinstance(tag, TagList):
        if tag.elem_tag_id == TAG_INT:
            vals = tuple(int(x.value if isinstance(x, TagInt) else x) for x in tag.items)
            return (TAG_LIST, TAG_INT, vals)
        return (TAG_LIST, tag.elem_tag_id, tuple(canonical_tag_key(x) for x in tag.items))
    if isinstance(tag, TagCompound):
        return (
            TAG_COMPOUND,
            tuple((k, canonical_tag_key(v)) for k, v in sorted(tag.value.items())),
        )
    raise TypeError(f"Unsupported NBT tag type: {type(tag).__name__}")


def dumps_nbt_le(root: TagCompound, root_name: str = "") -> bytes:
    """Serialize a root TagCompound into uncompressed Little-Endian Bedrock NBT bytes."""
    if not isinstance(root, TagCompound):
        raise TypeError("Root NBT tag must be a TagCompound")
    out = bytearray()
    name_bytes = root_name.encode("utf-8")
    out.extend(struct.pack("<BH", TAG_COMPOUND, len(name_bytes)))
    out.extend(name_bytes)
    root.encode_payload(out)
    return bytes(out)


class _NbtReader:
    def __init__(self, data: bytes) -> None:
        self._buf = memoryview(data)
        self._pos = 0
        self._len = len(data)

    def _read_fmt(self, fmt: str) -> tuple[Any, ...]:
        size = struct.calcsize(fmt)
        if self._pos + size > self._len:
            raise ValueError(f"Unexpected EOF at byte {self._pos} (need {size} bytes)")
        vals = struct.unpack_from(fmt, self._buf, self._pos)
        self._pos += size
        return vals

    def _read_bytes(self, length: int) -> bytes:
        if length < 0 or self._pos + length > self._len:
            raise ValueError(f"Invalid byte slice length {length} at offset {self._pos}")
        chunk = bytes(self._buf[self._pos : self._pos + length])
        self._pos += length
        return chunk

    def read_string_payload(self) -> str:
        (length,) = self._read_fmt("<H")
        return self._read_bytes(length).decode("utf-8")

    def read_payload(self, tag_id: int) -> TagBase:
        if tag_id == TAG_BYTE:
            return TagByte(self._read_fmt("<b")[0])
        if tag_id == TAG_SHORT:
            return TagShort(self._read_fmt("<h")[0])
        if tag_id == TAG_INT:
            return TagInt(self._read_fmt("<i")[0])
        if tag_id == TAG_LONG:
            return TagLong(self._read_fmt("<q")[0])
        if tag_id == TAG_FLOAT:
            return TagFloat(self._read_fmt("<f")[0])
        if tag_id == TAG_DOUBLE:
            return TagDouble(self._read_fmt("<d")[0])
        if tag_id == TAG_BYTE_ARRAY:
            (length,) = self._read_fmt("<i")
            return TagByteArray(self._read_bytes(length))
        if tag_id == TAG_STRING:
            return TagString(self.read_string_payload())
        if tag_id == TAG_LIST:
            elem_id, count = self._read_fmt("<Bi")
            if count < 0:
                raise ValueError(f"Negative TagList count: {count}")
            if elem_id == TAG_INT:
                vals = list(self._read_fmt(f"<{count}i")) if count > 0 else []
                return TagList(TAG_INT, [TagInt(v) for v in vals])
            items = [self.read_payload(elem_id) for _ in range(count)]
            return TagList(elem_id, items)
        if tag_id == TAG_COMPOUND:
            entries: dict[str, TagBase] = {}
            while True:
                (child_id,) = self._read_fmt("<B")
                if child_id == TAG_END:
                    break
                name = self.read_string_payload()
                entries[name] = self.read_payload(child_id)
            return TagCompound(entries)
        if tag_id == TAG_INT_ARRAY:
            (count,) = self._read_fmt("<i")
            vals = list(self._read_fmt(f"<{count}i")) if count > 0 else []
            return TagIntArray(vals)
        if tag_id == TAG_LONG_ARRAY:
            (count,) = self._read_fmt("<i")
            vals = list(self._read_fmt(f"<{count}q")) if count > 0 else []
            return TagLongArray(vals)
        raise ValueError(f"Unknown NBT tag id {tag_id} at offset {self._pos}")


def loads_nbt_le_at(data: bytes | memoryview, offset: int = 0) -> tuple[str, TagCompound, int]:
    """Decode one uncompressed Little-Endian Bedrock NBT root compound starting at offset."""
    reader = _NbtReader(data)
    reader._pos = int(offset)
    (root_id,) = reader._read_fmt("<B")
    if root_id != TAG_COMPOUND:
        raise ValueError(f"Expected root TAG_Compound (10) at offset {offset}, got {root_id}")
    root_name = reader.read_string_payload()
    root_payload = reader.read_payload(TAG_COMPOUND)
    assert isinstance(root_payload, TagCompound)
    return root_name, root_payload, reader._pos


def loads_nbt_le_sequence(data: bytes | memoryview) -> list[TagCompound]:
    """Decode zero or more concatenated Little-Endian root NBT compounds (e.g. Bedrock BlockEntity tag 0x31)."""
    out: list[TagCompound] = []
    pos = 0
    total = len(data)
    while pos < total:
        _name, comp, pos = loads_nbt_le_at(data, pos)
        out.append(comp)
    return out


def loads_nbt_le(data: bytes) -> tuple[str, TagCompound]:
    """Decode uncompressed Little-Endian Bedrock NBT bytes into (root_name, TagCompound)."""
    root_name, root_payload, end_pos = loads_nbt_le_at(data, 0)
    if end_pos != len(data):
        raise ValueError(
            f"Trailing {len(data) - end_pos} unparsed byte(s) after root NBT compound"
        )
    return root_name, root_payload


def clone_nbt_compound(comp: TagCompound) -> TagCompound:
    """Deep-clone a TagCompound via lossless Little-Endian NBT round-trip."""
    return loads_nbt_le(dumps_nbt_le(comp, root_name=""))[1]
