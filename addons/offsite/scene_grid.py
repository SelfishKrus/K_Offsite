"""Native Blender object workflow: textured block meshes, 1m grid/90-deg snap, and transform-to-Bedrock export."""

from __future__ import annotations

import math

import bmesh
import bpy
from mathutils import Matrix, Vector

from .asset_sync import ensure_custom_block_assets, texture_path_for_key
from .catalog import BLOCKS_BY_ID, CATALOG, BlockDef, FaceTextures, build_bedrock_states
from .mcpack import sanitize_slug
from .mcstructure import PlacedVoxel

BUILD_COLLECTION = "Offsite_Build"
COMPASS_OBJECT_NAME = "Offsite_Compass"


def get_all_block_defs(scene: bpy.types.Scene) -> list[BlockDef]:
    """Return built-in catalog blocks followed by any scene-defined custom blocks."""
    defs = list(CATALOG)
    settings = getattr(scene, "offsite", None)
    if settings is not None:
        for item in settings.custom_blocks:
            rgba = (float(item.color[0]), float(item.color[1]), float(item.color[2]), 1.0)
            tex_key = sanitize_slug(item.block_id.strip())
            defs.append(
                BlockDef(
                    block_id=item.block_id.strip(),
                    label=item.label.strip() or item.block_id.strip(),
                    category="CUSTOM",
                    shape=item.shape,
                    state_schema=item.state_schema,
                    color=rgba,
                    textures=FaceTextures.uniform(tex_key),
                )
            )
    return defs


def get_block_def(scene: bpy.types.Scene, block_id: str) -> BlockDef:
    """Resolve a Bedrock block_id to its BlockDef (falling back to stone if unknown)."""
    if block_id in BLOCKS_BY_ID:
        return CATALOG[BLOCKS_BY_ID[block_id]]
    for bdef in get_all_block_defs(scene):
        if bdef.block_id == block_id:
            return bdef
    return CATALOG[0]


def is_offsite_block_object(obj: bpy.types.Object | None) -> bool:
    if obj is None or obj.type != "MESH":
        return False
    props = getattr(obj, "offsite_block", None)
    if props is not None and props.is_offsite_block and props.block_id:
        return True
    return bool(obj.get("offsite_block_id"))


def get_object_block_id(obj: bpy.types.Object) -> str:
    props = getattr(obj, "offsite_block", None)
    if props is not None and props.is_offsite_block and props.block_id:
        return str(props.block_id)
    return str(obj.get("offsite_block_id", ""))


def get_object_waterlogged(obj: bpy.types.Object) -> bool:
    props = getattr(obj, "offsite_block", None)
    if props is not None and props.is_offsite_block:
        return bool(props.waterlogged)
    return bool(obj.get("offsite_waterlogged", False))


def ensure_build_collection(scene: bpy.types.Scene) -> bpy.types.Collection:
    col = bpy.data.collections.get(BUILD_COLLECTION)
    if col is None:
        col = bpy.data.collections.new(BUILD_COLLECTION)
    if col.name not in scene.collection.children:
        scene.collection.children.link(col)
    return col


