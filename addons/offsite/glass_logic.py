"""1:1 Minecraft HalfTransparentBlock.skipRendering connected-glass face culling for Blender.

Handles two seamless paths:
1. Single ungrouped glass blocks (and unlocked blocks during Tab In-Place Group Edit):
   64-variant face-mask shared meshes (``face_mask`` 0..63) with live incremental neighbor sync
   via ``sync_scene_glass()``. Culled faces and orphaned 0-face interior wire edges are removed
   while keeping all 8 canonical vertices (``offsite_bid`` / ``offsite_vid``) intact for export.
2. BlockGroups, Ctrl+J joined meshes, and modifier stacks (Array / Mirror / etc.):
   A reusable, self-contained Geometry Nodes modifier (``OffsiteGlassCull`` / ``OffsiteGlassCullTree``)
   that detects coplanar touching faces with opposite normals and identical ``offsite_cull_gid > 0``
   and deletes both those interior faces and their orphaned interior wire edges
   (``DeleteGeometry(domain='FACE', mode='EDGE_FACE')``) while preserving 100% of vertices.
"""

from __future__ import annotations

import zlib
from contextlib import contextmanager

from mathutils import Vector

# Local face bitmask constants (matching _add_uv_box face normals)
FACE_EAST = 1  # +X
FACE_WEST = 2  # -X
FACE_NORTH = 4  # +Y
FACE_SOUTH = 8  # -Y
FACE_TOP = 16  # +Z
FACE_BOTTOM = 32  # -Z
FACE_ALL = 63

_LOCAL_FACE_DIRS: tuple[tuple[int, tuple[float, float, float]], ...] = (
    (FACE_EAST, (1.0, 0.0, 0.0)),
    (FACE_WEST, (-1.0, 0.0, 0.0)),
    (FACE_NORTH, (0.0, 1.0, 0.0)),
    (FACE_SOUTH, (0.0, -1.0, 0.0)),
    (FACE_TOP, (0.0, 0.0, 1.0)),
    (FACE_BOTTOM, (0.0, 0.0, -1.0)),
)

# PANE rim faces lying on the +/-0.5 voxel boundary (wide +/-Y faces at +/-0.0625 never cull)
_PANE_RIM_BITS = FACE_EAST | FACE_WEST | FACE_TOP | FACE_BOTTOM

GLASS_CULL_MOD_NAME = "OffsiteGlassCull"
GLASS_CULL_TREE_NAME = "OffsiteGlassCullTree"
ATTR_CULL_GID = "offsite_cull_gid"

# Exact prime modulus < 2^20 so (+/- gid) is 100% exact in both INT32 and float32 Geometry Nodes math
_CULL_GID_MODULUS = 999983

# Additional vanilla Minecraft HalfTransparentBlock / CopperGrateBlock IDs beyond shape=="GLASS" and stained glass panes
_EXTRA_CONNECTED_GLASS_SHORT_IDS: frozenset[str] = frozenset(
    {
        "glass_pane",
        "ice",
        "slime",
        "honey_block",
        "copper_grate",
        "exposed_copper_grate",
        "weathered_copper_grate",
        "oxidized_copper_grate",
        "waxed_copper_grate",
        "waxed_exposed_copper_grate",
        "waxed_weathered_copper_grate",
        "waxed_oxidized_copper_grate",
    }
)

# Maps scene.as_pointer() -> snapshot dict for fast no-op checks on depsgraph_update_post
_SCENE_GLASS_SNAPSHOT: dict[int, dict[str, tuple]] = {}
_IS_SYNCING_GLASS: bool = False


