"""1:1 Minecraft Bedrock BaseRailBlock / RailState connection solver and live Blender rail synchronizer."""

from __future__ import annotations

import math
from contextlib import contextmanager
from dataclasses import dataclass, replace

from mathutils import Matrix, Vector

# Exact Bedrock Edition railroad block IDs (verified against Mojang 1.26.70 mojang-blocks.json)
RAIL_BLOCK_IDS: frozenset[str] = frozenset(
    {
        "minecraft:rail",
        "minecraft:golden_rail",
        "minecraft:detector_rail",
        "minecraft:activator_rail",
    }
)
CURVABLE_RAIL_IDS: frozenset[str] = frozenset({"minecraft:rail"})
POWERABLE_DATA_BIT_RAIL_IDS: frozenset[str] = frozenset(
    {
        "minecraft:golden_rail",
        "minecraft:detector_rail",
        "minecraft:activator_rail",
    }
)

# Exact Bedrock rail_direction integer values (0..9)
RAIL_NORTH_SOUTH = 0
RAIL_EAST_WEST = 1
RAIL_ASCENDING_EAST = 2
RAIL_ASCENDING_WEST = 3
RAIL_ASCENDING_NORTH = 4
RAIL_ASCENDING_SOUTH = 5
RAIL_SOUTH_EAST = 6
RAIL_SOUTH_WEST = 7
RAIL_NORTH_WEST = 8
RAIL_NORTH_EAST = 9

RAIL_DIRECTION_LABELS: dict[int, str] = {
    0: "Flat North-South (0)",
    1: "Flat East-West (1)",
    2: "Ascending East (2)",
    3: "Ascending West (3)",
    4: "Ascending North (4)",
    5: "Ascending South (5)",
    6: "Curved South-East (6)",
    7: "Curved South-West (7)",
    8: "Curved North-West (8)",
    9: "Curved North-East (9)",
}

# Variant codes stored in POINT INT attribute `offsite_rmeta = (variant_id << 1) | int(powered)`
RAIL_VARIANT_FLAT = 0
RAIL_VARIANT_SLOPE = 1
RAIL_VARIANT_CURVE = 2

VARIANT_STR_TO_INT = {"FLAT": 0, "SLOPE": 1, "CURVE": 2}
VARIANT_INT_TO_STR = {0: "FLAT", 1: "SLOPE", 2: "CURVE"}

# Blender coordinate deltas matching Offsite's right-handed mapping (+X=East, +Y=North/-Z_mc, +Z=Up/+Y_mc)
DIR_NORTH = (0, 1)
DIR_SOUTH = (0, -1)
DIR_EAST = (1, 0)
DIR_WEST = (-1, 0)


def is_rail_block_id(block_id: str) -> bool:
    return block_id in RAIL_BLOCK_IDS


def can_rail_curve(block_id: str) -> bool:
    return block_id in CURVABLE_RAIL_IDS


def rail_direction_to_variant_and_euler(rail_dir: int) -> tuple[str, tuple[float, float, float]]:
    """Map Bedrock rail_direction (0..9) to 3D mesh variant ('FLAT'|'SLOPE'|'CURVE') and Blender XYZ Euler."""
    d = max(0, min(9, int(rail_dir)))
    if d == RAIL_NORTH_SOUTH:
        return "FLAT", (0.0, 0.0, 0.0)
    if d == RAIL_EAST_WEST:
        return "FLAT", (0.0, 0.0, -math.pi * 0.5)
    if d == RAIL_ASCENDING_EAST:
        return "SLOPE", (0.0, 0.0, -math.pi * 0.5)
    if d == RAIL_ASCENDING_WEST:
        return "SLOPE", (0.0, 0.0, math.pi * 0.5)
    if d == RAIL_ASCENDING_NORTH:
        return "SLOPE", (0.0, 0.0, 0.0)
    if d == RAIL_ASCENDING_SOUTH:
        return "SLOPE", (0.0, 0.0, math.pi)
    if d == RAIL_SOUTH_EAST:
        return "CURVE", (0.0, 0.0, 0.0)
    if d == RAIL_SOUTH_WEST:
        return "CURVE", (0.0, 0.0, -math.pi * 0.5)
    if d == RAIL_NORTH_WEST:
        return "CURVE", (0.0, 0.0, math.pi)
    return "CURVE", (0.0, 0.0, math.pi * 0.5)  # RAIL_NORTH_EAST


def _cardinal_letter(vec: Vector) -> str:
    if abs(vec.y) >= abs(vec.x):
        return "N" if vec.y >= 0.0 else "S"
    return "E" if vec.x >= 0.0 else "W"


