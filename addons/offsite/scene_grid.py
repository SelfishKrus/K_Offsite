"""Blender scene management: Offsite_VoxelGrid point mesh, procedural block prototypes, Geometry Nodes, and raycasting."""

from __future__ import annotations

import math
from dataclasses import dataclass

import bmesh
import bpy
from mathutils import Matrix, Vector

from .catalog import BLOCKS_BY_ID, CATALOG, BlockDef, build_bedrock_states, compute_instance_euler
from .mcpack import sanitize_slug
from .mcstructure import PlacedVoxel

BUILD_COLLECTION = "Offsite_Build"
PROTO_COLLECTION = "Offsite_Prototypes"
GRID_OBJECT_NAME = "Offsite_VoxelGrid"
COMPASS_OBJECT_NAME = "Offsite_Compass"
CURSOR_OBJECT_NAME = "Offsite_Cursor"
GN_TREE_NAME = "Offsite_Instancer"


@dataclass
class VoxelRecord:
    """In-memory representation of one voxel stored on Offsite_VoxelGrid."""

    proto_idx: int
    facing: int = 0
    vertical_half: int = 0
    pillar_axis: int = 0
    waterlogged: bool = False


def get_all_block_defs(scene: bpy.types.Scene) -> list[BlockDef]:
    """Return built-in catalog blocks followed by any scene-defined custom blocks."""
    defs = list(CATALOG)
    settings = getattr(scene, "offsite", None)
    if settings is not None:
        for item in settings.custom_blocks:
            rgba = (
                float(item.color[0]),
                float(item.color[1]),
                float(item.color[2]),
                1.0,
            )
            defs.append(
                BlockDef(
                    block_id=item.block_id.strip(),
                    label=item.label.strip() or item.block_id.strip(),
                    category="CUSTOM",
                    shape=item.shape,
                    state_schema=item.state_schema,
                    color=rgba,
                )
            )
    return defs


def resolve_block_index(scene: bpy.types.Scene, block_id: str) -> int:
    """Resolve a Bedrock block_id to its prototype index across built-in and custom blocks."""
    if block_id in BLOCKS_BY_ID:
        return BLOCKS_BY_ID[block_id]
    settings = getattr(scene, "offsite", None)
    if settings is not None:
        base = len(CATALOG)
        for offset, item in enumerate(settings.custom_blocks):
            if item.block_id.strip() == block_id:
                return base + offset
    return 0


def _ensure_collection(scene: bpy.types.Scene, name: str, hide: bool = False) -> bpy.types.Collection:
    col = bpy.data.collections.get(name)
    if col is None:
        col = bpy.data.collections.new(name)
    if col.name not in scene.collection.children:
        scene.collection.children.link(col)
    if hide:
        col.hide_viewport = True
        col.hide_render = True
    return col


def _get_or_create_material(
    mat_name: str,
    rgba: tuple[float, float, float, float],
    emission: float = 0.0,
    is_glass: bool = False,
) -> bpy.types.Material:
    mat = bpy.data.materials.get(mat_name)
    if mat is None:
        mat = bpy.data.materials.new(name=mat_name)
        mat.use_nodes = True
    mat.diffuse_color = (rgba[0], rgba[1], rgba[2], rgba[3])
    nt = mat.node_tree
    if nt is not None:
        bsdf = None
        for node in nt.nodes:
            if node.type == "BSDF_PRINCIPLED":
                bsdf = node
                break
        if bsdf is not None:
            bsdf.inputs["Base Color"].default_value = (rgba[0], rgba[1], rgba[2], 1.0)
            bsdf.inputs["Roughness"].default_value = 0.08 if is_glass else 0.78
            if "Alpha" in bsdf.inputs:
                bsdf.inputs["Alpha"].default_value = rgba[3] if is_glass else 1.0
            if emission > 0.0:
                if "Emission Color" in bsdf.inputs:
                    bsdf.inputs["Emission Color"].default_value = (rgba[0], rgba[1], rgba[2], 1.0)
                if "Emission Strength" in bsdf.inputs:
                    bsdf.inputs["Emission Strength"].default_value = emission
    return mat