def is_connected_glass_block(scene, block_id: str) -> bool:
    """Return True if block_id participates in Minecraft's connected-glass interior face culling."""
    if not block_id:
        return False
    short = block_id.split(":", 1)[-1]
    if short in _EXTRA_CONNECTED_GLASS_SHORT_IDS:
        return True
    if short.endswith("_stained_glass_pane") or short.endswith("_copper_grate"):
        return True
    if scene is not None:
        from .scene_grid import get_block_def

        bdef = get_block_def(scene, block_id)
        if bdef.block_id == block_id and bdef.shape == "GLASS":
            return True
    else:
        from .catalog import BLOCKS_BY_ID, CATALOG

        idx = BLOCKS_BY_ID.get(block_id)
        if idx is not None and CATALOG[idx].shape == "GLASS":
            return True
    return False


def connected_glass_cull_gid(scene, block_id: str) -> int:
    """Return a positive float32-exact group ID (1..999983) for connected-glass blocks, or 0 otherwise."""
    if not is_connected_glass_block(scene, block_id):
        return 0
    return ((zlib.crc32(block_id.encode("utf-8")) & 0xFFFFFFFF) % _CULL_GID_MODULUS) + 1


def has_user_modifiers(obj) -> bool:
    """Return True if obj has any modifier other than Offsite's internal OffsiteGroupSource / OffsiteGlassCull."""
    if obj is None or not getattr(obj, "modifiers", None):
        return False
    for m in obj.modifiers:
        if m.type == "NODES" and m.name in ("OffsiteGroupSource", GLASS_CULL_MOD_NAME):
            continue
        return True
    return False