def extract_rail_direction_from_matrix(can_curve: bool, variant_id: int, rot3: Matrix) -> int:
    """Recover exact Bedrock rail_direction (0..9) from an evaluated 3x3 rotation/reflection matrix."""
    if variant_id == RAIL_VARIANT_CURVE and can_curve:
        # Canonical unrotated CURVE mesh (rail_normal_turned.png) connects South (-Y) and East (+X)
        d1 = _cardinal_letter(rot3 @ Vector((0.0, -1.0, 0.0)))
        d2 = _cardinal_letter(rot3 @ Vector((1.0, 0.0, 0.0)))
        pair = frozenset((d1, d2))
        if pair == frozenset(("S", "E")):
            return RAIL_SOUTH_EAST
        if pair == frozenset(("S", "W")):
            return RAIL_SOUTH_WEST
        if pair == frozenset(("N", "W")):
            return RAIL_NORTH_WEST
        if pair == frozenset(("N", "E")):
            return RAIL_NORTH_EAST
        return RAIL_SOUTH_EAST

    if variant_id == RAIL_VARIANT_SLOPE:
        # Canonical unrotated SLOPE mesh climbs toward North (+Y)
        climb = _cardinal_letter(rot3 @ Vector((0.0, 1.0, 0.0)))
        return {
            "E": RAIL_ASCENDING_EAST,
            "W": RAIL_ASCENDING_WEST,
            "N": RAIL_ASCENDING_NORTH,
            "S": RAIL_ASCENDING_SOUTH,
        }[climb]

    # FLAT: canonical unrotated track runs North-South along local Y
    axis = rot3 @ Vector((0.0, 1.0, 0.0))
    return RAIL_NORTH_SOUTH if abs(axis.y) >= abs(axis.x) else RAIL_EAST_WEST


def connections_for_direction(pos: tuple[int, int, int], rail_dir: int) -> list[tuple[int, int, int]]:
    """Return the exact 2 connected target voxel positions for rail_dir (0..9) — 1:1 with MC RailState.updateConnections."""
    x, y, z = pos
    d = int(rail_dir)
    if d == RAIL_NORTH_SOUTH:
        return [(x, y + 1, z), (x, y - 1, z)]
    if d == RAIL_EAST_WEST:
        return [(x - 1, y, z), (x + 1, y, z)]
    if d == RAIL_ASCENDING_EAST:
        return [(x - 1, y, z), (x + 1, y, z + 1)]
    if d == RAIL_ASCENDING_WEST:
        return [(x - 1, y, z + 1), (x + 1, y, z)]
    if d == RAIL_ASCENDING_NORTH:
        return [(x, y + 1, z + 1), (x, y - 1, z)]
    if d == RAIL_ASCENDING_SOUTH:
        return [(x, y + 1, z), (x, y - 1, z + 1)]
    if d == RAIL_SOUTH_EAST:
        return [(x + 1, y, z), (x, y - 1, z)]
    if d == RAIL_SOUTH_WEST:
        return [(x - 1, y, z), (x, y - 1, z)]
    if d == RAIL_NORTH_WEST:
        return [(x - 1, y, z), (x, y + 1, z)]
    if d == RAIL_NORTH_EAST:
        return [(x + 1, y, z), (x, y + 1, z)]
    return [(x, y + 1, z), (x, y - 1, z)]


@dataclass
class RailNode:
    pos: tuple[int, int, int]
    block_id: str
    rail_dir: int = 0
    powered: bool = False
    locked: bool = False
    is_virtual: bool = False

    @property
    def can_curve(self) -> bool:
        return self.block_id in CURVABLE_RAIL_IDS