def _get_or_create_textured_material(
    tex_key: str,
    fallback_rgba: tuple[float, float, float, float],
    emission: float = 0.0,
    alpha_mode: str = "OPAQUE",
) -> bpy.types.Material:
    suffix = ""
    if emission > 0.0:
        suffix += f"_e{int(round(emission * 10))}"
    if alpha_mode != "OPAQUE":
        suffix += f"_{alpha_mode.lower()}"
    mat_name = f"OffsiteMat_{sanitize_slug(tex_key)}{suffix}"

    mat = bpy.data.materials.get(mat_name)
    if mat is None:
        mat = bpy.data.materials.new(name=mat_name)
        mat.use_nodes = True

    mat.diffuse_color = fallback_rgba
    if alpha_mode == "BLEND":
        mat.surface_render_method = "BLENDED"
    elif alpha_mode == "CUTOUT":
        mat.surface_render_method = "DITHERED"

    nt = mat.node_tree
    if nt is None:
        return mat

    nt.nodes.clear()
    out_node = nt.nodes.new("ShaderNodeOutputMaterial")
    out_node.location = (360, 0)

    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (60, 0)
    bsdf.inputs["Roughness"].default_value = 0.08 if alpha_mode == "BLEND" else 0.88
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.35 if alpha_mode == "BLEND" else 0.12
    nt.links.new(bsdf.outputs["BSDF"], out_node.inputs["Surface"])

    png_path = texture_path_for_key(tex_key)
    if png_path.is_file():
        img = bpy.data.images.load(str(png_path), check_existing=True)
        tex_node = nt.nodes.new("ShaderNodeTexImage")
        tex_node.location = (-280, 0)
        tex_node.image = img
        tex_node.interpolation = "Closest"
        tex_node.extension = "REPEAT"
        # Active Image Texture node ensures Solid Viewport (color_type='TEXTURE') shows this texture!
        nt.nodes.active = tex_node

        nt.links.new(tex_node.outputs["Color"], bsdf.inputs["Base Color"])
        if alpha_mode in ("CUTOUT", "BLEND") and "Alpha" in bsdf.inputs:
            nt.links.new(tex_node.outputs["Alpha"], bsdf.inputs["Alpha"])
        if emission > 0.0:
            if "Emission Color" in bsdf.inputs:
                nt.links.new(tex_node.outputs["Color"], bsdf.inputs["Emission Color"])
            if "Emission Strength" in bsdf.inputs:
                bsdf.inputs["Emission Strength"].default_value = emission
    else:
        bsdf.inputs["Base Color"].default_value = (fallback_rgba[0], fallback_rgba[1], fallback_rgba[2], 1.0)
        if emission > 0.0:
            if "Emission Color" in bsdf.inputs:
                bsdf.inputs["Emission Color"].default_value = (
                    fallback_rgba[0],
                    fallback_rgba[1],
                    fallback_rgba[2],
                    1.0,
                )
            if "Emission Strength" in bsdf.inputs:
                bsdf.inputs["Emission Strength"].default_value = emission

    return mat