def ensure_glass_cull_node_group(rebuild: bool = False):
    """Get or build the shared self-contained OffsiteGlassCullTree Geometry Nodes group."""
    import bpy

    existing = bpy.data.node_groups.get(GLASS_CULL_TREE_NAME)
    if existing is not None and not rebuild and existing.get("offsite_cull_ver") == 1:
        return existing

    ng = existing if existing is not None else bpy.data.node_groups.new(GLASS_CULL_TREE_NAME, "GeometryNodeTree")
    ng.nodes.clear()
    ng.links.clear()

    # Ensure Geometry Input and Geometry Output sockets exist on the interface
    has_in = any(
        getattr(item, "in_out", None) == "INPUT" and getattr(item, "socket_type", None) == "NodeSocketGeometry"
        for item in ng.interface.items_tree
    )
    has_out = any(
        getattr(item, "in_out", None) == "OUTPUT" and getattr(item, "socket_type", None) == "NodeSocketGeometry"
        for item in ng.interface.items_tree
    )
    if not has_in:
        ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    if not has_out:
        ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")

    nodes = ng.nodes
    links = ng.links

    n_in = nodes.new("NodeGroupInput")
    n_in.location = (-900, 0)

    n_out = nodes.new("NodeGroupOutput")
    n_out.location = (760, 0)

    # Read per-vertex INT attribute offsite_cull_gid (interpolated uniformly onto each quad face)
    n_gid = nodes.new("GeometryNodeInputNamedAttribute")
    n_gid.data_type = "INT"
    n_gid.inputs["Name"].default_value = ATTR_CULL_GID
    n_gid.location = (-900, -240)

    # Compute sign of Dot(FaceNormal, (1, 2, 4)) to split opposite-facing coplanar faces into +gid vs -gid
    n_norm = nodes.new("GeometryNodeInputNormal")
    n_norm.location = (-900, -460)

    n_dot = nodes.new("ShaderNodeVectorMath")
    n_dot.operation = "DOT_PRODUCT"
    n_dot.inputs[1].default_value = (1.0, 2.0, 4.0)
    n_dot.location = (-680, -460)
    links.new(n_norm.outputs["Normal"], n_dot.inputs[0])

    n_pos_half = nodes.new("FunctionNodeCompare")
    n_pos_half.data_type = "FLOAT"
    n_pos_half.operation = "GREATER_THAN"
    n_pos_half.inputs["B"].default_value = 0.0
    n_pos_half.location = (-460, -460)
    links.new(n_dot.outputs["Value"], n_pos_half.inputs["A"])

    # Negate gid (exact for 1..999983 < 2^24 in float32 and INT32)
    n_neg = nodes.new("ShaderNodeMath")
    n_neg.operation = "MULTIPLY"
    n_neg.inputs[1].default_value = -1.0
    n_neg.location = (-680, -280)
    links.new(n_gid.outputs["Attribute"], n_neg.inputs[0])

    # my_group = +gid if dot > 0 else -gid
    n_my_grp = nodes.new("GeometryNodeSwitch")
    n_my_grp.input_type = "INT"
    n_my_grp.location = (-240, -240)
    links.new(n_pos_half.outputs["Result"], n_my_grp.inputs["Switch"])
    links.new(n_neg.outputs["Value"], n_my_grp.inputs["False"])
    links.new(n_gid.outputs["Attribute"], n_my_grp.inputs["True"])

    # opp_group = -gid if dot > 0 else +gid
    n_opp_grp = nodes.new("GeometryNodeSwitch")
    n_opp_grp.input_type = "INT"
    n_opp_grp.location = (-240, -440)
    links.new(n_pos_half.outputs["Result"], n_opp_grp.inputs["Switch"])
    links.new(n_gid.outputs["Attribute"], n_opp_grp.inputs["False"])
    links.new(n_neg.outputs["Value"], n_opp_grp.inputs["True"])

    # Capture my_group on FACE domain before Mesh to Points so every face-center point carries its signed group ID
    n_cap = nodes.new("GeometryNodeCaptureAttribute")
    n_cap.domain = "FACE"
    n_cap.capture_items.new("INT", name="my_grp")
    n_cap.location = (-20, 40)
    links.new(n_in.outputs["Geometry"], n_cap.inputs["Geometry"])
    links.new(n_my_grp.outputs["Output"], n_cap.inputs["my_grp"])

    # Convert faces to face-center points (only faces with gid > 0 so opaque blocks never pollute proximity points)
    n_gt0 = nodes.new("FunctionNodeCompare")
    n_gt0.data_type = "INT"
    n_gt0.operation = "GREATER_THAN"
    n_gt0.inputs["B"].default_value = 0
    n_gt0.location = (-240, -640)
    links.new(n_gid.outputs["Attribute"], n_gt0.inputs["A"])

    n_m2p = nodes.new("GeometryNodeMeshToPoints")
    n_m2p.mode = "FACES"
    n_m2p.location = (180, -140)
    links.new(n_cap.outputs["Geometry"], n_m2p.inputs["Mesh"])
    links.new(n_gt0.outputs["Result"], n_m2p.inputs["Selection"])

    # Query nearest opposite-normal face center with the exact same connected-glass block_id
    n_prox = nodes.new("GeometryNodeProximity")
    n_prox.target_element = "POINTS"
    n_prox.location = (360, -220)
    links.new(n_m2p.outputs["Points"], n_prox.inputs["Geometry"])
    links.new(n_cap.outputs["my_grp"], n_prox.inputs["Group ID"])
    links.new(n_opp_grp.outputs["Output"], n_prox.inputs["Sample Group ID"])

    # Distance < 0.02 m -> touching coplanar shared glass face
    n_close = nodes.new("FunctionNodeCompare")
    n_close.data_type = "FLOAT"
    n_close.operation = "LESS_THAN"
    n_close.inputs["B"].default_value = 0.02
    n_close.location = (360, -480)
    links.new(n_prox.outputs["Distance"], n_close.inputs["A"])

    n_and1 = nodes.new("FunctionNodeBooleanMath")
    n_and1.operation = "AND"
    n_and1.location = (520, -440)
    links.new(n_gt0.outputs["Result"], n_and1.inputs[0])
    links.new(n_close.outputs["Result"], n_and1.inputs[1])

    sel_out = n_and1.outputs["Boolean"]
    if "Is Valid" in n_prox.outputs:
        n_and2 = nodes.new("FunctionNodeBooleanMath")
        n_and2.operation = "AND"
        n_and2.location = (520, -600)
        links.new(sel_out, n_and2.inputs[0])
        links.new(n_prox.outputs["Is Valid"], n_and2.inputs[1])
        sel_out = n_and2.outputs["Boolean"]

    # Delete ONLY hidden interior faces + orphaned 0-face interior edges; keep ALL 8 canonical vertices intact!
    n_del = nodes.new("GeometryNodeDeleteGeometry")
    n_del.domain = "FACE"
    n_del.mode = "EDGE_FACE"
    n_del.location = (560, 40)
    links.new(n_cap.outputs["Geometry"], n_del.inputs["Geometry"])
    links.new(sel_out, n_del.inputs["Selection"])

    links.new(n_del.outputs["Geometry"], n_out.inputs["Geometry"])

    ng["offsite_cull_ver"] = 1
    return ng