class RailWorld:
    """Pure-Python 1:1 reproduction of Minecraft's BaseRailBlock / RailState network solver."""

    def __init__(self, nodes: dict[tuple[int, int, int], RailNode] | None = None) -> None:
        self.rails: dict[tuple[int, int, int], RailNode] = dict(nodes) if nodes else {}

    def find_rail_in_column(self, nx: int, ny: int, ref_bz: int) -> RailNode | None:
        """Exact RailState.getRail check order: same elevation -> +1 UP -> -1 DOWN."""
        for dz in (0, 1, -1):
            node = self.rails.get((nx, ny, ref_bz + dz))
            if node is not None:
                return node
        return None

    @staticmethod
    def has_horizontal_connection(node: RailNode, target_pos: tuple[int, int, int]) -> bool:
        """Exact RailState.hasConnection: compares horizontal (X, Y_blender) so flat<->slope handshakes match."""
        tx, ty = target_pos[0], target_pos[1]
        for cx, cy, _cz in connections_for_direction(node.pos, node.rail_dir):
            if cx == tx and cy == ty:
                return True
        return False

    def active_mutual_connections(self, node: RailNode) -> list[RailNode]:
        """Exact RailState.removeSoftConnections: keep only live rail neighbors that point back horizontally."""
        bx, by, bz = node.pos
        mutual: list[RailNode] = []
        seen_xy: set[tuple[int, int]] = set()
        for cx, cy, _cz in connections_for_direction(node.pos, node.rail_dir):
            if (cx, cy) in seen_xy:
                continue
            nbr = self.find_rail_in_column(cx, cy, bz)
            if nbr is not None and self.has_horizontal_connection(nbr, (bx, by, bz)):
                mutual.append(nbr)
                seen_xy.add((cx, cy))
        return mutual

    def can_connect_to(self, target: RailNode, requester: RailNode) -> bool:
        """Exact RailState.canConnectTo: True if already pointing at requester or has < 2 live mutual connections."""
        if self.has_horizontal_connection(target, requester.pos):
            return True
        if target.locked and not target.is_virtual:
            return False
        return len(self.active_mutual_connections(target)) < 2

    def _promote_slope(
        self,
        pos: tuple[int, int, int],
        shape: int,
        has_n: bool,
        has_s: bool,
        has_w: bool,
        has_e: bool,
    ) -> int:
        bx, by, bz = pos
        if shape == RAIL_NORTH_SOUTH:
            if has_n and (bx, by + 1, bz + 1) in self.rails:
                return RAIL_ASCENDING_NORTH
            if has_s and (bx, by - 1, bz + 1) in self.rails:
                return RAIL_ASCENDING_SOUTH
        elif shape == RAIL_EAST_WEST:
            if has_e and (bx + 1, by, bz + 1) in self.rails:
                return RAIL_ASCENDING_EAST
            if has_w and (bx - 1, by, bz + 1) in self.rails:
                return RAIL_ASCENDING_WEST
        return shape

    def connect_to(self, neighbor: RailNode, source: RailNode) -> None:
        """Exact 1:1 reproduction of RailState.connectTo(other)."""
        if neighbor.locked or neighbor.is_virtual:
            return
        bx, by, bz = neighbor.pos
        conns = [
            n.pos
            for n in self.active_mutual_connections(neighbor)
            if (n.pos[0], n.pos[1]) != (source.pos[0], source.pos[1])
        ]
        conns.append(source.pos)

        n = any(c[0] == bx and c[1] == by + 1 for c in conns)
        s = any(c[0] == bx and c[1] == by - 1 for c in conns)
        w = any(c[0] == bx - 1 and c[1] == by for c in conns)
        e = any(c[0] == bx + 1 and c[1] == by for c in conns)

        shape: int | None = None
        if n and s:
            shape = RAIL_NORTH_SOUTH
        if w and e:
            shape = RAIL_EAST_WEST
        if neighbor.can_curve:
            if s and e:
                shape = RAIL_SOUTH_EAST
            if s and w:
                shape = RAIL_SOUTH_WEST
            if n and w:
                shape = RAIL_NORTH_WEST
            if n and e:
                shape = RAIL_NORTH_EAST

        # Sequential `if` (NOT `elif`), matching vanilla RailState.connectTo so EW straight rails keep EW!
        if shape is None:
            if n or s:
                shape = RAIL_NORTH_SOUTH
            if w or e:
                shape = RAIL_EAST_WEST
        if shape is None:
            shape = RAIL_NORTH_SOUTH

        shape = self._promote_slope(neighbor.pos, shape, n, s, w, e)
        neighbor.rail_dir = shape

    def place_rail(
        self,
        pos: tuple[int, int, int],
        powered: bool | None = None,
        preferred_flat_dir: int | None = None,
    ) -> int:
        """Exact 1:1 reproduction of RailState.place(powered, initialPlacement)."""
        node = self.rails.get(pos)
        if node is None:
            return RAIL_NORTH_SOUTH
        if node.locked:
            return node.rail_dir

        if powered is not None:
            node.powered = bool(powered)
        is_powered = node.powered
        bx, by, bz = pos

        rn = self.find_rail_in_column(bx, by + 1, bz)
        rs = self.find_rail_in_column(bx, by - 1, bz)
        rw = self.find_rail_in_column(bx - 1, by, bz)
        re = self.find_rail_in_column(bx + 1, by, bz)

        n = rn is not None and self.can_connect_to(rn, node)
        s = rs is not None and self.can_connect_to(rs, node)
        w = rw is not None and self.can_connect_to(rw, node)
        e = re is not None and self.can_connect_to(re, node)

        ns = n or s
        ew = w or e
        shape: int | None = None

        if ns and not ew:
            shape = RAIL_NORTH_SOUTH
        if ew and not ns:
            shape = RAIL_EAST_WEST

        if node.can_curve:
            if s and e and not n and not w:
                shape = RAIL_SOUTH_EAST
            if s and w and not n and not e:
                shape = RAIL_SOUTH_WEST
            if n and w and not s and not e:
                shape = RAIL_NORTH_WEST
            if n and e and not s and not w:
                shape = RAIL_NORTH_EAST

        if shape is None and ns and ew:
            if node.can_curve:
                if not is_powered:
                    # Default South-East Rule priority
                    if s and e:
                        shape = RAIL_SOUTH_EAST
                    elif s and w:
                        shape = RAIL_SOUTH_WEST
                    elif n and w:
                        shape = RAIL_NORTH_WEST
                    elif n and e:
                        shape = RAIL_NORTH_EAST
                else:
                    # Redstone-switched T-junction / 4-way opposite priority
                    if n and w:
                        shape = RAIL_NORTH_WEST
                    elif n and e:
                        shape = RAIL_NORTH_EAST
                    elif s and w:
                        shape = RAIL_SOUTH_WEST
                    elif s and e:
                        shape = RAIL_SOUTH_EAST
            else:
                if preferred_flat_dir in (RAIL_NORTH_SOUTH, RAIL_EAST_WEST):
                    shape = preferred_flat_dir
                elif node.rail_dir in (RAIL_EAST_WEST, RAIL_ASCENDING_EAST, RAIL_ASCENDING_WEST):
                    shape = RAIL_EAST_WEST
                else:
                    shape = RAIL_NORTH_SOUTH

        if shape is None:
            # Isolated rail (0 connectable neighbors): keep preferred flat direction (respects native Blender R key!)
            if preferred_flat_dir in (RAIL_NORTH_SOUTH, RAIL_EAST_WEST):
                shape = preferred_flat_dir
            elif node.rail_dir in (RAIL_EAST_WEST, RAIL_ASCENDING_EAST, RAIL_ASCENDING_WEST):
                shape = RAIL_EAST_WEST
            else:
                shape = RAIL_NORTH_SOUTH

        shape = self._promote_slope(pos, shape, n, s, w, e)
        if not node.can_curve and shape > 5:
            shape = RAIL_NORTH_SOUTH
        node.rail_dir = shape

        # Notify connected neighbors (1:1 with RailState.place loop calling connectTo)
        for cx, cy, _cz in connections_for_direction(pos, shape):
            nbr = self.find_rail_in_column(cx, cy, bz)
            if nbr is not None and self.can_connect_to(nbr, node):
                self.connect_to(nbr, node)

        return shape

    def refresh_neighbors_after_vacate(self, vacated_pos: tuple[int, int, int]) -> None:
        """Self-heal former neighbors when a rail is deleted (X) or dragged away (G) from vacated_pos."""
        vx, vy, vz = vacated_pos
        candidates: list[RailNode] = []
        for dx, dy in (DIR_NORTH, DIR_SOUTH, DIR_WEST, DIR_EAST):
            for dz in (0, 1, -1):
                nbr = self.rails.get((vx + dx, vy + dy, vz + dz))
                if nbr is not None and not nbr.locked:
                    if self.has_horizontal_connection(nbr, vacated_pos):
                        candidates.append(nbr)

        for nbr in candidates:
            surviving = self.active_mutual_connections(nbr)
            if len(surviving) == 1:
                # Re-align cleanly along the single surviving neighbor (e.g. L-corner straightens, broken slope flattens)
                other = surviving[0]
                bx, by, bz = nbr.pos
                n = other.pos[0] == bx and other.pos[1] == by + 1
                s = other.pos[0] == bx and other.pos[1] == by - 1
                w = other.pos[0] == bx - 1 and other.pos[1] == by
                e = other.pos[0] == bx + 1 and other.pos[1] == by
                shape = RAIL_NORTH_SOUTH if (n or s) else RAIL_EAST_WEST
                nbr.rail_dir = self._promote_slope(nbr.pos, shape, n, s, w, e)
            elif len(surviving) == 0:
                # Try re-connecting to any open neighbor, else flatten to NS/EW
                nbr.rail_dir = (
                    RAIL_EAST_WEST
                    if nbr.rail_dir in (RAIL_EAST_WEST, RAIL_ASCENDING_EAST, RAIL_ASCENDING_WEST)
                    else RAIL_NORTH_SOUTH
                )
                self.place_rail(nbr.pos, powered=nbr.powered, preferred_flat_dir=nbr.rail_dir)