def _add_box(bm: bmesh.types.BMesh, min_co: tuple[float, float, float], max_co: tuple[float, float, float], mat_index: int = 0) -> None:
    sx = max_co[0] - min_co[0]
    sy = max_co[1] - min_co[1]
    sz = max_co[2] - min_co[2]
    cx = 0.5 * (min_co[0] + max_co[0])
    cy = 0.5 * (min_co[1] + max_co[1])
    cz = 0.5 * (min_co[2] + max_co[2])
    mat = Matrix.Translation((cx, cy, cz)) @ Matrix.Diagonal((sx, sy, sz, 1.0))
    geom = bmesh.ops.create_cube(bm, size=1.0, matrix=mat)
    verts = set(geom["verts"])
    for face in bm.faces:
        if all(v in verts for v in face.verts):
            face.material_index = mat_index


def _build_prototype_mesh(mesh_name: str, block_def: BlockDef) -> bpy.types.Mesh:
    mesh = bpy.data.meshes.get(mesh_name)
    if mesh is None:
        mesh = bpy.data.meshes.new(mesh_name)
    else:
        mesh.clear_geometry()
        mesh.materials.clear()

    is_glass = block_def.shape in ("GLASS", "PANE")
    primary_emission = block_def.emission if block_def.accent_color is None else 0.0
    primary_mat = _get_or_create_material(
        f"OffsiteMat_{sanitize_slug(block_def.block_id)}",
        block_def.color,
        emission=primary_emission,
        is_glass=is_glass,
    )
    mesh.materials.append(primary_mat)

    accent_mat = None
    if block_def.accent_color is not None:
        accent_mat = _get_or_create_material(
            f"OffsiteMat_{sanitize_slug(block_def.block_id)}_accent",
            block_def.accent_color,
            emission=block_def.emission,
            is_glass=False,
        )
        mesh.materials.append(accent_mat)

    bm = bmesh.new()
    shape = block_def.shape

    if shape == "SLAB":
        _add_box(bm, (-0.5, -0.5, -0.5), (0.5, 0.5, 0.0), 0)
    elif shape == "STAIR":
        # Lower half slab + upper North (+Y) back step
        _add_box(bm, (-0.5, -0.5, -0.5), (0.5, 0.5, 0.0), 0)
        _add_box(bm, (-0.5, 0.0, 0.0), (0.5, 0.5, 0.5), 0)
    elif shape == "PANE":
        _add_box(bm, (-0.5, -0.0625, -0.5), (0.5, 0.0625, 0.5), 0)
    elif shape == "FENCE":
        _add_box(bm, (-0.125, -0.125, -0.5), (0.125, 0.125, 0.5), 0)
        _add_box(bm, (-0.48, -0.0625, 0.18), (0.48, 0.0625, 0.34), 0)
        _add_box(bm, (-0.48, -0.0625, -0.22), (0.48, 0.0625, -0.06), 0)
    elif shape == "LANTERN":
        # Standing lantern resting on z = -0.5; flips cleanly to hanging when rotated 180 deg around Y
        _add_box(bm, (-0.20, -0.20, -0.50), (0.20, 0.20, -0.40), 0)
        _add_box(bm, (-0.18, -0.18, -0.40), (0.18, 0.18, -0.06), 1 if accent_mat else 0)
        _add_box(bm, (-0.20, -0.20, -0.06), (0.20, 0.20, 0.04), 0)
        _add_box(bm, (-0.06, -0.06, 0.04), (0.06, 0.06, 0.22), 0)
    elif shape == "TORCH":
        _add_box(bm, (-0.0625, -0.0625, -0.50), (0.0625, 0.0625, 0.02), 0)
        _add_box(bm, (-0.08, -0.08, 0.02), (0.08, 0.08, 0.18), 1 if accent_mat else 0)
    else:
        # CUBE, PILLAR, GLASS
        _add_box(bm, (-0.5, -0.5, -0.5), (0.5, 0.5, 0.5), 0)
        if accent_mat is not None:
            bm.faces.ensure_lookup_table()
            for face in bm.faces:
                normal = face.normal
                if shape == "PILLAR" and abs(normal.z) > 0.7:
                    face.material_index = 1
                elif block_def.block_id == "minecraft:grass_block" and normal.z > 0.7:
                    face.material_index = 1
                elif block_def.block_id == "minecraft:bookshelf" and abs(normal.z) > 0.7:
                    face.material_index = 1
                elif block_def.block_id == "minecraft:carved_pumpkin" and normal.y > 0.7:
                    face.material_index = 1

    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()
    return mesh