def ensure_object_glass_cull_modifier(obj) -> None:
    """Attach OffsiteGlassCull to obj (if absent) and ensure it sits at the very end of the modifier stack."""
    if obj is None or obj.type != "MESH":
        return
    ng = ensure_glass_cull_node_group()
    mod = obj.modifiers.get(GLASS_CULL_MOD_NAME)
    if mod is None or mod.type != "NODES":
        if mod is not None:
            obj.modifiers.remove(mod)
        mod = obj.modifiers.new(GLASS_CULL_MOD_NAME, "NODES")
    if mod.node_group != ng:
        mod.node_group = ng
    mod.show_viewport = True
    mod.show_render = True
    # Keep OffsiteGlassCull at the bottom of the stack so it runs AFTER Array / Mirror / etc.
    idx = obj.modifiers.find(GLASS_CULL_MOD_NAME)
    last_idx = len(obj.modifiers) - 1
    if idx >= 0 and idx != last_idx:
        obj.modifiers.move(idx, last_idx)


def remove_object_glass_cull_modifier(obj) -> None:
    """Remove OffsiteGlassCull from obj if present."""
    if obj is None or not getattr(obj, "modifiers", None):
        return
    mod = obj.modifiers.get(GLASS_CULL_MOD_NAME)
    if mod is not None:
        obj.modifiers.remove(mod)


def group_has_connected_glass(scene, host, _visited: set[str] | None = None) -> bool:
    """Return True if a BlockGroup (or any nested BlockGroup inside it) contains a connected-glass block."""
    import bpy

    from .scene_grid import get_object_block_id, is_offsite_block_object, is_offsite_group_object

    if host is None or not is_offsite_group_object(host):
        return False
    col_name = str(host.offsite_block.group_collection_name or "")
    if not col_name:
        return False
    visited = _visited if _visited is not None else set()
    if col_name in visited:
        return False
    visited.add(col_name)
    sub_col = bpy.data.collections.get(col_name)
    if sub_col is None:
        return False
    for member in sub_col.objects:
        if is_offsite_block_object(member):
            if is_connected_glass_block(scene, get_object_block_id(member)):
                return True
        elif is_offsite_group_object(member):
            if group_has_connected_glass(scene, member, visited):
                return True
    return False


def reset_group_members_face_masks(scene, sub_col) -> None:
    """Restore full 6-face meshes (face_mask=63) on connected-glass members inside a BlockGroup collection."""
    if sub_col is None:
        return
    from .scene_grid import (
        ensure_block_mesh,
        get_object_block_id,
        get_object_waterlogged,
        is_offsite_block_object,
    )

    for member in sub_col.objects:
        if not is_offsite_block_object(member):
            continue
        bid = get_object_block_id(member)
        if not is_connected_glass_block(scene, bid):
            continue
        full_mesh = ensure_block_mesh(scene, bid, waterlogged=get_object_waterlogged(member), face_mask=FACE_ALL)
        if member.data != full_mesh:
            member.data = full_mesh


def _obj_world_pos_rot3(obj):
    """Return live (world_pos, world_rot3) without waiting for depsgraph/view_layer.update()."""
    mb = obj.matrix_basis
    if obj.parent is not None:
        mw = obj.parent.matrix_world @ mb
        return mw.translation, mw.to_3x3()
    return mb.translation, mb.to_3x3()