# ---------------------------------------------------------------------------
# Live Blender Scene Synchronizer (Spawn, Move G, Duplicate Shift+D, Rotate R, Delete X, Power Switch)
# ---------------------------------------------------------------------------

# Maps scene.as_pointer() -> {obj.name: (block_id, (bx, by, bz), rail_dir, powered, locked, yaw_rad, mod_sig)}
_SCENE_RAIL_SNAPSHOT: dict[int, dict[str, tuple[str, tuple[int, int, int], int, bool, bool, float, tuple]]] = {}
_IS_SYNCING_RAILS: bool = False


def _modifier_signature(obj) -> tuple:
    if not obj.modifiers:
        return ()
    sig = []
    for m in obj.modifiers:
        if m.type == "NODES" and m.name == "OffsiteGlassCull":
            continue
        if m.type == "ARRAY":
            sig.append(
                (
                    "ARRAY",
                    int(m.count),
                    bool(m.use_relative_offset),
                    tuple(round(float(v), 3) for v in m.relative_offset_displace),
                    bool(m.use_constant_offset),
                    tuple(round(float(v), 3) for v in m.constant_offset_displace),
                    m.offset_object.name if m.offset_object else "",
                )
            )
        elif m.type == "MIRROR":
            sig.append(
                (
                    "MIRROR",
                    tuple(bool(v) for v in m.use_axis),
                    m.mirror_object.name if m.mirror_object else "",
                )
            )
        else:
            sig.append((m.type, m.name))
    return tuple(sig)