def _add_uv_box(
    bm: bmesh.types.BMesh,
    uv_layer,
    min_co: tuple[float, float, float],
    max_co: tuple[float, float, float],
    face_mats: dict[str, int],
    uv_override: dict[str, tuple[float, float, float, float]] | None = None,
) -> None:
    """Create a box in [-0.5, 0.5]^3 with world-aligned upright Minecraft pixel UVs."""
    sx = max_co[0] - min_co[0]
    sy = max_co[1] - min_co[1]
    sz = max_co[2] - min_co[2]
    cx = 0.5 * (min_co[0] + max_co[0])
    cy = 0.5 * (min_co[1] + max_co[1])
    cz = 0.5 * (min_co[2] + max_co[2])
    mat = Matrix.Translation((cx, cy, cz)) @ Matrix.Diagonal((sx, sy, sz, 1.0))

    geom = bmesh.ops.create_cube(bm, size=1.0, matrix=mat)
    verts_set = set(geom["verts"])
    bm.normal_update()

    for face in bm.faces:
        if not all(v in verts_set for v in face.verts):
            continue
        n = face.normal
        if n.z > 0.7:
            fkey = "top"
        elif n.z < -0.7:
            fkey = "bottom"
        elif n.y > 0.7:
            fkey = "north"
        elif n.y < -0.7:
            fkey = "south"
        elif n.x > 0.7:
            fkey = "east"
        else:
            fkey = "west"

        face.material_index = face_mats.get(fkey, 0)

        if uv_override is not None and fkey in uv_override:
            u0, v0, u1, v1 = uv_override[fkey]
            for loop in face.loops:
                co = loop.vert.co
                if fkey in ("top", "bottom"):
                    lu = (co.x - min_co[0]) / max(sx, 1e-6)
                    lv = (co.y - min_co[1]) / max(sy, 1e-6)
                    if fkey == "bottom":
                        lv = 1.0 - lv
                elif fkey == "south":
                    lu = (co.x - min_co[0]) / max(sx, 1e-6)
                    lv = (co.z - min_co[2]) / max(sz, 1e-6)
                elif fkey == "north":
                    lu = 1.0 - (co.x - min_co[0]) / max(sx, 1e-6)
                    lv = (co.z - min_co[2]) / max(sz, 1e-6)
                elif fkey == "east":
                    lu = (co.y - min_co[1]) / max(sy, 1e-6)
                    lv = (co.z - min_co[2]) / max(sz, 1e-6)
                else:  # west
                    lu = 1.0 - (co.y - min_co[1]) / max(sy, 1e-6)
                    lv = (co.z - min_co[2]) / max(sz, 1e-6)
                loop[uv_layer].uv = (u0 + lu * (u1 - u0), v0 + lv * (v1 - v0))
        else:
            # World-aligned 1m=1UV box projection (preserves exact 16x16 pixel density on slabs/stairs)
            for loop in face.loops:
                co = loop.vert.co
                if fkey == "top":
                    u, v = co.x + 0.5, co.y + 0.5
                elif fkey == "bottom":
                    u, v = co.x + 0.5, 0.5 - co.y
                elif fkey == "south":
                    u, v = co.x + 0.5, co.z + 0.5
                elif fkey == "north":
                    u, v = 0.5 - co.x, co.z + 0.5
                elif fkey == "east":
                    u, v = co.y + 0.5, co.z + 0.5
                else:  # west
                    u, v = 0.5 - co.y, co.z + 0.5
                loop[uv_layer].uv = (u, v)