def _dominant_cardinal_dir(vec: Vector) -> tuple[int, int, int]:
    ax, ay, az = abs(vec.x), abs(vec.y), abs(vec.z)
    if ax >= ay and ax >= az:
        return (1 if vec.x >= 0.0 else -1, 0, 0)
    if ay >= ax and ay >= az:
        return (0, 1 if vec.y >= 0.0 else -1, 0)
    return (0, 0, 1 if vec.z >= 0.0 else -1)


def _pos_key_mm(x: float, y: float, z: float) -> tuple[int, int, int]:
    """1-millimeter quantized world position key: exact for integer & 0.5/0.25/0.125 decimal offsets."""
    return (int(round(float(x) * 1000.0)), int(round(float(y) * 1000.0)), int(round(float(z) * 1000.0)))


def _rot_key_90(rot3) -> tuple[int, int, int, int, int, int]:
    vx = _dominant_cardinal_dir(rot3 @ Vector((1.0, 0.0, 0.0)))
    vz = _dominant_cardinal_dir(rot3 @ Vector((0.0, 0.0, 1.0)))
    return (vx[0], vx[1], vx[2], vz[0], vz[1], vz[2])


def _user_mod_signature(obj) -> tuple:
    if not obj.modifiers:
        return ()
    sig = []
    for m in obj.modifiers:
        if m.type == "NODES" and m.name in ("OffsiteGroupSource", GLASS_CULL_MOD_NAME):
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


def _is_multi_block_mesh(scene, obj) -> bool:
    """Return True if obj is a Ctrl+J joined multi-block Offsite mesh (more vertices than its single canonical block)."""
    from .scene_grid import _get_canonical_shape_geom, get_block_def, get_object_block_id

    mesh = getattr(obj, "data", None)
    if mesh is None:
        return False
    bid = get_object_block_id(obj)
    bdef = get_block_def(scene, bid)
    n_canon, _, _, _ = _get_canonical_shape_geom(bdef.shape)
    return len(mesh.vertices) > n_canon


def _mesh_contains_connected_glass(mesh) -> bool:
    """Return True if any vertex on mesh carries offsite_cull_gid > 0."""
    if mesh is None:
        return False
    n_verts = len(mesh.vertices)
    if n_verts == 0:
        return False
    attr_cg = mesh.attributes.get(ATTR_CULL_GID)
    if attr_cg is None or len(attr_cg.data) != n_verts:
        return False
    vals = [0] * n_verts
    attr_cg.data.foreach_get("value", vals)
    return any(v > 0 for v in vals)


def _needs_cull_mod_reorder(obj) -> bool:
    idx = obj.modifiers.find(GLASS_CULL_MOD_NAME)
    return idx >= 0 and idx != len(obj.modifiers) - 1


def _collect_virtual_glass_cells(
    scene,
    sources: list,
) -> dict[tuple[int, int, int], tuple[int, bool, tuple[int, int, int] | None]]:
    """Evaluate BlockGroups and modifier-carrying glass objects to populate virtual neighbor glass cells."""
    import bpy

    from .scene_grid import collect_voxels_with_centers_from_object, get_block_def

    virtual_cells: dict[tuple[int, int, int], tuple[int, bool, tuple[int, int, int] | None]] = {}
    ctx = getattr(bpy, "context", None)
    if ctx is None or getattr(ctx, "scene", None) != scene:
        return virtual_cells

    for obj in sources:
        try:
            voxels_with_centers = collect_voxels_with_centers_from_object(ctx, obj)
        except Exception:
            continue
        for v, center in voxels_with_centers:
            gid = connected_glass_cull_gid(scene, v.block_id)
            if gid <= 0:
                continue
            bdef = get_block_def(scene, v.block_id)
            is_pane = bdef.shape == "PANE"
            plane_n = None
            if is_pane:
                _p, rot3 = _obj_world_pos_rot3(obj)
                plane_n = _dominant_cardinal_dir(rot3 @ Vector((0.0, 1.0, 0.0)))
            virtual_cells[_pos_key_mm(center[0], center[1], center[2])] = (gid, is_pane, plane_n)
    return virtual_cells