def _infer_array_rail_direction(obj) -> int | None:
    """If a single rail object has an Array modifier (count >= 2), derive its live flat/sloped direction from step 0->1."""
    if obj.offsite_block.rail_manual_lock:
        return None
    for m in obj.modifiers:
        if m.type != "ARRAY" or int(m.count) < 2:
            continue
        step = Vector((0.0, 0.0, 0.0))
        if m.use_constant_offset:
            step += obj.matrix_world.to_3x3() @ Vector(m.constant_offset_displace)
        if m.use_relative_offset:
            # Rail base XY span is 1.0 x 1.0 (Z span is 0.0625 flat / 1.0625 sloped)
            rel = Vector(m.relative_offset_displace)
            local_step = Vector((rel.x * 1.0, rel.y * 1.0, rel.z * 1.0))
            step += obj.matrix_world.to_3x3() @ local_step
        dx, dy, dz = round(step.x), round(step.y), round(step.z)
        if abs(dx) == 1 and dy == 0 and dz == 0:
            return RAIL_EAST_WEST
        if dx == 0 and abs(dy) == 1 and dz == 0:
            return RAIL_NORTH_SOUTH
        if (dx == 1 and dy == 0 and dz == 1) or (dx == -1 and dy == 0 and dz == -1):
            return RAIL_ASCENDING_EAST
        if (dx == -1 and dy == 0 and dz == 1) or (dx == 1 and dy == 0 and dz == -1):
            return RAIL_ASCENDING_WEST
        if (dx == 0 and dy == 1 and dz == 1) or (dx == 0 and dy == -1 and dz == -1):
            return RAIL_ASCENDING_NORTH
        if (dx == 0 and dy == -1 and dz == 1) or (dx == 0 and dy == 1 and dz == -1):
            return RAIL_ASCENDING_SOUTH
    return None


def _collect_virtual_modifier_rail_nodes(scene, live_rail_objs: dict[str, object]) -> dict[tuple[int, int, int], RailNode]:
    """Evaluate Array/Mirror/BlockGroup rail instances so newly placed rails connect seamlessly to modifier tracks."""
    import bpy

    from .nbt_le import TagByte, TagInt
    from .scene_grid import (
        _is_object_in_groups_library,
        collect_voxels_from_object,
        grid_round,
        is_offsite_group_object,
    )

    virtual_nodes: dict[tuple[int, int, int], RailNode] = {}
    ctx = bpy.context
    if ctx is None or ctx.scene != scene:
        return virtual_nodes

    mod_sources: list[object] = []
    editing_col = str(getattr(getattr(scene, "offsite", None), "editing_group_collection", "") or "")
    for obj in scene.objects:
        if obj.hide_viewport or _is_object_in_groups_library(obj):
            continue
        if is_offsite_group_object(obj):
            if editing_col and obj.offsite_block.group_collection_name == editing_col:
                continue
            mod_sources.append(obj)
        elif obj.name in live_rail_objs and len(obj.modifiers) > 0:
            mod_sources.append(obj)

    for obj in mod_sources:
        try:
            voxels = collect_voxels_from_object(ctx, obj)
        except Exception:
            continue
        base_pos = (grid_round(obj.location.x), grid_round(obj.location.y), grid_round(obj.location.z))
        for v in voxels:
            if not is_rail_block_id(v.block_id):
                continue
            pos = (v.bx, v.by, v.bz)
            if pos == base_pos and obj.name in live_rail_objs:
                continue  # Base object itself is already tracked in live_rail_objs
            rdir = 0
            pw = False
            if "rail_direction" in v.states and isinstance(v.states["rail_direction"], TagInt):
                rdir = int(v.states["rail_direction"].value)
            if "rail_data_bit" in v.states and isinstance(v.states["rail_data_bit"], TagByte):
                pw = bool(v.states["rail_data_bit"].value)
            virtual_nodes[pos] = RailNode(
                pos=pos,
                block_id=v.block_id,
                rail_dir=rdir,
                powered=pw,
                locked=True,
                is_virtual=True,
            )
    return virtual_nodes


def _angle_diff(a: float, b: float) -> float:
    d = (a - b + math.pi) % (2.0 * math.pi) - math.pi
    return abs(d)


def _preferred_flat_from_yaw(yaw: float) -> int:
    return RAIL_NORTH_SOUTH if abs(math.cos(yaw)) >= abs(math.sin(yaw)) else RAIL_EAST_WEST