def ensure_prototypes(scene: bpy.types.Scene) -> bpy.types.Collection:
    """Create or synchronize zero-padded prototype objects inside Offsite_Prototypes."""
    proto_col = _ensure_collection(scene, PROTO_COLLECTION, hide=True)
    all_defs = get_all_block_defs(scene)
    expected_names: set[str] = set()

    for idx, block_def in enumerate(all_defs):
        obj_name = f"P_{idx:03d}_{sanitize_slug(block_def.block_id)}"
        expected_names.add(obj_name)
        obj = bpy.data.objects.get(obj_name)
        if obj is None:
            mesh = _build_prototype_mesh(f"{obj_name}_Mesh", block_def)
            obj = bpy.data.objects.new(obj_name, mesh)
        if obj.name not in proto_col.objects:
            proto_col.objects.link(obj)
        obj.location = (0.0, 0.0, 0.0)
        obj.rotation_euler = (0.0, 0.0, 0.0)
        obj.scale = (1.0, 1.0, 1.0)

    # Remove stale prototypes if custom blocks were deleted
    for obj in list(proto_col.objects):
        if obj.name not in expected_names:
            proto_col.objects.unlink(obj)

    return proto_col


def _ensure_instancer_node_group(proto_col: bpy.types.Collection) -> bpy.types.NodeTree:
    nt = bpy.data.node_groups.get(GN_TREE_NAME)
    if nt is None:
        nt = bpy.data.node_groups.new(GN_TREE_NAME, "GeometryNodeTree")
    nt.nodes.clear()
    nt.links.clear()
    nt.interface.clear()

    nt.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    nt.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")

    n_in = nt.nodes.new("NodeGroupInput")
    n_in.location = (-600, 0)

    n_col = nt.nodes.new("GeometryNodeCollectionInfo")
    n_col.location = (-380, 160)
    n_col.inputs["Collection"].default_value = proto_col
    n_col.inputs["Separate Children"].default_value = True
    n_col.inputs["Reset Children"].default_value = True

    n_idx = nt.nodes.new("GeometryNodeInputNamedAttribute")
    n_idx.location = (-380, -40)
    n_idx.data_type = "INT"
    n_idx.inputs["Name"].default_value = "proto_idx"

    n_rot_attr = nt.nodes.new("GeometryNodeInputNamedAttribute")
    n_rot_attr.location = (-520, -240)
    n_rot_attr.data_type = "FLOAT_VECTOR"
    n_rot_attr.inputs["Name"].default_value = "rot_euler"

    n_iop = nt.nodes.new("GeometryNodeInstanceOnPoints")
    n_iop.location = (60, 0)
    n_iop.inputs["Pick Instance"].default_value = True

    n_out = nt.nodes.new("NodeGroupOutput")
    n_out.location = (320, 0)

    nt.links.new(n_in.outputs["Geometry"], n_iop.inputs["Points"])
    nt.links.new(n_col.outputs["Instances"], n_iop.inputs["Instance"])
    nt.links.new(n_idx.outputs["Attribute"], n_iop.inputs["Instance Index"])

    try:
        n_euler = nt.nodes.new("FunctionNodeEulerToRotation")
        n_euler.location = (-220, -240)
        nt.links.new(n_rot_attr.outputs["Attribute"], n_euler.inputs["Euler"])
        nt.links.new(n_euler.outputs["Rotation"], n_iop.inputs["Rotation"])
    except RuntimeError:
        nt.links.new(n_rot_attr.outputs["Attribute"], n_iop.inputs["Rotation"])

    nt.links.new(n_iop.outputs["Instances"], n_out.inputs["Geometry"])
    return nt