def ensure_block_mesh(scene: bpy.types.Scene, block_id: str, rebuild: bool = False) -> bpy.types.Mesh:
    """Get or build the shared official-textured Mesh datablock for a Bedrock block_id."""
    bdef = get_block_def(scene, block_id)
    mesh_name = f"OffsiteMesh_{sanitize_slug(bdef.block_id)}"
    existing = bpy.data.meshes.get(mesh_name)
    if existing is not None and not rebuild and len(existing.vertices) > 0 and len(existing.materials) > 0:
        return existing

    # Ensure texture exists on disk (if custom block)
    if bdef.category == "CUSTOM" and not texture_path_for_key(bdef.textures.top).is_file():
        ensure_custom_block_assets(bdef, allow_network=False)

    mesh = existing if existing is not None else bpy.data.meshes.new(mesh_name)
    mesh.clear_geometry()
    mesh.materials.clear()

    ft = bdef.textures
    face_tex_keys = {
        "top": ft.top,
        "bottom": ft.bottom,
        "north": ft.north,
        "south": ft.south,
        "east": ft.east,
        "west": ft.west,
    }
    key_to_slot: dict[str, int] = {}
    face_mats: dict[str, int] = {}
    for fkey, tkey in face_tex_keys.items():
        if tkey not in key_to_slot:
            mat = _get_or_create_textured_material(
                tex_key=tkey,
                fallback_rgba=bdef.color,
                emission=bdef.emission,
                alpha_mode=bdef.alpha_mode,
            )
            key_to_slot[tkey] = len(mesh.materials)
            mesh.materials.append(mat)
        face_mats[fkey] = key_to_slot[tkey]

    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")
    shape = bdef.shape

    if shape == "SLAB":
        _add_uv_box(bm, uv_layer, (-0.5, -0.5, -0.5), (0.5, 0.5, 0.0), face_mats)
    elif shape == "STAIR":
        # Lower half slab + upper North (+Y) back step
        _add_uv_box(bm, uv_layer, (-0.5, -0.5, -0.5), (0.5, 0.5, 0.0), face_mats)
        _add_uv_box(bm, uv_layer, (-0.5, 0.0, 0.0), (0.5, 0.5, 0.5), face_mats)
    elif shape == "PANE":
        _add_uv_box(bm, uv_layer, (-0.5, -0.0625, -0.5), (0.5, 0.0625, 0.5), face_mats)
    elif shape == "FENCE":
        _add_uv_box(bm, uv_layer, (-0.125, -0.125, -0.5), (0.125, 0.125, 0.5), face_mats)
        _add_uv_box(bm, uv_layer, (-0.5, -0.0625, 0.1875), (0.5, 0.0625, 0.375), face_mats)
        _add_uv_box(bm, uv_layer, (-0.5, -0.0625, -0.25), (0.5, 0.0625, -0.0625), face_mats)
    elif shape == "LANTERN":
        # Exact pixel rectangles on Frame-0 16x16 Mojang textures/blocks/lantern.png
        body_uv = {
            "north": (0.0 / 16.0, 7.0 / 16.0, 6.0 / 16.0, 14.0 / 16.0),
            "south": (0.0 / 16.0, 7.0 / 16.0, 6.0 / 16.0, 14.0 / 16.0),
            "east": (0.0 / 16.0, 7.0 / 16.0, 6.0 / 16.0, 14.0 / 16.0),
            "west": (0.0 / 16.0, 7.0 / 16.0, 6.0 / 16.0, 14.0 / 16.0),
            "top": (0.0 / 16.0, 1.0 / 16.0, 6.0 / 16.0, 7.0 / 16.0),
            "bottom": (0.0 / 16.0, 1.0 / 16.0, 6.0 / 16.0, 7.0 / 16.0),
        }
        cap_uv = {
            "north": (1.0 / 16.0, 14.0 / 16.0, 5.0 / 16.0, 16.0 / 16.0),
            "south": (1.0 / 16.0, 14.0 / 16.0, 5.0 / 16.0, 16.0 / 16.0),
            "east": (1.0 / 16.0, 14.0 / 16.0, 5.0 / 16.0, 16.0 / 16.0),
            "west": (1.0 / 16.0, 14.0 / 16.0, 5.0 / 16.0, 16.0 / 16.0),
            "top": (1.0 / 16.0, 2.0 / 16.0, 5.0 / 16.0, 6.0 / 16.0),
            "bottom": (1.0 / 16.0, 2.0 / 16.0, 5.0 / 16.0, 6.0 / 16.0),
        }
        chain_uv = {
            k: (11.0 / 16.0, 4.0 / 16.0, 14.0 / 16.0, 8.0 / 16.0)
            for k in ("north", "south", "east", "west", "top", "bottom")
        }
        _add_uv_box(bm, uv_layer, (-0.1875, -0.1875, -0.50), (0.1875, 0.1875, -0.0625), face_mats, body_uv)
        _add_uv_box(bm, uv_layer, (-0.125, -0.125, -0.0625), (0.125, 0.125, 0.0625), face_mats, cap_uv)
        _add_uv_box(bm, uv_layer, (-0.0625, -0.0625, 0.0625), (0.0625, 0.0625, 0.25), face_mats, chain_uv)
    elif shape == "TORCH":
        # Exact pixel bounds on Mojang textures/blocks/torch_on.png: x=[7..9], y_bottom=[0..10]
        torch_uv = {
            "north": (7.0 / 16.0, 0.0 / 16.0, 9.0 / 16.0, 10.0 / 16.0),
            "south": (7.0 / 16.0, 0.0 / 16.0, 9.0 / 16.0, 10.0 / 16.0),
            "east": (7.0 / 16.0, 0.0 / 16.0, 9.0 / 16.0, 10.0 / 16.0),
            "west": (7.0 / 16.0, 0.0 / 16.0, 9.0 / 16.0, 10.0 / 16.0),
            "top": (7.0 / 16.0, 8.0 / 16.0, 9.0 / 16.0, 10.0 / 16.0),
            "bottom": (7.0 / 16.0, 0.0 / 16.0, 9.0 / 16.0, 2.0 / 16.0),
        }
        _add_uv_box(bm, uv_layer, (-0.0625, -0.0625, -0.50), (0.0625, 0.0625, 0.125), face_mats, torch_uv)
    else:
        _add_uv_box(bm, uv_layer, (-0.5, -0.5, -0.5), (0.5, 0.5, 0.5), face_mats)

    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()
    return mesh