def apply_rail_visual(
    scene,
    obj,
    rail_dir: int,
    powered: bool,
    clear_stale_raw: bool = True,
    preserve_object_rotation: bool = False,
) -> None:
    """Sync a Blender rail object's Offsite props, 3D FLAT/SLOPE/CURVE mesh, and Euler yaw."""
    from .scene_grid import ensure_rail_mesh, get_object_block_id, get_object_waterlogged

    bid = get_object_block_id(obj)
    if not can_rail_curve(bid) and rail_dir > 5:
        rail_dir = RAIL_NORTH_SOUTH
    variant, euler = rail_direction_to_variant_and_euler(rail_dir)
    wl = get_object_waterlogged(obj)

    if preserve_object_rotation:
        # Bake the yaw delta into local mesh space so Array modifier local offsets never swing!
        rel_yaw_deg = int(round(math.degrees(euler[2] - float(obj.rotation_euler.z)) / 90.0) * 90) % 360
        target_mesh = ensure_rail_mesh(
            scene, bid, variant=variant, powered=powered, waterlogged=wl, mesh_yaw_deg=rel_yaw_deg
        )
    else:
        target_mesh = ensure_rail_mesh(scene, bid, variant=variant, powered=powered, waterlogged=wl, mesh_yaw_deg=0)

    props = obj.offsite_block
    changed = (props.rail_direction != rail_dir) or (bool(props.rail_powered) != bool(powered))
    if props.rail_direction != rail_dir:
        props.rail_direction = rail_dir
    if bool(props.rail_powered) != bool(powered):
        props.rail_powered = bool(powered)
    if obj.data != target_mesh:
        obj.data = target_mesh
    if not preserve_object_rotation:
        if (
            abs(obj.rotation_euler.x - euler[0]) > 1e-4
            or abs(obj.rotation_euler.y - euler[1]) > 1e-4
            or _angle_diff(obj.rotation_euler.z, euler[2]) > 1e-4
        ):
            obj.rotation_euler = euler
    if changed and clear_stale_raw and props.raw_states_b64:
        props.raw_states_b64 = ""


def sync_scene_rails(
    scene,
    newly_touched: list | None = None,
    seed_only: bool = False,
) -> None:
    """Incrementally synchronize all live scene rails using 1:1 Minecraft RailState connection rules."""
    global _IS_SYNCING_RAILS
    if _IS_SYNCING_RAILS or scene is None:
        return

    from .scene_grid import _is_hidden_group_library_object, get_object_block_id, grid_round, is_offsite_block_object

    sc_key = scene.as_pointer()
    prev_snap = _SCENE_RAIL_SNAPSHOT.get(sc_key, {})

    live_objs: dict[str, object] = {}
    for obj in scene.objects:
        if obj.hide_viewport or not is_offsite_block_object(obj):
            continue
        if _is_hidden_group_library_object(scene, obj):
            continue
        bid = get_object_block_id(obj)
        if is_rail_block_id(bid):
            live_objs[obj.name] = obj

    if not live_objs and not prev_snap:
        return

    _IS_SYNCING_RAILS = True
    try:
        if seed_only:
            new_snap = {}
            for name, obj in live_objs.items():
                bid = get_object_block_id(obj)
                pos = (grid_round(obj.location.x), grid_round(obj.location.y), grid_round(obj.location.z))
                rdir = int(obj.offsite_block.rail_direction)
                pw = bool(obj.offsite_block.rail_powered)
                lk = bool(obj.offsite_block.rail_manual_lock)
                apply_rail_visual(scene, obj, rdir, pw, clear_stale_raw=False)
                new_snap[name] = (bid, pos, rdir, pw, lk, float(obj.rotation_euler.z), _modifier_signature(obj))
            _SCENE_RAIL_SNAPSHOT[sc_key] = new_snap
            return

        # Identify vacated positions (deleted or moved rails) and newly placed/changed rails
        vacated_positions: list[tuple[int, int, int]] = []
        changed_order: list[tuple[str, int | None]] = []  # (obj_name, preferred_flat_dir)
        touched_names = {o.name for o in (newly_touched or []) if o is not None}

        for old_name, old_entry in prev_snap.items():
            old_pos = old_entry[1]
            if old_name not in live_objs:
                vacated_positions.append(old_pos)

        pos_to_obj: dict[tuple[int, int, int], object] = {}
        nodes: dict[tuple[int, int, int], RailNode] = {}
        array_oriented_objs: set[str] = set()

        for name, obj in live_objs.items():
            bid = get_object_block_id(obj)
            pos = (grid_round(obj.location.x), grid_round(obj.location.y), grid_round(obj.location.z))
            rdir = int(obj.offsite_block.rail_direction)
            pw = bool(obj.offsite_block.rail_powered)
            lk = bool(obj.offsite_block.rail_manual_lock)
            yaw = float(obj.rotation_euler.z)
            msig = _modifier_signature(obj)

            # Auto-orient single rail objects that have an active Array modifier (count >= 2)
            # preserving object rotation_euler so the Array local offset axis never swings!
            arr_dir = _infer_array_rail_direction(obj) if obj.modifiers else None
            if arr_dir is not None:
                apply_rail_visual(scene, obj, arr_dir, pw, clear_stale_raw=True, preserve_object_rotation=True)
                rdir = arr_dir
                yaw = float(obj.rotation_euler.z)
                array_oriented_objs.add(name)

            prev = prev_snap.get(name)
            if prev is None:
                pref = _preferred_flat_from_yaw(yaw) if abs(yaw) > 1e-3 else RAIL_NORTH_SOUTH
                changed_order.append((name, pref))
            else:
                old_bid, old_pos, old_dir, old_pw, old_lk, old_yaw = prev[:6]
                old_msig = prev[6] if len(prev) > 6 else ()
                if old_pos != pos:
                    vacated_positions.append(old_pos)
                    changed_order.append((name, _preferred_flat_from_yaw(yaw)))
                elif old_bid != bid or old_pw != pw or (old_lk and not lk) or old_msig != msig or name in touched_names:
                    changed_order.append((name, None))
                elif _angle_diff(yaw, old_yaw) > 0.25 and not lk and name not in array_oriented_objs:
                    changed_order.append((name, _preferred_flat_from_yaw(yaw)))

            pos_to_obj[pos] = obj
            nodes[pos] = RailNode(
                pos=pos,
                block_id=bid,
                rail_dir=rdir,
                powered=pw,
                locked=lk or (name in array_oriented_objs),
                is_virtual=(name in array_oriented_objs),
            )

        if not vacated_positions and not changed_order:
            return

        # Inject modifier-generated (Array/Mirror/BlockGroup) virtual rail cells into RailWorld
        virtual_nodes = _collect_virtual_modifier_rail_nodes(scene, live_objs)
        for vpos, vnode in virtual_nodes.items():
            if vpos not in nodes:
                nodes[vpos] = vnode

        world = RailWorld(nodes)

        # 1. Self-heal neighbors of vacated cells (deleted or dragged-away rails)
        for vpos in vacated_positions:
            if vpos not in world.rails:
                world.refresh_neighbors_after_vacate(vpos)

        # 2. Run 1:1 RailState.place() on every newly placed, moved, rotated, or power-switched rail
        for name, pref in changed_order:
            if name in array_oriented_objs:
                continue
            obj = live_objs.get(name)
            if obj is None:
                continue
            pos = (grid_round(obj.location.x), grid_round(obj.location.y), grid_round(obj.location.z))
            node = world.rails.get(pos)
            if node is None:
                continue
            world.place_rail(pos, powered=node.powered, preferred_flat_dir=pref)

        # 3. Apply all updated rail directions, meshes, and Eulers back to real Blender rail objects
        new_snap: dict[str, tuple[str, tuple[int, int, int], int, bool, bool, float, tuple]] = {}
        for pos, node in world.rails.items():
            obj = pos_to_obj.get(pos)
            if obj is None:
                continue
            apply_rail_visual(
                scene,
                obj,
                node.rail_dir,
                node.powered,
                clear_stale_raw=True,
                preserve_object_rotation=(obj.name in array_oriented_objs),
            )
            new_snap[obj.name] = (
                node.block_id,
                pos,
                node.rail_dir,
                node.powered,
                bool(obj.offsite_block.rail_manual_lock),
                float(obj.rotation_euler.z),
                _modifier_signature(obj),
            )
        _SCENE_RAIL_SNAPSHOT[sc_key] = new_snap
    finally:
        _IS_SYNCING_RAILS = False