def sync_scene_glass(scene, force: bool = False) -> None:
    """Synchronize connected-glass face culling for single blocks, Tab-edited groups, BlockGroups, and modifiers."""
    global _IS_SYNCING_GLASS
    if _IS_SYNCING_GLASS or scene is None:
        return

    from .scene_grid import (
        _is_hidden_group_library_object,
        _is_object_in_groups_library,
        ensure_block_mesh,
        get_block_def,
        get_object_block_id,
        get_object_waterlogged,
        is_offsite_block_object,
        is_offsite_group_object,
    )

    sc_key = scene.as_pointer()
    prev_snap = _SCENE_GLASS_SNAPSHOT.get(sc_key, {})
    editing_col = str(getattr(getattr(scene, "offsite", None), "editing_group_collection", "") or "")

    live_glass_objs: dict[str, object] = {}
    live_groups: dict[str, object] = {}
    cur_snap: dict[str, tuple] = {}

    for obj in scene.objects:
        if obj.hide_viewport:
            continue
        if is_offsite_group_object(obj):
            if _is_object_in_groups_library(obj):
                continue
            live_groups[obj.name] = obj
            t, r3 = _obj_world_pos_rot3(obj)
            has_glass = group_has_connected_glass(scene, obj)
            cur_snap[f"G:{obj.name}"] = (
                str(obj.offsite_block.group_collection_name or ""),
                _pos_key_mm(t.x, t.y, t.z),
                _rot_key_90(r3),
                _user_mod_signature(obj),
                has_glass,
                bool(obj.modifiers.get(GLASS_CULL_MOD_NAME) is not None),
                _needs_cull_mod_reorder(obj),
            )
            continue

        if not is_offsite_block_object(obj):
            continue
        if _is_hidden_group_library_object(scene, obj):
            continue
        bid = get_object_block_id(obj)
        is_joined = _is_multi_block_mesh(scene, obj)
        is_glass = is_connected_glass_block(scene, bid) or (is_joined and _mesh_contains_connected_glass(obj.data))
        if not is_glass:
            # If a block was swapped away from glass, remove any stale OffsiteGlassCull modifier
            if obj.modifiers.get(GLASS_CULL_MOD_NAME) is not None:
                remove_object_glass_cull_modifier(obj)
            continue

        live_glass_objs[obj.name] = obj
        t, r3 = _obj_world_pos_rot3(obj)
        cur_snap[f"B:{obj.name}"] = (
            bid,
            is_joined,
            _pos_key_mm(t.x, t.y, t.z),
            _rot_key_90(r3),
            bool(get_object_waterlogged(obj)),
            _user_mod_signature(obj),
            bool(obj.modifiers.get(GLASS_CULL_MOD_NAME) is not None),
            _needs_cull_mod_reorder(obj),
        )

    if not force and cur_snap == prev_snap:
        return

    _IS_SYNCING_GLASS = True
    try:
        # 1. Maintain OffsiteGlassCull at the end of BlockGroup modifier stacks containing glass
        virtual_sources: list = []
        for gname, grp in live_groups.items():
            has_glass = group_has_connected_glass(scene, grp)
            if has_glass:
                ensure_object_glass_cull_modifier(grp)
                if not (editing_col and grp.offsite_block.group_collection_name == editing_col):
                    virtual_sources.append(grp)
            else:
                remove_object_glass_cull_modifier(grp)

        # 2. Separate single glass objects into modifier-driven vs direct 64-mask objects
        direct_objs: list = []
        # cell_map[pos_mm] = (cull_gid, is_pane, plane_normal_or_None)
        cell_map: dict[tuple[int, int, int], tuple[int, bool, tuple[int, int, int] | None]] = {}

        for obj in live_glass_objs.values():
            bid = get_object_block_id(obj)
            gid = connected_glass_cull_gid(scene, bid)
            bdef = get_block_def(scene, bid)
            is_pane = bdef.shape == "PANE"
            t, rot3 = _obj_world_pos_rot3(obj)
            plane_n = _dominant_cardinal_dir(rot3 @ Vector((0.0, 1.0, 0.0))) if is_pane else None

            if _is_multi_block_mesh(scene, obj):
                # Ctrl+J joined multi-block mesh: never overwrite obj.data; cull via OffsiteGlassCull
                ensure_object_glass_cull_modifier(obj)
                virtual_sources.append(obj)
            elif has_user_modifiers(obj):
                # Modifier-carrying single glass object: keep full 6-face base mesh + OffsiteGlassCull at end
                full_mesh = ensure_block_mesh(scene, bid, waterlogged=get_object_waterlogged(obj), face_mask=FACE_ALL)
                if obj.data != full_mesh:
                    obj.data = full_mesh
                ensure_object_glass_cull_modifier(obj)
                virtual_sources.append(obj)
            else:
                if obj.modifiers.get(GLASS_CULL_MOD_NAME) is not None:
                    remove_object_glass_cull_modifier(obj)
                cell_map[_pos_key_mm(t.x, t.y, t.z)] = (gid, is_pane, plane_n)
                direct_objs.append((obj, bid, gid, is_pane, t, rot3, plane_n))

        # 3. Inject virtual glass cells from BlockGroups and modifier stacks so adjacent single blocks cull against them
        if direct_objs and virtual_sources:
            virtual_cells = _collect_virtual_glass_cells(scene, virtual_sources)
            for vpos, vinfo in virtual_cells.items():
                if vpos not in cell_map:
                    cell_map[vpos] = vinfo

        # 4. Compute exact 6-bit face_mask for every direct single glass object and swap to shared cached mesh
        for obj, bid, gid, is_pane, t, rot3, plane_n in direct_objs:
            px, py, pz = _pos_key_mm(t.x, t.y, t.z)
            mask = FACE_ALL
            for bit, lvec in _LOCAL_FACE_DIRS:
                if is_pane and not (bit & _PANE_RIM_BITS):
                    continue
                dx, dy, dz = _dominant_cardinal_dir(rot3 @ Vector(lvec))
                nbr = cell_map.get((px + dx * 1000, py + dy * 1000, pz + dz * 1000))
                if nbr is None:
                    continue
                nbr_gid, nbr_is_pane, nbr_plane_n = nbr
                if nbr_gid != gid:
                    continue
                if is_pane:
                    if not nbr_is_pane or nbr_plane_n is None or plane_n is None:
                        continue
                    # Parallel coplanar panes only (plane normals parallel -> |dot| == 1)
                    if abs(plane_n[0] * nbr_plane_n[0] + plane_n[1] * nbr_plane_n[1] + plane_n[2] * nbr_plane_n[2]) == 0:
                        continue
                mask &= ~bit

            target_mesh = ensure_block_mesh(
                scene,
                bid,
                waterlogged=get_object_waterlogged(obj),
                face_mask=mask,
            )
            if obj.data != target_mesh:
                obj.data = target_mesh

        # Refresh final snapshot with post-update modifier state so next depsgraph tick is a clean no-op
        final_snap: dict[str, tuple] = {}
        for gname, grp in live_groups.items():
            t, r3 = _obj_world_pos_rot3(grp)
            final_snap[f"G:{gname}"] = (
                str(grp.offsite_block.group_collection_name or ""),
                _pos_key_mm(t.x, t.y, t.z),
                _rot_key_90(r3),
                _user_mod_signature(grp),
                group_has_connected_glass(scene, grp),
                bool(grp.modifiers.get(GLASS_CULL_MOD_NAME) is not None),
                _needs_cull_mod_reorder(grp),
            )
        for bname, obj in live_glass_objs.items():
            t, r3 = _obj_world_pos_rot3(obj)
            final_snap[f"B:{bname}"] = (
                get_object_block_id(obj),
                _is_multi_block_mesh(scene, obj),
                _pos_key_mm(t.x, t.y, t.z),
                _rot_key_90(r3),
                bool(get_object_waterlogged(obj)),
                _user_mod_signature(obj),
                bool(obj.modifiers.get(GLASS_CULL_MOD_NAME) is not None),
                _needs_cull_mod_reorder(obj),
            )
        _SCENE_GLASS_SNAPSHOT[sc_key] = final_snap
    finally:
        _IS_SYNCING_GLASS = False