def ensure_compass(scene: bpy.types.Scene) -> bpy.types.Object:
    """Create a non-selectable wireframe origin block outline [-0.5, 0.5]^3 + North (+Y) / East (+X) compass."""
    build_col = ensure_build_collection(scene)
    obj = bpy.data.objects.get(COMPASS_OBJECT_NAME)
    if obj is None:
        mesh = bpy.data.meshes.new(f"{COMPASS_OBJECT_NAME}_Mesh")
        verts = [
            # Unit origin cell outline [-0.5, 0.5]^3 centered at (0, 0, 0)
            (-0.5, -0.5, -0.5), (0.5, -0.5, -0.5), (0.5, 0.5, -0.5), (-0.5, 0.5, -0.5),
            (-0.5, -0.5, 0.5), (0.5, -0.5, 0.5), (0.5, 0.5, 0.5), (-0.5, 0.5, 0.5),
            # North (+Y, Minecraft -Z) arrow shaft & head
            (0.0, 0.5, -0.48), (0.0, 2.2, -0.48), (-0.3, 1.75, -0.48), (0.3, 1.75, -0.48),
            # East (+X, Minecraft +X) tick
            (0.5, 0.0, -0.48), (1.4, 0.0, -0.48),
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


def configure_native_blender_environment(context: bpy.types.Context, enable_snap: bool = True) -> None:
    """Configure Blender's native 1m absolute grid snap, 90-deg rotation snap, and Solid Texture display."""
    scene = context.scene
    ensure_build_collection(scene)
    ensure_compass(scene)

    ts = scene.tool_settings
    ts.use_snap = bool(enable_snap)
    ts.snap_elements = {"INCREMENT"}
    ts.use_snap_grid_absolute = True
    ts.use_snap_translate = True
    ts.use_snap_rotate = True
    if hasattr(ts, "snap_angle_increment_3d"):
        ts.snap_angle_increment_3d = math.radians(90.0)

    if context.screen is not None:
        for area in context.screen.areas:
            if area.type == "VIEW_3D":
                for space in area.spaces:
                    if space.type == "VIEW_3D":
                        space.overlay.grid_scale = 1.0
                        if space.shading.type == "SOLID":
                            space.shading.color_type = "TEXTURE"


def spawn_block_object(
    context: bpy.types.Context,
    block_id: str,
    location: tuple[float, float, float] = (0.0, 0.0, 0.0),
    rotation_euler: tuple[float, float, float] = (0.0, 0.0, 0.0),
    waterlogged: bool = False,
    collection: bpy.types.Collection | None = None,
    select: bool = True,
) -> bpy.types.Object:
    """Spawn a real, selectable native Blender block object sharing the official-textured block mesh."""
    scene = context.scene
    mesh = ensure_block_mesh(scene, block_id)
    short = block_id.split(":", 1)[-1]
    obj = bpy.data.objects.new(short, mesh)
    obj.location = (float(location[0]), float(location[1]), float(location[2]))
    obj.rotation_euler = (float(rotation_euler[0]), float(rotation_euler[1]), float(rotation_euler[2]))
    obj.offsite_block.is_offsite_block = True
    obj.offsite_block.block_id = block_id
    obj.offsite_block.waterlogged = bool(waterlogged)
    obj["offsite_block_id"] = block_id

    target_col = collection if collection is not None else ensure_build_collection(scene)
    target_col.objects.link(obj)

    if select:
        for other in list(context.selected_objects):
            other.select_set(False)
        obj.select_set(True)
        context.view_layer.objects.active = obj

    return obj


def replace_block_object_type(scene: bpy.types.Scene, obj: bpy.types.Object, new_block_id: str) -> None:
    """Swap an existing Offsite block object's mesh & Bedrock block_id while preserving transforms & modifiers."""
    mesh = ensure_block_mesh(scene, new_block_id)
    obj.data = mesh
    obj.offsite_block.is_offsite_block = True
    obj.offsite_block.block_id = new_block_id
    obj["offsite_block_id"] = new_block_id


def count_offsite_blocks(scene: bpy.types.Scene) -> int:
    return sum(1 for obj in scene.objects if is_offsite_block_object(obj))


def _horizontal_facing_from_vec(vec: Vector) -> int:
    """Map a horizontal direction vector in Blender XY to facing (0=North +Y, 1=East +X, 2=South -Y, 3=West -X)."""
    if abs(vec.y) >= abs(vec.x):
        return 0 if vec.y >= 0.0 else 2
    return 1 if vec.x >= 0.0 else 3


def extract_orientation_from_matrix(
    shape: str,
    state_schema: str,
    rot3: Matrix,
) -> tuple[int, int, int]:
    """Derive Bedrock (facing, vertical_half, pillar_axis) directly from a native Blender 3x3 transform matrix."""
    facing = 0
    vertical_half = 0
    pillar_axis = 0

    if state_schema == "STAIR":
        world_down = rot3 @ Vector((0.0, 0.0, -1.0))
        vertical_half = 1 if world_down.z > 0.2 else 0
        world_back = rot3 @ Vector((0.0, 1.0, 0.0))
        facing = _horizontal_facing_from_vec(world_back)
    elif state_schema == "SLAB":
        world_down = rot3 @ Vector((0.0, 0.0, -1.0))
        vertical_half = 1 if world_down.z > 0.2 else 0
    elif state_schema == "PILLAR":
        world_axis = rot3 @ Vector((0.0, 0.0, 1.0))
        ax, ay, az = abs(world_axis.x), abs(world_axis.y), abs(world_axis.z)
        if az >= ax and az >= ay:
            pillar_axis = 0  # MC Y (vertical)
        elif ax >= ay and ax >= az:
            pillar_axis = 1  # MC X (East-West)
        else:
            pillar_axis = 2  # MC Z (North-South)
    elif state_schema == "CARDINAL":
        # Base carved_pumpkin face points toward -Y (South, facing Front View Numpad 1)
        world_front = rot3 @ Vector((0.0, -1.0, 0.0))
        facing = _horizontal_facing_from_vec(world_front)
    elif state_schema == "LANTERN":
        world_down = rot3 @ Vector((0.0, 0.0, -1.0))
        vertical_half = 1 if world_down.z > 0.2 else 0

    return facing, vertical_half, pillar_axis


def _find_basis_vertex_indices(base_verts: list[Vector], base_mid: Vector) -> tuple[int, int, int, Matrix] | None:
    """Select 3 vertices whose offsets from base_mid form an invertible 3x3 basis for modifier chunk orientation."""
    n = len(base_verts)
    for i0 in range(n):
        d0 = base_verts[i0] - base_mid
        if d0.length < 1e-4:
            continue
        for i1 in range(i0 + 1, n):
            d1 = base_verts[i1] - base_mid
            if d0.cross(d1).length < 1e-4:
                continue
            for i2 in range(i1 + 1, n):
                d2 = base_verts[i2] - base_mid
                mat = Matrix((d0, d1, d2)).transposed()
                if abs(mat.determinant()) > 1e-4:
                    return i0, i1, i2, mat.inverted()
    return None


def collect_placed_voxels(context: bpy.types.Context) -> list[PlacedVoxel]:
    """Read all Offsite block objects (including unapplied Array/Mirror modifiers) into Bedrock PlacedVoxels."""
    scene = context.scene
    depsgraph = context.evaluated_depsgraph_get()
    placed: list[PlacedVoxel] = []

    for obj in scene.objects:
        if not is_offsite_block_object(obj) or obj.hide_viewport:
            continue

        block_id = get_object_block_id(obj)
        bdef = get_block_def(scene, block_id)
        waterlogged = get_object_waterlogged(obj)

        eval_obj = obj.evaluated_get(depsgraph)
        world_mat = eval_obj.matrix_world.copy()
        base_mesh = obj.data
        n_base = len(base_mesh.vertices)

        # Fast path when no geometry-multiplying modifiers (Array / Mirror) are active
        if not obj.modifiers or n_base == 0:
            t = world_mat.translation
            bx, by, bz = round(t.x), round(t.y), round(t.z)
            facing, half, axis = extract_orientation_from_matrix(bdef.shape, bdef.state_schema, world_mat.to_3x3())
            states = build_bedrock_states(bdef.state_schema, facing=facing, vertical_half=half, pillar_axis=axis)
            placed.append(PlacedVoxel(bx, by, bz, block_id, states, waterlogged=waterlogged))
            continue

        eval_mesh = eval_obj.to_mesh()
        try:
            n_eval = len(eval_mesh.vertices)
            if n_eval == n_base or n_eval == 0 or (n_eval % n_base != 0):
                t = world_mat.translation
                bx, by, bz = round(t.x), round(t.y), round(t.z)
                facing, half, axis = extract_orientation_from_matrix(
                    bdef.shape, bdef.state_schema, world_mat.to_3x3()
                )
                states = build_bedrock_states(
                    bdef.state_schema, facing=facing, vertical_half=half, pillar_axis=axis
                )
                placed.append(PlacedVoxel(bx, by, bz, block_id, states, waterlogged=waterlogged))
                continue

            # Multiple copies produced by Array and/or Mirror modifiers
            base_pts = [v.co.copy() for v in base_mesh.vertices]
            bmin = Vector((min(p.x for p in base_pts), min(p.y for p in base_pts), min(p.z for p in base_pts)))
            bmax = Vector((max(p.x for p in base_pts), max(p.y for p in base_pts), max(p.z for p in base_pts)))
            base_mid = (bmin + bmax) * 0.5
            basis = _find_basis_vertex_indices(base_pts, base_mid)

            num_chunks = n_eval // n_base
            for c in range(num_chunks):
                start = c * n_base
                wpts = [world_mat @ eval_mesh.vertices[start + i].co for i in range(n_base)]
                cmin = Vector((min(p.x for p in wpts), min(p.y for p in wpts), min(p.z for p in wpts)))
                cmax = Vector((max(p.x for p in wpts), max(p.y for p in wpts), max(p.z for p in wpts)))
                chunk_mid = (cmin + cmax) * 0.5

                # Recover exact 3x3 rotation/reflection matrix for this chunk (handles Mirror modifier!)
                if basis is not None:
                    i0, i1, i2, b_inv = basis
                    w_mat = Matrix((wpts[i0] - chunk_mid, wpts[i1] - chunk_mid, wpts[i2] - chunk_mid)).transposed()
                    chunk_rot3 = w_mat @ b_inv
                else:
                    chunk_rot3 = world_mat.to_3x3()

                # Origin of this block cell in world space = chunk_mid - chunk_rot3 @ base_mid
                cell_center = chunk_mid - (chunk_rot3 @ base_mid)
                bx, by, bz = round(cell_center.x), round(cell_center.y), round(cell_center.z)
                facing, half, axis = extract_orientation_from_matrix(bdef.shape, bdef.state_schema, chunk_rot3)
                states = build_bedrock_states(
                    bdef.state_schema, facing=facing, vertical_half=half, pillar_axis=axis
                )
                placed.append(PlacedVoxel(bx, by, bz, block_id, states, waterlogged=waterlogged))
        finally:
            eval_obj.to_mesh_clear()

    return placed