def ensure_compass(scene: bpy.types.Scene) -> bpy.types.Object:
    """Create a non-selectable origin anchor box + North (+Y) / East (+X) compass guide."""
    build_col = _ensure_collection(scene, BUILD_COLLECTION, hide=False)
    obj = bpy.data.objects.get(COMPASS_OBJECT_NAME)
    if obj is None:
        mesh = bpy.data.meshes.new(f"{COMPASS_OBJECT_NAME}_Mesh")
        verts = [
            # Unit origin cell outline [0,1]^3
            (0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (1.0, 1.0, 0.0), (0.0, 1.0, 0.0),
            (0.0, 0.0, 1.0), (1.0, 0.0, 1.0), (1.0, 1.0, 1.0), (0.0, 1.0, 1.0),
            # North (+Y, Minecraft -Z) arrow shaft and head
            (0.5, 1.0, 0.02), (0.5, 2.6, 0.02), (0.2, 2.15, 0.02), (0.8, 2.15, 0.02),
            # East (+X, Minecraft +X) tick
            (1.0, 0.5, 0.02), (1.9, 0.5, 0.02),
        ]
        edges = [
            (0, 1), (1, 2), (2, 3), (3, 0),
            (4, 5), (5, 6), (6, 7), (7, 4),
            (0, 4), (1, 5), (2, 6), (3, 7),
            (8, 9), (9, 10), (9, 11),
            (12, 13),
        ]
        mesh.from_pydata(verts, edges, [])
        mesh.update()
        obj = bpy.data.objects.new(COMPASS_OBJECT_NAME, mesh)
        obj.display_type = "WIRE"
        obj.hide_select = True
        obj.hide_render = True
        obj.color = (0.2, 0.85, 1.0, 1.0)
    if obj.name not in build_col.objects:
        build_col.objects.link(obj)
    return obj


def ensure_cursor(scene: bpy.types.Scene) -> bpy.types.Object:
    """Create the wireframe 1x1x1 preview cursor used by the interactive modal block builder."""
    build_col = _ensure_collection(scene, BUILD_COLLECTION, hide=False)
    obj = bpy.data.objects.get(CURSOR_OBJECT_NAME)
    if obj is None:
        mesh = bpy.data.meshes.new(f"{CURSOR_OBJECT_NAME}_Mesh")
        bm = bmesh.new()
        _add_box(bm, (0.0, 0.0, 0.0), (1.0, 1.0, 1.0), 0)
        bm.to_mesh(mesh)
        bm.free()
        mesh.update()
        obj = bpy.data.objects.new(CURSOR_OBJECT_NAME, mesh)
        obj.display_type = "WIRE"
        obj.hide_select = True
        obj.hide_render = True
        obj.hide_viewport = True
        obj.color = (1.0, 0.85, 0.15, 1.0)
    if obj.name not in build_col.objects:
        build_col.objects.link(obj)
    return obj


def ensure_voxel_grid(scene: bpy.types.Scene) -> bpy.types.Object:
    """Ensure Offsite_Build, Offsite_Prototypes, Offsite_VoxelGrid, and Geometry Nodes instancer exist."""
    build_col = _ensure_collection(scene, BUILD_COLLECTION, hide=False)
    proto_col = ensure_prototypes(scene)
    nt = _ensure_instancer_node_group(proto_col)

    grid_obj = bpy.data.objects.get(GRID_OBJECT_NAME)
    if grid_obj is None:
        mesh = bpy.data.meshes.new(f"{GRID_OBJECT_NAME}_Mesh")
        grid_obj = bpy.data.objects.new(GRID_OBJECT_NAME, mesh)
    if grid_obj.name not in build_col.objects:
        build_col.objects.link(grid_obj)

    grid_obj.location = (0.0, 0.0, 0.0)
    grid_obj.rotation_euler = (0.0, 0.0, 0.0)
    grid_obj.scale = (1.0, 1.0, 1.0)

    mod = grid_obj.modifiers.get("OffsiteInstancer")
    if mod is None or mod.type != "NODES":
        mod = grid_obj.modifiers.new("OffsiteInstancer", "NODES")
    mod.node_group = nt

    ensure_compass(scene)
    ensure_cursor(scene)
    return grid_obj


def read_voxel_dict(scene: bpy.types.Scene) -> dict[tuple[int, int, int], VoxelRecord]:
    """Read all placed blocks from Offsite_VoxelGrid into a dict keyed by integer (bx, by, bz)."""
    grid_obj = bpy.data.objects.get(GRID_OBJECT_NAME)
    if grid_obj is None or grid_obj.type != "MESH":
        return {}
    mesh = grid_obj.data
    n = len(mesh.vertices)
    if n == 0:
        return {}

    coords = [0.0] * (n * 3)
    mesh.vertices.foreach_get("co", coords)

    def _get_int_attr(attr_name: str, default: int = 0) -> list[int]:
        attr = mesh.attributes.get(attr_name)
        if attr is None or len(attr.data) != n:
            return [default] * n
        buf = [0] * n
        attr.data.foreach_get("value", buf)
        return buf

    proto_vals = _get_int_attr("proto_idx", 0)
    facing_vals = _get_int_attr("facing", 0)
    half_vals = _get_int_attr("vertical_half", 0)
    axis_vals = _get_int_attr("pillar_axis", 0)

    wl_attr = mesh.attributes.get("waterlogged")
    if wl_attr is not None and len(wl_attr.data) == n:
        wl_vals = [False] * n
        wl_attr.data.foreach_get("value", wl_vals)
    else:
        wl_vals = [False] * n

    result: dict[tuple[int, int, int], VoxelRecord] = {}
    for i in range(n):
        bx = math.floor(coords[i * 3])
        by = math.floor(coords[i * 3 + 1])
        bz = math.floor(coords[i * 3 + 2])
        result[(bx, by, bz)] = VoxelRecord(
            proto_idx=int(proto_vals[i]),
            facing=int(facing_vals[i]),
            vertical_half=int(half_vals[i]),
            pillar_axis=int(axis_vals[i]),
            waterlogged=bool(wl_vals[i]),
        )
    return result


def write_voxel_dict(
    scene: bpy.types.Scene,
    voxel_map: dict[tuple[int, int, int], VoxelRecord],
) -> bpy.types.Object:
    """Bulk-write voxel_map onto Offsite_VoxelGrid mesh vertices and POINT custom attributes."""
    grid_obj = ensure_voxel_grid(scene)
    mesh = grid_obj.data
    all_defs = get_all_block_defs(scene)
    max_idx = max(0, len(all_defs) - 1)

    items = sorted(voxel_map.items(), key=lambda kv: kv[0])
    n = len(items)

    mesh.clear_geometry()
    if n > 0:
        verts = [(bx + 0.5, by + 0.5, bz + 0.5) for (bx, by, bz), _ in items]
        mesh.from_pydata(verts, [], [])

    # Recreate POINT attributes cleanly so lengths always match mesh.vertices
    for attr_name in ("proto_idx", "facing", "vertical_half", "pillar_axis", "waterlogged", "rot_euler"):
        existing = mesh.attributes.get(attr_name)
        if existing is not None:
            mesh.attributes.remove(existing)

    attr_proto = mesh.attributes.new("proto_idx", "INT", "POINT")
    attr_facing = mesh.attributes.new("facing", "INT", "POINT")
    attr_half = mesh.attributes.new("vertical_half", "INT", "POINT")
    attr_axis = mesh.attributes.new("pillar_axis", "INT", "POINT")
    attr_wl = mesh.attributes.new("waterlogged", "BOOLEAN", "POINT")
    attr_rot = mesh.attributes.new("rot_euler", "FLOAT_VECTOR", "POINT")

    if n > 0:
        proto_buf: list[int] = []
        facing_buf: list[int] = []
        half_buf: list[int] = []
        axis_buf: list[int] = []
        wl_buf: list[bool] = []
        rot_buf: list[float] = []

        for _, rec in items:
            p_idx = min(max(int(rec.proto_idx), 0), max_idx)
            f_val = int(rec.facing) % 4
            h_val = 1 if int(rec.vertical_half) else 0
            a_val = int(rec.pillar_axis) % 3
            shape = all_defs[p_idx].shape
            rx, ry, rz = compute_instance_euler(shape, f_val, h_val, a_val)

            proto_buf.append(p_idx)
            facing_buf.append(f_val)
            half_buf.append(h_val)
            axis_buf.append(a_val)
            wl_buf.append(bool(rec.waterlogged))
            rot_buf.extend((rx, ry, rz))

        attr_proto.data.foreach_set("value", proto_buf)
        attr_facing.data.foreach_set("value", facing_buf)
        attr_half.data.foreach_set("value", half_buf)
        attr_axis.data.foreach_set("value", axis_buf)
        attr_wl.data.foreach_set("value", wl_buf)
        attr_rot.data.foreach_set("vector", rot_buf)

    mesh.update()
    grid_obj.update_tag()
    return grid_obj


def collect_placed_voxels(scene: bpy.types.Scene) -> list[PlacedVoxel]:
    """Convert Offsite_VoxelGrid into Bedrock-ready PlacedVoxel objects."""
    voxel_map = read_voxel_dict(scene)
    all_defs = get_all_block_defs(scene)
    placed: list[PlacedVoxel] = []
    for (bx, by, bz), rec in voxel_map.items():
        if not 0 <= rec.proto_idx < len(all_defs):
            raise ValueError(f"Voxel at {(bx, by, bz)} references unknown proto_idx={rec.proto_idx}")
        bdef = all_defs[rec.proto_idx]
        states = build_bedrock_states(
            bdef.state_schema,
            facing=rec.facing,
            vertical_half=rec.vertical_half,
            pillar_axis=rec.pillar_axis,
        )
        placed.append(
            PlacedVoxel(
                bx=bx,
                by=by,
                bz=bz,
                block_id=bdef.block_id,
                states=states,
                waterlogged=rec.waterlogged,
            )
        )
    return placed


def _dominant_axis_unit_int(normal: Vector) -> tuple[int, int, int]:
    ax, ay, az = abs(normal.x), abs(normal.y), abs(normal.z)
    if ax >= ay and ax >= az:
        return (1 if normal.x >= 0.0 else -1, 0, 0)
    if ay >= ax and ay >= az:
        return (0, 1 if normal.y >= 0.0 else -1, 0)
    return (0, 0, 1 if normal.z >= 0.0 else -1)


def raycast_voxel_scene(
    context: bpy.types.Context,
    ray_origin: Vector,
    ray_dir: Vector,
) -> tuple[tuple[int, int, int] | None, tuple[int, int, int] | None]:
    """Raycast against instanced blocks (or Z=0 floor) and return (hit_cell, place_cell)."""
    scene = context.scene
    cursor_obj = bpy.data.objects.get(CURSOR_OBJECT_NAME)
    prev_hidden = True
    if cursor_obj is not None:
        prev_hidden = cursor_obj.hide_viewport
        cursor_obj.hide_viewport = True

    try:
        depsgraph = context.evaluated_depsgraph_get()
        hit, loc, norm, _idx, _obj, _mat = scene.ray_cast(depsgraph, ray_origin, ray_dir)
    finally:
        if cursor_obj is not None:
            cursor_obj.hide_viewport = prev_hidden

    if hit:
        eps = 1e-3
        hit_cell = (
            math.floor(loc.x - norm.x * eps),
            math.floor(loc.y - norm.y * eps),
            math.floor(loc.z - norm.z * eps),
        )
        step = _dominant_axis_unit_int(norm)
        place_cell = (
            hit_cell[0] + step[0],
            hit_cell[1] + step[1],
            hit_cell[2] + step[2],
        )
        return hit_cell, place_cell

    # Fallback: intersect Z=0 ground plane for starting builds on an empty canvas
    if ray_dir.z < -1e-6:
        t = -ray_origin.z / ray_dir.z
        if 0.0 < t < 10000.0:
            ground_pt = ray_origin + ray_dir * t
            place_cell = (math.floor(ground_pt.x), math.floor(ground_pt.y), 0)
            return None, place_cell

    return None, None