@contextmanager
def suppress_rail_sync():
    """Temporarily suppress rail property update & depsgraph callbacks during batch spawns/imports."""
    global _IS_SYNCING_RAILS
    prev = _IS_SYNCING_RAILS
    _IS_SYNCING_RAILS = True
    try:
        yield
    finally:
        _IS_SYNCING_RAILS = prev


def clear_rail_snapshot(scene=None) -> None:
    if scene is None:
        _SCENE_RAIL_SNAPSHOT.clear()
    else:
        _SCENE_RAIL_SNAPSHOT.pop(scene.as_pointer(), None)


def sync_collection_rails(scene, sub_col) -> None:
    """Solve 1:1 Minecraft RailState connections among rail members inside a BlockGroup source collection."""
    if scene is None or sub_col is None:
        return

    from .scene_grid import get_object_block_id, grid_round, is_offsite_block_object

    pos_to_obj: dict[tuple[int, int, int], object] = {}
    nodes: dict[tuple[int, int, int], RailNode] = {}
    for member in sub_col.objects:
        if not is_offsite_block_object(member):
            continue
        bid = get_object_block_id(member)
        if not is_rail_block_id(bid):
            continue
        pos = (grid_round(member.location.x), grid_round(member.location.y), grid_round(member.location.z))
        rdir = int(member.offsite_block.rail_direction)
        if not can_rail_curve(bid) and rdir > 5:
            rdir = RAIL_NORTH_SOUTH
        pw = bool(member.offsite_block.rail_powered)
        lk = bool(member.offsite_block.rail_manual_lock)
        pos_to_obj[pos] = member
        nodes[pos] = RailNode(pos=pos, block_id=bid, rail_dir=rdir, powered=pw, locked=lk)

    if not nodes:
        return

    world = RailWorld(nodes)
    with suppress_rail_sync():
        for pos in sorted(world.rails.keys(), key=lambda p: (p[2], p[0], p[1])):
            node = world.rails[pos]
            obj = pos_to_obj[pos]
            yaw = float(obj.rotation_euler.z)
            pref = _preferred_flat_from_yaw(yaw) if abs(yaw) > 1e-3 else RAIL_NORTH_SOUTH
            world.place_rail(pos, powered=node.powered, preferred_flat_dir=pref)

        for pos, node in world.rails.items():
            obj = pos_to_obj.get(pos)
            if obj is not None:
                apply_rail_visual(scene, obj, node.rail_dir, node.powered, clear_stale_raw=True)