@contextmanager
def suppress_glass_sync():
    """Temporarily suppress connected-glass neighbor sync during batch spawns/imports."""
    global _IS_SYNCING_GLASS
    prev = _IS_SYNCING_GLASS
    _IS_SYNCING_GLASS = True
    try:
        yield
    finally:
        _IS_SYNCING_GLASS = prev


def clear_glass_snapshot(scene=None) -> None:
    if scene is None:
        _SCENE_GLASS_SNAPSHOT.clear()
    else:
        _SCENE_GLASS_SNAPSHOT.pop(scene.as_pointer(), None)


def upgrade_existing_scene_glass(context=None) -> None:
    """Upgrade legacy Offsite meshes, BlockGroups, and glass objects in open scenes to v0.6.6 connected culling."""
    import bpy

    from .scene_grid import (
        ATTR_BLOCK_ID,
        ATTR_WATERLOGGED,
        block_id_hash,
        get_all_block_defs,
        get_object_block_id,
        is_offsite_block_object,
    )

    try:
        scenes = list(bpy.data.scenes)
        objects = list(bpy.data.objects)
        meshes = list(bpy.data.meshes)
    except AttributeError:
        return

    ref_scene = getattr(context, "scene", None) if context is not None else (scenes[0] if scenes else None)
    if ref_scene is None:
        return

    # Build hash -> block_id map for restamping offsite_cull_gid on legacy meshes (including Ctrl+J meshes)
    hash_to_bid = {block_id_hash(b.block_id): b.block_id for b in get_all_block_defs(ref_scene)}
    hash_to_gid = {h: connected_glass_cull_gid(ref_scene, bid) for h, bid in hash_to_bid.items()}

    # 1. Restamp offsite_cull_gid onto any existing Offsite mesh that lacks it
    for mesh in meshes:
        n_verts = len(mesh.vertices)
        if n_verts == 0 or ATTR_CULL_GID in mesh.attributes:
            continue
        attr_bid = mesh.attributes.get(ATTR_BLOCK_ID)
        if attr_bid is None or len(attr_bid.data) != n_verts:
            continue
        bid_vals = [0] * n_verts
        attr_bid.data.foreach_get("value", bid_vals)
        gid_vals = [hash_to_gid.get(h, 0) for h in bid_vals]
        a_cg = mesh.attributes.new(ATTR_CULL_GID, "INT", "POINT")
        a_cg.data.foreach_set("value", gid_vals)
        mesh.update()

    # 2. Also ensure legacy single objects whose mesh didn't have ATTR_BLOCK_ID yet get upgraded
    for obj in objects:
        if not is_offsite_block_object(obj) or obj.data is None:
            continue
        mesh = obj.data
        n_verts = len(mesh.vertices)
        if n_verts == 0 or ATTR_CULL_GID in mesh.attributes:
            continue
        bid = get_object_block_id(obj)
        gid = connected_glass_cull_gid(ref_scene, bid)
        a_cg = mesh.attributes.new(ATTR_CULL_GID, "INT", "POINT")
        a_cg.data.foreach_set("value", [gid] * n_verts)
        if ATTR_WATERLOGGED not in mesh.attributes:
            a_wl = mesh.attributes.new(ATTR_WATERLOGGED, "INT", "POINT")
            a_wl.data.foreach_set("value", [0] * n_verts)
        mesh.update()

    # 3. Sync every open scene so existing glass BlockGroups, Array stacks, and adjacent glass blocks cull immediately
    for sc in scenes:
        clear_glass_snapshot(sc)
        sync_scene_glass(sc, force=True)