def stitch_modifier_rails(placed: list, modifier_rail_indices: set[int]) -> None:
    """Run 1:1 RailWorld stitching on modifier-generated (e.g. Array) rail voxels so ramps & runs connect."""
    if not modifier_rail_indices:
        return

    from .catalog import BLOCKS_BY_ID, CATALOG, build_bedrock_states
    from .nbt_le import TagByte, TagInt

    nodes: dict[tuple[int, int, int], RailNode] = {}
    idx_by_pos: dict[tuple[int, int, int], int] = {}

    for i, v in enumerate(placed):
        if not is_rail_block_id(v.block_id):
            continue
        pos = (v.bx, v.by, v.bz)
        rdir = 0
        pw = False
        if "rail_direction" in v.states and isinstance(v.states["rail_direction"], TagInt):
            rdir = int(v.states["rail_direction"].value)
        if "rail_data_bit" in v.states and isinstance(v.states["rail_data_bit"], TagByte):
            pw = bool(v.states["rail_data_bit"].value)
        # Keep hand-placed rails and already-curved (6..9) mirrored rails locked; stitch flat/sloped modifier runs
        is_mod = i in modifier_rail_indices
        locked = (not is_mod) or (rdir >= 6)
        nodes[pos] = RailNode(pos=pos, block_id=v.block_id, rail_dir=rdir, powered=pw, locked=locked)
        idx_by_pos[pos] = i

    if not nodes:
        return

    world = RailWorld(nodes)
    # Process modifier-generated rails in spatial order (only re-solving those adjacent to another rail)
    mod_positions = sorted(
        (pos for pos, idx in idx_by_pos.items() if idx in modifier_rail_indices and not nodes[pos].locked),
        key=lambda p: (p[2], p[0], p[1]),
    )
    for pos in mod_positions:
        bx, by, bz = pos
        has_adj = any(
            world.find_rail_in_column(bx + dx, by + dy, bz) is not None
            for dx, dy in (DIR_NORTH, DIR_SOUTH, DIR_WEST, DIR_EAST)
        )
        if has_adj:
            world.place_rail(pos, powered=world.rails[pos].powered)

    # Also allow adjacent hand-placed rails to curve/connect open (< 2 connections) Array endpoints on export!
    for pos, idx in idx_by_pos.items():
        if idx in modifier_rail_indices:
            continue
        hand_node = world.rails[pos]
        for cx, cy, _cz in connections_for_direction(pos, hand_node.rail_dir):
            nbr = world.find_rail_in_column(cx, cy, pos[2])
            if nbr is not None and idx_by_pos.get(nbr.pos) in modifier_rail_indices and not nbr.locked:
                if world.can_connect_to(nbr, hand_node):
                    world.connect_to(nbr, hand_node)

    for pos, node in world.rails.items():
        i = idx_by_pos[pos]
        if i in modifier_rail_indices:
            v = placed[i]
            bdef = CATALOG[BLOCKS_BY_ID[v.block_id]]
            new_states = build_bedrock_states(
                bdef.state_schema,
                rail_direction=node.rail_dir,
                rail_powered=node.powered,
            )
            placed[i] = replace(v, states=new_states)


def _on_depsgraph_update_post(scene, depsgraph) -> None:
    if not _IS_SYNCING_RAILS:
        try:
            sync_scene_rails(scene)
        except Exception:
            pass
    try:
        from .glass_logic import sync_scene_glass

        sync_scene_glass(scene)
    except Exception:
        pass


def _on_load_post(_dummy) -> None:
    clear_rail_snapshot()
    try:
        from .glass_logic import clear_glass_snapshot

        clear_glass_snapshot()
    except Exception:
        pass


def register_handlers() -> None:
    import bpy

    if not getattr(_on_depsgraph_update_post, "_persistent_marked", False):
        bpy.app.handlers.persistent(_on_depsgraph_update_post)
        _on_depsgraph_update_post._persistent_marked = True  # type: ignore[attr-defined]
    if not getattr(_on_load_post, "_persistent_marked", False):
        bpy.app.handlers.persistent(_on_load_post)
        _on_load_post._persistent_marked = True  # type: ignore[attr-defined]

    if _on_depsgraph_update_post not in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.append(_on_depsgraph_update_post)
    if _on_load_post not in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.append(_on_load_post)


def unregister_handlers() -> None:
    import bpy

    if _on_depsgraph_update_post in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.remove(_on_depsgraph_update_post)
    if _on_load_post in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(_on_load_post)
    clear_rail_snapshot()
