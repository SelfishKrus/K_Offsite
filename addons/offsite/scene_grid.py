"""Native Blender object workflow: textured block meshes, map import, container NBT preservation, and export."""

from __future__ import annotations

import base64
import hashlib
import math
import zlib

import bmesh
import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

from .asset_sync import ensure_custom_block_assets, texture_path_for_key
from .bedrock_leveldb import ImportedMapRegion, summarize_block_entity
from .catalog import (
    BLOCKS_BY_ID,
    CATALOG,
    BlockDef,
    FaceTextures,
    bedrock_states_to_blender_euler,
    build_bedrock_states,
    update_raw_states_with_orientation,
)
from .glass_logic import (
    ATTR_CULL_GID,
    FACE_ALL,
    FACE_BOTTOM,
    FACE_EAST,
    FACE_NORTH,
    FACE_SOUTH,
    FACE_TOP,
    FACE_WEST,
    GLASS_CULL_MOD_NAME,
    clear_glass_snapshot,
    connected_glass_cull_gid,
    ensure_object_glass_cull_modifier,
    group_has_connected_glass,
    is_connected_glass_block,
    remove_object_glass_cull_modifier,
    reset_group_members_face_masks,
    suppress_glass_sync,
    sync_scene_glass,
)
from .icons import reload_icons
from .mcpack import sanitize_slug
from .mcstructure import PlacedVoxel
from .nbt_le import TagByte, TagCompound, TagInt, dumps_nbt_le, loads_nbt_le
from .rail_logic import (
    RAIL_VARIANT_CURVE,
    RAIL_VARIANT_FLAT,
    RAIL_VARIANT_SLOPE,
    VARIANT_STR_TO_INT,
    can_rail_curve,
    clear_rail_snapshot,
    extract_rail_direction_from_matrix,
    is_rail_block_id,
    rail_direction_to_variant_and_euler,
    stitch_modifier_rails,
    suppress_rail_sync,
    sync_collection_rails,
    sync_scene_rails,
)

BUILD_COLLECTION = "Offsite_Build"
GROUPS_COLLECTION = "Offsite_Groups"
COMPASS_OBJECT_NAME = "Offsite_Compass"
ATTR_BLOCK_ID = "offsite_bid"
ATTR_VERT_IDX = "offsite_vid"
ATTR_WATERLOGGED = "offsite_wl"
ATTR_RAIL_META = "offsite_rmeta"


def block_id_hash(block_id: str) -> int:
    """Deterministic 31-bit positive integer ID for a Bedrock block_id (0 collisions across official Bedrock blocks)."""
    return zlib.crc32(block_id.encode("utf-8")) & 0x7FFFFFFF


def grid_round(val: float) -> int:
    """Uniform translation-invariant grid quantizer: maps k -> k and k + 0.5 -> k bijectively for all integers k."""
    return math.ceil(float(val) - 0.5 - 1e-4)


def encode_nbt_b64(comp: TagCompound | None) -> str:
    if comp is None or len(comp) == 0:
        return ""
    return base64.b64encode(dumps_nbt_le(comp, root_name="")).decode("ascii")


def decode_nbt_b64(b64_text: str) -> TagCompound | None:
    s = b64_text.strip()
    if not s:
        return None
    return loads_nbt_le(base64.b64decode(s.encode("ascii")))[1]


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


def is_offsite_group_object(obj: bpy.types.Object | None) -> bool:
    if obj is None or obj.type != "MESH":
        return False
    props = getattr(obj, "offsite_block", None)
    return bool(props is not None and props.is_offsite_group)


def is_offsite_block_object(obj: bpy.types.Object | None) -> bool:
    if obj is None or obj.type != "MESH":
        return False
    props = getattr(obj, "offsite_block", None)
    if props is not None and props.is_offsite_group:
        return False
    if props is not None and props.is_offsite_block and props.block_id:
        return True
    return bool(obj.get("offsite_block_id"))


def is_offsite_exportable_object(obj: bpy.types.Object | None) -> bool:
    return is_offsite_block_object(obj) or is_offsite_group_object(obj)


def _find_layer_collection(layer_col: bpy.types.LayerCollection, name: str) -> bpy.types.LayerCollection | None:
    if layer_col.collection.name == name:
        return layer_col
    for child in layer_col.children:
        found = _find_layer_collection(child, name)
        if found is not None:
            return found
    return None


def ensure_groups_collection(scene: bpy.types.Scene, view_layer: bpy.types.ViewLayer | None = None) -> bpy.types.Collection:
    """Ensure the native Blender Offsite_Groups library collection exists and is excluded from double-rendering."""
    col = bpy.data.collections.get(GROUPS_COLLECTION)
    if col is None:
        col = bpy.data.collections.new(GROUPS_COLLECTION)
    if col.name not in scene.collection.children:
        scene.collection.children.link(col)
    if view_layer is not None:
        lc = _find_layer_collection(view_layer.layer_collection, GROUPS_COLLECTION)
        if lc is not None:
            lc.exclude = True
    return col


def _is_object_in_groups_library(obj: bpy.types.Object) -> bool:
    groups_root = bpy.data.collections.get(GROUPS_COLLECTION)
    if groups_root is None:
        return False
    group_cols = {groups_root, *groups_root.children_recursive}
    return any(col in group_cols for col in obj.users_collection)


def is_group_edit_active(scene: bpy.types.Scene | None) -> bool:
    """Return True if an Offsite BlockGroup is currently open in in-place Edit Source mode."""
    if scene is None:
        return False
    settings = getattr(scene, "offsite", None)
    if settings is None:
        return False
    col_name = str(getattr(settings, "editing_group_collection", "") or "").strip()
    if not col_name:
        return False
    return bpy.data.collections.get(col_name) is not None


def _is_hidden_group_library_object(scene: bpy.types.Scene, obj: bpy.types.Object) -> bool:
    """Return True for Offsite_Groups library members EXCEPT those currently open in active Edit Source mode."""
    if is_group_edit_active(scene):
        active_col = bpy.data.collections.get(scene.offsite.editing_group_collection)
        if active_col is not None and any(col == active_col for col in obj.users_collection):
            return False
    return _is_object_in_groups_library(obj)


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
    cull_backfaces = alpha_mode in ("CUTOUT", "BLEND")
    mat.use_backface_culling = cull_backfaces
    if hasattr(mat, "use_transparent_shadow"):
        mat.use_transparent_shadow = cull_backfaces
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
        tex_node.location = (-360, 40)
        tex_node.image = img
        tex_node.interpolation = "Closest"
        tex_node.extension = "REPEAT"

        nt.links.new(tex_node.outputs["Color"], bsdf.inputs["Base Color"])
        if cull_backfaces and "Alpha" in bsdf.inputs:
            geom_node = nt.nodes.new("ShaderNodeNewGeometry")
            geom_node.location = (-360, -240)
            sub_node = nt.nodes.new("ShaderNodeMath")
            sub_node.operation = "SUBTRACT"
            sub_node.location = (-160, -220)
            sub_node.inputs[0].default_value = 1.0
            nt.links.new(geom_node.outputs["Backfacing"], sub_node.inputs[1])

            mul_node = nt.nodes.new("ShaderNodeMath")
            mul_node.operation = "MULTIPLY"
            mul_node.location = (-160, -60)
            nt.links.new(tex_node.outputs["Alpha"], mul_node.inputs[0])
            nt.links.new(sub_node.outputs["Value"], mul_node.inputs[1])
            nt.links.new(mul_node.outputs["Value"], bsdf.inputs["Alpha"])
        if emission > 0.0:
            if "Emission Color" in bsdf.inputs:
                nt.links.new(tex_node.outputs["Color"], bsdf.inputs["Emission Color"])
            if "Emission Strength" in bsdf.inputs:
                bsdf.inputs["Emission Strength"].default_value = emission
        # Keep the image texture node active so Workbench SOLID Texture mode renders the official PNG
        nt.nodes.active = tex_node
    else:
        bsdf.inputs["Base Color"].default_value = (fallback_rgba[0], fallback_rgba[1], fallback_rgba[2], 1.0)
        if cull_backfaces and "Alpha" in bsdf.inputs:
            base_alpha = float(fallback_rgba[3]) if alpha_mode == "BLEND" else 1.0
            geom_node = nt.nodes.new("ShaderNodeNewGeometry")
            geom_node.location = (-360, -220)
            sub_node = nt.nodes.new("ShaderNodeMath")
            sub_node.operation = "SUBTRACT"
            sub_node.location = (-160, -220)
            sub_node.inputs[0].default_value = 1.0
            nt.links.new(geom_node.outputs["Backfacing"], sub_node.inputs[1])

            mul_node = nt.nodes.new("ShaderNodeMath")
            mul_node.operation = "MULTIPLY"
            mul_node.location = (-160, -60)
            mul_node.inputs[0].default_value = base_alpha
            nt.links.new(sub_node.outputs["Value"], mul_node.inputs[1])
            nt.links.new(mul_node.outputs["Value"], bsdf.inputs["Alpha"])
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


def ensure_glass_backface_culling(context: bpy.types.Context | None = None) -> None:
    """Keep backfaces of glass/cutout Offsite blocks invisible in Workbench SOLID, EEVEE, and Cycles."""
    try:
        materials = list(bpy.data.materials)
    except AttributeError:
        materials = []

    for mat in materials:
        if not mat.name.startswith("OffsiteMat_") or not mat.name.endswith(("_cutout", "_blend")):
            continue
        mat.use_backface_culling = True
        if hasattr(mat, "use_transparent_shadow"):
            mat.use_transparent_shadow = True
        if not mat.use_nodes or mat.node_tree is None:
            continue
        nt = mat.node_tree
        if any(n.bl_idname == "ShaderNodeNewGeometry" for n in nt.nodes):
            continue
        bsdf = next((n for n in nt.nodes if n.bl_idname == "ShaderNodeBsdfPrincipled"), None)
        if bsdf is None or "Alpha" not in bsdf.inputs:
            continue
        tex_node = next((n for n in nt.nodes if n.bl_idname == "ShaderNodeTexImage"), None)
        alpha_in = bsdf.inputs["Alpha"]
        for link in list(alpha_in.links):
            nt.links.remove(link)

        geom_node = nt.nodes.new("ShaderNodeNewGeometry")
        geom_node.location = (-360, -240)
        sub_node = nt.nodes.new("ShaderNodeMath")
        sub_node.operation = "SUBTRACT"
        sub_node.location = (-160, -220)
        sub_node.inputs[0].default_value = 1.0
        nt.links.new(geom_node.outputs["Backfacing"], sub_node.inputs[1])

        mul_node = nt.nodes.new("ShaderNodeMath")
        mul_node.operation = "MULTIPLY"
        mul_node.location = (-160, -60)
        if tex_node is not None:
            nt.links.new(tex_node.outputs["Alpha"], mul_node.inputs[0])
        else:
            mul_node.inputs[0].default_value = float(mat.diffuse_color[3]) if mat.name.endswith("_blend") else 1.0
        nt.links.new(sub_node.outputs["Value"], mul_node.inputs[1])
        nt.links.new(mul_node.outputs["Value"], alpha_in)
        if tex_node is not None:
            nt.nodes.active = tex_node

    screens: list[bpy.types.Screen] = []
    if context is not None and getattr(context, "screen", None) is not None:
        screens.append(context.screen)
    wm = getattr(bpy.context, "window_manager", None)
    if wm is not None:
        for win in wm.windows:
            if win.screen is not None and win.screen not in screens:
                screens.append(win.screen)
    for scr in screens:
        for area in scr.areas:
            if area.type == "VIEW_3D":
                for space in area.spaces:
                    if space.type == "VIEW_3D" and space.shading.type == "SOLID":
                        space.shading.show_backface_culling = True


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
                else:
                    lu = 1.0 - (co.y - min_co[1]) / max(sy, 1e-6)
                    lv = (co.z - min_co[2]) / max(sz, 1e-6)
                loop[uv_layer].uv = (u0 + lu * (u1 - u0), v0 + lv * (v1 - v0))
        else:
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
                else:
                    u, v = 0.5 - co.y, co.z + 0.5
                loop[uv_layer].uv = (u, v)


def _stamp_offsite_mesh_attributes(
    mesh: bpy.types.Mesh,
    block_id: str,
    waterlogged: bool = False,
    rail_meta: int = -1,
    cull_gid: int = 0,
) -> None:
    """Stamp native Blender POINT INT attributes so block identity & vertices survive Ctrl+J, Geometry Nodes, Array & Mirror."""
    n_verts = len(mesh.vertices)
    if n_verts == 0:
        return
    bid_h = block_id_hash(block_id)
    wl_val = 1 if waterlogged else 0

    for attr_name in (ATTR_BLOCK_ID, ATTR_VERT_IDX, ATTR_WATERLOGGED, ATTR_RAIL_META, ATTR_CULL_GID):
        existing_attr = mesh.attributes.get(attr_name)
        if existing_attr is not None:
            mesh.attributes.remove(existing_attr)

    a_bid = mesh.attributes.new(ATTR_BLOCK_ID, "INT", "POINT")
    a_vid = mesh.attributes.new(ATTR_VERT_IDX, "INT", "POINT")
    a_wl = mesh.attributes.new(ATTR_WATERLOGGED, "INT", "POINT")
    a_cg = mesh.attributes.new(ATTR_CULL_GID, "INT", "POINT")
    a_bid.data.foreach_set("value", [bid_h] * n_verts)
    a_vid.data.foreach_set("value", list(range(n_verts)))
    a_wl.data.foreach_set("value", [wl_val] * n_verts)
    a_cg.data.foreach_set("value", [int(cull_gid)] * n_verts)
    if rail_meta >= 0:
        a_rm = mesh.attributes.new(ATTR_RAIL_META, "INT", "POINT")
        a_rm.data.foreach_set("value", [int(rail_meta)] * n_verts)


def _rail_texture_and_emission(block_id: str, variant: str, powered: bool) -> tuple[str, float]:
    if block_id == "minecraft:rail":
        return ("rail_normal_turned" if variant == "CURVE" else "rail_normal"), 0.0
    if block_id == "minecraft:golden_rail":
        return ("rail_golden_powered", 0.8) if powered else ("rail_golden", 0.0)
    if block_id == "minecraft:detector_rail":
        return ("rail_detector_powered", 0.5) if powered else ("rail_detector", 0.0)
    if block_id == "minecraft:activator_rail":
        return ("rail_activator_powered", 0.8) if powered else ("rail_activator", 0.0)
    return "rail_normal", 0.0


def ensure_rail_mesh(
    scene: bpy.types.Scene,
    block_id: str,
    variant: str = "FLAT",
    powered: bool = False,
    waterlogged: bool = False,
    rebuild: bool = False,
    mesh_yaw_deg: int = 0,
) -> bpy.types.Mesh:
    """Get or build the shared 3D FLAT, 45-degree SLOPE, or CURVE official-textured rail Mesh datablock."""
    bdef = get_block_def(scene, block_id)
    v_norm = variant.upper() if variant.upper() in VARIANT_STR_TO_INT else "FLAT"
    if not can_rail_curve(block_id) and v_norm == "CURVE":
        v_norm = "FLAT"
    yaw_norm = int(round(mesh_yaw_deg / 90.0) * 90) % 360
    is_pw = bool(powered) and (block_id != "minecraft:rail")
    wl_suffix = "_wl" if waterlogged else ""
    pw_suffix = "_pw" if is_pw else ""
    yaw_suffix = f"_y{yaw_norm}" if yaw_norm else ""
    mesh_name = f"OffsiteMesh_{sanitize_slug(bdef.block_id)}_{v_norm.lower()}{yaw_suffix}{pw_suffix}{wl_suffix}"

    existing = bpy.data.meshes.get(mesh_name)
    if (
        existing is not None
        and not rebuild
        and len(existing.vertices) == 8
        and len(existing.materials) > 0
        and ATTR_BLOCK_ID in existing.attributes
        and ATTR_RAIL_META in existing.attributes
        and ATTR_CULL_GID in existing.attributes
    ):
        return existing

    mesh = existing if existing is not None else bpy.data.meshes.new(mesh_name)
    mesh.clear_geometry()
    mesh.materials.clear()

    tex_key, emission = _rail_texture_and_emission(block_id, v_norm, is_pw)
    mat = _get_or_create_textured_material(
        tex_key=tex_key,
        fallback_rgba=bdef.color,
        emission=emission,
        alpha_mode="CUTOUT",
    )
    mesh.materials.append(mat)
    face_mats = {k: 0 for k in ("top", "bottom", "north", "south", "east", "west")}

    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")
    _add_uv_box(bm, uv_layer, (-0.5, -0.5, -0.5), (0.5, 0.5, -0.4375), face_mats)
    if v_norm == "SLOPE":
        # Shear +Z smoothly along +Y so low South edge sits at z=-0.5..-0.4375 and high North edge climbs to z=+0.5..+0.5625
        for v in bm.verts:
            v.co.z += (v.co.y + 0.5) * 1.0
    if yaw_norm:
        rot_m = Matrix.Rotation(math.radians(yaw_norm), 4, "Z")
        for v in bm.verts:
            v.co = rot_m @ v.co
    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()

    rail_meta = (VARIANT_STR_TO_INT[v_norm] << 1) | (1 if is_pw else 0)
    _stamp_offsite_mesh_attributes(mesh, bdef.block_id, waterlogged=waterlogged, rail_meta=rail_meta, cull_gid=0)
    mesh["offsite_canonical_verts"] = len(mesh.vertices)
    mesh.update()
    return mesh


def ensure_block_mesh(
    scene: bpy.types.Scene,
    block_id: str,
    rebuild: bool = False,
    waterlogged: bool = False,
    face_mask: int = FACE_ALL,
) -> bpy.types.Mesh:
    """Get or build the shared official-textured Mesh datablock for a Bedrock block_id."""
    bdef = get_block_def(scene, block_id)
    if bdef.shape == "RAIL" or is_rail_block_id(bdef.block_id):
        return ensure_rail_mesh(scene, bdef.block_id, variant="FLAT", powered=False, waterlogged=waterlogged, rebuild=rebuild)
    mask = int(face_mask) & FACE_ALL
    wl_suffix = "_wl" if waterlogged else ""
    mask_suffix = "" if mask == FACE_ALL else f"_fm{mask}"
    mesh_name = f"OffsiteMesh_{sanitize_slug(bdef.block_id)}{wl_suffix}{mask_suffix}"
    existing = bpy.data.meshes.get(mesh_name)
    if (
        existing is not None
        and not rebuild
        and len(existing.vertices) > 0
        and len(existing.materials) > 0
        and ATTR_BLOCK_ID in existing.attributes
        and ATTR_VERT_IDX in existing.attributes
        and ATTR_CULL_GID in existing.attributes
        and existing.get("offsite_face_mask", FACE_ALL) == mask
    ):
        return existing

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
    eff_alpha = "BLEND" if (bdef.shape == "GLASS" and bdef.alpha_mode == "OPAQUE") else bdef.alpha_mode
    key_to_slot: dict[str, int] = {}
    face_mats: dict[str, int] = {}
    for fkey, tkey in face_tex_keys.items():
        if tkey not in key_to_slot:
            mat = _get_or_create_textured_material(
                tex_key=tkey,
                fallback_rgba=bdef.color,
                emission=bdef.emission,
                alpha_mode=eff_alpha,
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
        _add_uv_box(bm, uv_layer, (-0.5, -0.5, -0.5), (0.5, 0.5, 0.0), face_mats)
        _add_uv_box(bm, uv_layer, (-0.5, 0.0, 0.0), (0.5, 0.5, 0.5), face_mats)
    elif shape == "PANE":
        _add_uv_box(bm, uv_layer, (-0.5, -0.0625, -0.5), (0.5, 0.0625, 0.5), face_mats)
    elif shape == "FENCE":
        _add_uv_box(bm, uv_layer, (-0.125, -0.125, -0.5), (0.125, 0.125, 0.5), face_mats)
        _add_uv_box(bm, uv_layer, (-0.5, -0.0625, 0.1875), (0.5, 0.0625, 0.375), face_mats)
        _add_uv_box(bm, uv_layer, (-0.5, -0.0625, -0.25), (0.5, 0.0625, -0.0625), face_mats)
    elif shape == "WALL":
        _add_uv_box(bm, uv_layer, (-0.25, -0.25, -0.5), (0.25, 0.25, 0.5), face_mats)
        _add_uv_box(bm, uv_layer, (-0.5, -0.1875, -0.5), (0.5, 0.1875, 0.375), face_mats)
    elif shape == "FENCE_GATE":
        _add_uv_box(bm, uv_layer, (-0.5, -0.0625, -0.1875), (-0.375, 0.0625, 0.5), face_mats)
        _add_uv_box(bm, uv_layer, (0.375, -0.0625, -0.1875), (0.5, 0.0625, 0.5), face_mats)
        _add_uv_box(bm, uv_layer, (-0.375, -0.0625, -0.125), (0.375, 0.0625, 0.4375), face_mats)
    elif shape == "TRAPDOOR":
        _add_uv_box(bm, uv_layer, (-0.5, -0.5, -0.5), (0.5, 0.5, -0.3125), face_mats)
    elif shape == "CHAIN":
        _add_uv_box(bm, uv_layer, (-0.09375, -0.09375, -0.5), (0.09375, 0.09375, 0.5), face_mats)
    elif shape == "ROD":
        _add_uv_box(bm, uv_layer, (-0.25, -0.25, -0.5), (0.25, 0.25, -0.375), face_mats)
        _add_uv_box(bm, uv_layer, (-0.0625, -0.0625, -0.375), (0.0625, 0.0625, 0.5), face_mats)
    elif shape == "LANTERN":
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
    if mask != FACE_ALL:
        to_remove = []
        for f in bm.faces:
            n = f.normal
            if n.x > 0.7:
                bit = FACE_EAST
            elif n.x < -0.7:
                bit = FACE_WEST
            elif n.y > 0.7:
                bit = FACE_NORTH
            elif n.y < -0.7:
                bit = FACE_SOUTH
            elif n.z > 0.7:
                bit = FACE_TOP
            else:
                bit = FACE_BOTTOM
            if not (mask & bit):
                to_remove.append(f)
        for f in to_remove:
            bm.faces.remove(f)
        # Remove orphaned 0-face interior wire edges while preserving all 8 canonical vertices
        for e in [edge for edge in bm.edges if len(edge.link_faces) == 0]:
            bm.edges.remove(e)
    bm.to_mesh(mesh)
    bm.free()
    cull_gid = connected_glass_cull_gid(scene, bdef.block_id)
    _stamp_offsite_mesh_attributes(mesh, bdef.block_id, waterlogged=waterlogged, cull_gid=cull_gid)
    mesh["offsite_canonical_verts"] = len(mesh.vertices)
    mesh["offsite_face_mask"] = mask
    mesh.update()
    return mesh


_CANONICAL_SHAPE_GEOM_CACHE: dict[str, tuple[int, list[Vector], Vector, tuple | None]] = {}


def _get_canonical_shape_geom(shape: str) -> tuple[int, list[Vector], Vector, tuple | None]:
    """Return immutable canonical (n_verts, pts, mid, basis) for a block shape, immune to user Ctrl+J mesh joins."""
    cached = _CANONICAL_SHAPE_GEOM_CACHE.get(shape)
    if cached is not None:
        return cached
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")
    dummy_mats = {k: 0 for k in ("top", "bottom", "north", "south", "east", "west")}
    if shape == "SLAB":
        _add_uv_box(bm, uv_layer, (-0.5, -0.5, -0.5), (0.5, 0.5, 0.0), dummy_mats)
    elif shape == "STAIR":
        _add_uv_box(bm, uv_layer, (-0.5, -0.5, -0.5), (0.5, 0.5, 0.0), dummy_mats)
        _add_uv_box(bm, uv_layer, (-0.5, 0.0, 0.0), (0.5, 0.5, 0.5), dummy_mats)
    elif shape == "PANE":
        _add_uv_box(bm, uv_layer, (-0.5, -0.0625, -0.5), (0.5, 0.0625, 0.5), dummy_mats)
    elif shape == "FENCE":
        _add_uv_box(bm, uv_layer, (-0.125, -0.125, -0.5), (0.125, 0.125, 0.5), dummy_mats)
        _add_uv_box(bm, uv_layer, (-0.5, -0.0625, 0.1875), (0.5, 0.0625, 0.375), dummy_mats)
        _add_uv_box(bm, uv_layer, (-0.5, -0.0625, -0.25), (0.5, 0.0625, -0.0625), dummy_mats)
    elif shape == "WALL":
        _add_uv_box(bm, uv_layer, (-0.25, -0.25, -0.5), (0.25, 0.25, 0.5), dummy_mats)
        _add_uv_box(bm, uv_layer, (-0.5, -0.1875, -0.5), (0.5, 0.1875, 0.375), dummy_mats)
    elif shape == "FENCE_GATE":
        _add_uv_box(bm, uv_layer, (-0.5, -0.0625, -0.1875), (-0.375, 0.0625, 0.5), dummy_mats)
        _add_uv_box(bm, uv_layer, (0.375, -0.0625, -0.1875), (0.5, 0.0625, 0.5), dummy_mats)
        _add_uv_box(bm, uv_layer, (-0.375, -0.0625, -0.125), (0.375, 0.0625, 0.4375), dummy_mats)
    elif shape == "TRAPDOOR":
        _add_uv_box(bm, uv_layer, (-0.5, -0.5, -0.5), (0.5, 0.5, -0.3125), dummy_mats)
    elif shape == "CHAIN":
        _add_uv_box(bm, uv_layer, (-0.09375, -0.09375, -0.5), (0.09375, 0.09375, 0.5), dummy_mats)
    elif shape == "ROD":
        _add_uv_box(bm, uv_layer, (-0.25, -0.25, -0.5), (0.25, 0.25, -0.375), dummy_mats)
        _add_uv_box(bm, uv_layer, (-0.0625, -0.0625, -0.375), (0.0625, 0.0625, 0.5), dummy_mats)
    elif shape == "LANTERN":
        _add_uv_box(bm, uv_layer, (-0.1875, -0.1875, -0.50), (0.1875, 0.1875, -0.0625), dummy_mats)
        _add_uv_box(bm, uv_layer, (-0.125, -0.125, -0.0625), (0.125, 0.125, 0.0625), dummy_mats)
        _add_uv_box(bm, uv_layer, (-0.0625, -0.0625, 0.0625), (0.0625, 0.0625, 0.25), dummy_mats)
    elif shape == "TORCH":
        _add_uv_box(bm, uv_layer, (-0.0625, -0.0625, -0.50), (0.0625, 0.0625, 0.125), dummy_mats)
    elif shape in ("RAIL", "RAIL_FLAT", "RAIL_CURVE"):
        _add_uv_box(bm, uv_layer, (-0.5, -0.5, -0.5), (0.5, 0.5, -0.4375), dummy_mats)
    elif shape == "RAIL_SLOPE":
        _add_uv_box(bm, uv_layer, (-0.5, -0.5, -0.5), (0.5, 0.5, -0.4375), dummy_mats)
        for v in bm.verts:
            v.co.z += (v.co.y + 0.5) * 1.0
    else:
        _add_uv_box(bm, uv_layer, (-0.5, -0.5, -0.5), (0.5, 0.5, 0.5), dummy_mats)

    pts = [v.co.copy() for v in bm.verts]
    bm.free()
    bmin = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    bmax = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    bmid = (bmin + bmax) * 0.5
    res = (len(pts), pts, bmid, _find_basis_vertex_indices(pts, bmid))
    _CANONICAL_SHAPE_GEOM_CACHE[shape] = res
    return res


def ensure_compass(scene: bpy.types.Scene) -> bpy.types.Object:
    """Create a non-selectable wireframe origin block outline [-0.5, 0.5]^3 + North (+Y) / East (+X) compass."""
    build_col = ensure_build_collection(scene)
    obj = bpy.data.objects.get(COMPASS_OBJECT_NAME)
    if obj is None:
        mesh = bpy.data.meshes.new(f"{COMPASS_OBJECT_NAME}_Mesh")
        verts = [
            (-0.5, -0.5, -0.5), (0.5, -0.5, -0.5), (0.5, 0.5, -0.5), (-0.5, 0.5, -0.5),
            (-0.5, -0.5, 0.5), (0.5, -0.5, 0.5), (0.5, 0.5, 0.5), (-0.5, 0.5, 0.5),
            (0.0, 0.5, -0.48), (0.0, 2.2, -0.48), (-0.3, 1.75, -0.48), (0.3, 1.75, -0.48),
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
    prefs = getattr(context, "preferences", None)
    if prefs is not None and hasattr(prefs, "edit") and hasattr(prefs.edit, "use_mouse_depth_cursor"):
        prefs.edit.use_mouse_depth_cursor = True

    if context.screen is not None:
        for area in context.screen.areas:
            if area.type == "VIEW_3D":
                for space in area.spaces:
                    if space.type == "VIEW_3D":
                        space.overlay.grid_scale = 1.0
                        if space.shading.type == "SOLID":
                            space.shading.color_type = "TEXTURE"
                            space.shading.show_backface_culling = True
    ensure_glass_backface_culling(context)


def spawn_block_object(
    context: bpy.types.Context,
    block_id: str,
    location: tuple[float, float, float] = (0.0, 0.0, 0.0),
    rotation_euler: tuple[float, float, float] = (0.0, 0.0, 0.0),
    waterlogged: bool = False,
    raw_states: TagCompound | None = None,
    block_entity: TagCompound | None = None,
    collection: bpy.types.Collection | None = None,
    select: bool = True,
    rail_direction: int | None = None,
    rail_powered: bool = False,
    sync_rails: bool = True,
    sync_glass: bool = True,
) -> bpy.types.Object:
    """Spawn a real, selectable native Blender block object sharing the official-textured block mesh."""
    scene = context.scene
    is_rail = is_rail_block_id(block_id)
    rdir = 0
    if is_rail:
        if rail_direction is not None:
            rdir = int(rail_direction)
        elif raw_states is not None and "rail_direction" in raw_states and isinstance(raw_states["rail_direction"], TagInt):
            rdir = int(raw_states["rail_direction"].value)
        if not can_rail_curve(block_id) and rdir > 5:
            rdir = 0
        if raw_states is not None and "rail_data_bit" in raw_states and isinstance(raw_states["rail_data_bit"], TagByte):
            rail_powered = bool(raw_states["rail_data_bit"].value)
        variant, rail_euler = rail_direction_to_variant_and_euler(rdir)
        mesh = ensure_rail_mesh(scene, block_id, variant=variant, powered=rail_powered, waterlogged=bool(waterlogged))
        if rail_direction is not None or raw_states is not None:
            rotation_euler = rail_euler
    else:
        mesh = ensure_block_mesh(scene, block_id, waterlogged=bool(waterlogged))

    short = block_id.split(":", 1)[-1]
    obj = bpy.data.objects.new(short, mesh)
    obj.location = (float(location[0]), float(location[1]), float(location[2]))
    obj.rotation_euler = (float(rotation_euler[0]), float(rotation_euler[1]), float(rotation_euler[2]))

    props = obj.offsite_block
    with suppress_rail_sync():
        props.is_offsite_block = True
        props.is_offsite_group = False
        props.block_id = block_id
        props.waterlogged = bool(waterlogged)
        props.rail_direction = rdir
        props.rail_powered = bool(rail_powered)
        props.rail_manual_lock = False
        props.raw_states_b64 = encode_nbt_b64(raw_states)
        props.block_entity_b64 = encode_nbt_b64(block_entity)
        props.block_entity_summary = summarize_block_entity(block_entity)
        props.imported_rot_euler = (float(rotation_euler[0]), float(rotation_euler[1]), float(rotation_euler[2]))
    obj["offsite_block_id"] = block_id

    if collection is not None:
        target_col = collection
    elif is_group_edit_active(scene):
        target_col = bpy.data.collections.get(scene.offsite.editing_group_collection) or ensure_build_collection(scene)
    else:
        target_col = ensure_build_collection(scene)
    target_col.objects.link(obj)

    if select:
        for other in list(context.selected_objects):
            other.select_set(False)
        obj.select_set(True)
        context.view_layer.objects.active = obj

    if is_rail and sync_rails:
        sync_scene_rails(scene, newly_touched=[obj])
    if sync_glass and is_connected_glass_block(scene, block_id):
        sync_scene_glass(scene, force=True)

    return obj


def replace_block_object_type(
    scene: bpy.types.Scene,
    obj: bpy.types.Object,
    new_block_id: str,
    sync_glass: bool = True,
    sync_rails: bool = True,
) -> None:
    """Swap an existing Offsite block object's mesh & block_id while preserving transforms & clearing stale NBT."""
    old_id = get_object_block_id(obj)
    wl = get_object_waterlogged(obj)
    props = obj.offsite_block
    if is_rail_block_id(new_block_id):
        rdir = int(props.rail_direction) if is_rail_block_id(old_id) else 0
        if not can_rail_curve(new_block_id) and rdir > 5:
            rdir = 0
        variant, _ = rail_direction_to_variant_and_euler(rdir)
        mesh = ensure_rail_mesh(scene, new_block_id, variant=variant, powered=bool(props.rail_powered), waterlogged=wl)
    else:
        mesh = ensure_block_mesh(scene, new_block_id, waterlogged=wl)
    obj.data = mesh
    props.is_offsite_block = True
    props.block_id = new_block_id
    if old_id != new_block_id:
        props.raw_states_b64 = ""
        props.block_entity_b64 = ""
        props.block_entity_summary = ""
    obj["offsite_block_id"] = new_block_id
    if sync_rails and (is_rail_block_id(new_block_id) or is_rail_block_id(old_id)):
        sync_scene_rails(scene, newly_touched=[obj])
    if sync_glass and (is_connected_glass_block(scene, new_block_id) or is_connected_glass_block(scene, old_id)):
        sync_scene_glass(scene, force=True)


def _fork_group_collection_for_hosts(
    context: bpy.types.Context,
    sub_col: bpy.types.Collection,
    hosts_to_fork: list[bpy.types.Object],
) -> bpy.types.Collection:
    """Copy-on-write fork a shared OffsiteGroup_XX collection & Geometry Nodes tree for selected duplicate hosts."""
    scene = context.scene
    groups_root = ensure_groups_collection(scene, context.view_layer)

    idx = 1
    while bpy.data.collections.get(f"OffsiteGroup_{idx:02d}") is not None:
        idx += 1
    new_sub_col = bpy.data.collections.new(f"OffsiteGroup_{idx:02d}")
    groups_root.children.link(new_sub_col)

    for member in list(sub_col.objects):
        dup = member.copy()
        if dup.data is not None and is_offsite_block_object(dup):
            bid = get_object_block_id(dup)
            n_canon, _, _, _ = _get_canonical_shape_geom(get_block_def(scene, bid).shape)
            if len(dup.data.vertices) > n_canon:
                dup.data = dup.data.copy()
        new_sub_col.objects.link(dup)

    if not is_group_edit_active(scene):
        lc = _find_layer_collection(context.view_layer.layer_collection, GROUPS_COLLECTION)
        if lc is not None:
            lc.exclude = True

    copied_ng_map: dict[int, bpy.types.NodeTree] = {}
    for host in hosts_to_fork:
        host.offsite_block.group_collection_name = new_sub_col.name
        mod = host.modifiers.get("OffsiteGroupSource")
        if mod is None or mod.type != "NODES":
            mod = next((m for m in host.modifiers if m.type == "NODES" and getattr(m, "node_group", None)), None)
        if mod is not None and getattr(mod, "node_group", None) is not None:
            orig_ng = mod.node_group
            key = orig_ng.as_pointer()
            new_ng = copied_ng_map.get(key)
            if new_ng is None:
                new_ng = orig_ng.copy()
                for node in new_ng.nodes:
                    if node.bl_idname == "GeometryNodeCollectionInfo":
                        node.inputs["Collection"].default_value = new_sub_col
                        break
                copied_ng_map[key] = new_ng
            mod.node_group = new_ng

    return new_sub_col


def replace_selected_offsite_objects(
    context: bpy.types.Context,
    targets: list[bpy.types.Object],
    new_block_id: str,
) -> tuple[int, int, int]:
    """Swap selected Offsite blocks and BlockGroups to new_block_id, preserving transforms, modifiers, rails, & glass.

    Returns (direct_block_count, group_count, swapped_group_member_block_count).
    """
    scene = context.scene
    valid_targets = [o for o in targets if is_offsite_exportable_object(o)]
    if not valid_targets:
        return 0, 0, 0

    direct_blocks = [o for o in valid_targets if is_offsite_block_object(o)]
    top_groups = [o for o in valid_targets if is_offsite_group_object(o)]
    active_before = context.view_layer.objects.active

    # If swapping closed/top-level BlockGroups while Tab edit mode is open, commit edit mode first so local coords match
    if top_groups and is_group_edit_active(scene):
        exit_group_edit_mode(context)

    swapping_hosts: set[bpy.types.Object] = set(top_groups)
    ordered_hosts: list[bpy.types.Object] = list(top_groups)
    pending_hosts: list[bpy.types.Object] = list(top_groups)
    processed_cols: set[str] = set()
    swapped_group_blocks = 0
    any_rail_change = False
    touched_direct_rails: list[bpy.types.Object] = []

    with suppress_glass_sync():
        # 1. BFS across top-level and nested BlockGroups (with copy-on-write isolation for Shift+D duplicates)
        while pending_hosts:
            by_col: dict[str, list[bpy.types.Object]] = {}
            for h in pending_hosts:
                cname = str(h.offsite_block.group_collection_name or "")
                if cname:
                    by_col.setdefault(cname, []).append(h)
            pending_hosts = []

            all_live_groups = [o for o in bpy.data.objects if o.users > 0 and is_offsite_group_object(o)]
            for col_name, col_hosts in by_col.items():
                sub_col = bpy.data.collections.get(col_name)
                if sub_col is None:
                    continue
                has_external_user = any(
                    o not in swapping_hosts and o.offsite_block.group_collection_name == col_name
                    for o in all_live_groups
                )
                if has_external_user:
                    sub_col = _fork_group_collection_for_hosts(context, sub_col, col_hosts)
                    col_name = sub_col.name
                if col_name in processed_cols:
                    continue
                processed_cols.add(col_name)

                col_had_rail = False
                for member in list(sub_col.objects):
                    if is_offsite_block_object(member):
                        old_bid = get_object_block_id(member)
                        if is_rail_block_id(old_bid) or is_rail_block_id(new_block_id):
                            col_had_rail = True
                            any_rail_change = True
                        replace_block_object_type(
                            scene,
                            member,
                            new_block_id,
                            sync_glass=False,
                            sync_rails=False,
                        )
                        member.update_tag(refresh={"OBJECT", "DATA"})
                        swapped_group_blocks += 1
                    elif is_offsite_group_object(member) and member not in swapping_hosts:
                        swapping_hosts.add(member)
                        ordered_hosts.append(member)
                        pending_hosts.append(member)

                if is_rail_block_id(new_block_id) and col_had_rail:
                    sync_collection_rails(scene, sub_col)

        # 2. Swap directly selected single Offsite block objects (including unlocked blocks inside Tab edit mode)
        for obj in direct_blocks:
            old_bid = get_object_block_id(obj)
            if is_rail_block_id(old_bid) or is_rail_block_id(new_block_id):
                any_rail_change = True
                touched_direct_rails.append(obj)
            replace_block_object_type(
                scene,
                obj,
                new_block_id,
                sync_glass=False,
                sync_rails=False,
            )

        # 3. Sync OffsiteGlassCull modifier & depsgraph tags on all swapped BlockGroups (children before parents)
        for h in reversed(ordered_hosts):
            if group_has_connected_glass(scene, h):
                ensure_object_glass_cull_modifier(h)
            else:
                remove_object_glass_cull_modifier(h)
            h.update_tag(refresh={"OBJECT", "DATA"})

    if any_rail_change:
        sync_scene_rails(scene, newly_touched=touched_direct_rails or None)
    sync_scene_glass(scene, force=True)

    # Restore user selection on valid targets (especially if Tab edit mode exited cleanly)
    for o in list(context.selected_objects):
        if o not in valid_targets:
            o.select_set(False)
    for o in valid_targets:
        if o.name in scene.objects and not o.hide_select:
            o.select_set(True)
    if active_before is not None and active_before in valid_targets and active_before.name in scene.objects:
        context.view_layer.objects.active = active_before
    elif valid_targets and valid_targets[0].name in scene.objects:
        context.view_layer.objects.active = valid_targets[0]

    return len(direct_blocks), len(top_groups), swapped_group_blocks


def count_offsite_blocks(scene: bpy.types.Scene) -> int:
    return sum(
        1
        for obj in scene.objects
        if is_offsite_block_object(obj) and not _is_object_in_groups_library(obj)
    )


def count_offsite_groups(scene: bpy.types.Scene) -> int:
    return sum(
        1
        for obj in scene.objects
        if is_offsite_group_object(obj) and not _is_object_in_groups_library(obj)
    )


def count_preserved_containers(scene: bpy.types.Scene) -> int:
    return sum(
        1
        for obj in scene.objects
        if is_offsite_block_object(obj) and bool(obj.offsite_block.block_entity_b64)
    )


def create_native_block_group(
    context: bpy.types.Context,
    members: list[bpy.types.Object],
    group_name: str = "BlockGroup",
) -> bpy.types.Object:
    """Group Offsite block objects into a native Blender Collection + Geometry Nodes host Mesh supporting Array/Mirror/etc."""
    scene = context.scene
    build_col = ensure_build_collection(scene)
    groups_root = ensure_groups_collection(scene, context.view_layer)

    # Create unique sub-collection for group source members
    idx = 1
    while bpy.data.collections.get(f"OffsiteGroup_{idx:02d}") is not None:
        idx += 1
    sub_col_name = f"OffsiteGroup_{idx:02d}"
    sub_col = bpy.data.collections.new(sub_col_name)
    groups_root.children.link(sub_col)

    # Anchor group origin at the exact min corner of all members so G/R/Array/Mirror act around the group itself
    min_x = min(round(float(o.location.x), 4) for o in members)
    min_y = min(round(float(o.location.y), 4) for o in members)
    min_z = min(round(float(o.location.z), 4) for o in members)
    pivot = Vector((min_x, min_y, min_z))

    for obj in members:
        # Ensure up-to-date tagged full-6-face mesh before moving into the group collection
        if is_offsite_block_object(obj) and obj.data is not None:
            bid = get_object_block_id(obj)
            bdef = get_block_def(scene, bid)
            n_canon, _, _, _ = _get_canonical_shape_geom(bdef.shape)
            is_single_mesh = len(obj.data.vertices) <= n_canon
            if is_single_mesh and (
                ATTR_BLOCK_ID not in obj.data.attributes
                or ATTR_CULL_GID not in obj.data.attributes
                or (is_connected_glass_block(scene, bid) and obj.data.get("offsite_face_mask", FACE_ALL) != FACE_ALL)
            ):
                obj.data = ensure_block_mesh(scene, bid, waterlogged=get_object_waterlogged(obj), face_mask=FACE_ALL)
        obj.location = obj.location - pivot
        for col in list(obj.users_collection):
            col.objects.unlink(obj)
        sub_col.objects.link(obj)

    # Ensure Offsite_Groups stays excluded in view_layer so source members don't double-render
    lc = _find_layer_collection(context.view_layer.layer_collection, GROUPS_COLLECTION)
    if lc is not None:
        lc.exclude = True

    host_mesh = bpy.data.meshes.new(f"{group_name}_{idx:02d}_Mesh")
    host = bpy.data.objects.new(f"{group_name}_{idx:02d}", host_mesh)
    host.location = pivot
    host.offsite_block.is_offsite_block = False
    host.offsite_block.is_offsite_group = True
    host.offsite_block.group_collection_name = sub_col.name
    build_col.objects.link(host)

    # Native Geometry Nodes modifier: Collection Info (ORIGINAL) -> Realize Instances -> Group Output
    gn_mod = host.modifiers.new("OffsiteGroupSource", "NODES")
    ng = bpy.data.node_groups.new(f"OffsiteGroupTree_{idx:02d}", "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    n_col = ng.nodes.new("GeometryNodeCollectionInfo")
    n_col.location = (-240, 0)
    n_col.inputs["Collection"].default_value = sub_col
    n_col.inputs["Separate Children"].default_value = True
    n_col.inputs["Reset Children"].default_value = False
    n_col.transform_space = "ORIGINAL"
    n_real = ng.nodes.new("GeometryNodeRealizeInstances")
    n_real.location = (0, 0)
    n_out = ng.nodes.new("NodeGroupOutput")
    n_out.location = (220, 0)
    ng.links.new(n_col.outputs["Instances"], n_real.inputs["Geometry"])
    ng.links.new(n_real.outputs["Geometry"], n_out.inputs["Geometry"])
    gn_mod.node_group = ng

    if group_has_connected_glass(scene, host):
        ensure_object_glass_cull_modifier(host)

    for other in list(context.selected_objects):
        other.select_set(False)
    host.select_set(True)
    context.view_layer.objects.active = host
    sync_scene_glass(scene, force=True)
    return host


def _get_group_collection_info_node(host: bpy.types.Object):
    mod = host.modifiers.get("OffsiteGroupSource")
    if mod is None or mod.type != "NODES":
        mod = next((m for m in host.modifiers if m.type == "NODES" and getattr(m, "node_group", None)), None)
    if mod is None or getattr(mod, "node_group", None) is None:
        return None
    for node in mod.node_group.nodes:
        if node.bl_idname == "GeometryNodeCollectionInfo":
            return node
    return None


def enter_group_edit_mode(context: bpy.types.Context, host: bpy.types.Object) -> tuple[bool, str]:
    """Unlock a BlockGroup's source blocks IN-PLACE at the host's world transform while keeping modifiers live."""
    scene = context.scene
    if not is_offsite_group_object(host):
        return False, "Select an Offsite Block Group first (or press Ctrl+G to group blocks)."

    if is_group_edit_active(scene):
        exit_group_edit_mode(context)

    sub_name = host.offsite_block.group_collection_name
    sub_col = bpy.data.collections.get(sub_name)
    if sub_col is None:
        return False, f"Group source collection '{sub_name}' was not found."

    lc_root = _find_layer_collection(context.view_layer.layer_collection, GROUPS_COLLECTION)
    if lc_root is None:
        return False, "No Offsite_Groups collection exists yet. Group blocks first."

    lc_root.exclude = False
    for clc in lc_root.children:
        clc.exclude = clc.collection.name != sub_col.name
    context.view_layer.update()

    n_col = _get_group_collection_info_node(host)
    if n_col is not None and n_col.transform_space != "RELATIVE":
        m_host = host.matrix_world.copy()
        for member in sub_col.objects:
            member.matrix_world = m_host @ member.matrix_world
        n_col.transform_space = "RELATIVE"

    host.display_type = "WIRE"
    host.hide_select = True
    scene.offsite.editing_group_collection = sub_col.name
    scene.offsite.editing_group_host = host.name
    context.view_layer.update()

    for other in list(context.selected_objects):
        other.select_set(False)
    members = list(sub_col.objects)
    for member in members:
        member.select_set(True)
    if members:
        context.view_layer.objects.active = members[0]

    sync_scene_rails(scene, seed_only=True)
    sync_scene_glass(scene, force=True)
    return True, f"Editing '{host.name}' in-place ({len(members)} block(s)). Press Tab when done."


def exit_group_edit_mode(context: bpy.types.Context) -> tuple[bpy.types.Object | None, str]:
    """Commit in-place edits back into local group space, hide Offsite_Groups, and re-select the BlockGroup host."""
    scene = context.scene
    settings = scene.offsite
    sub_name = settings.editing_group_collection
    host_name = settings.editing_group_host

    host = scene.objects.get(host_name) if host_name else None
    if host is None or not is_offsite_group_object(host):
        host = next(
            (
                o
                for o in scene.objects
                if is_offsite_group_object(o) and o.offsite_block.group_collection_name == sub_name
            ),
            None,
        )
    sub_col = bpy.data.collections.get(sub_name) if sub_name else None

    if host is not None:
        context.view_layer.update()
        n_col = _get_group_collection_info_node(host)
        if n_col is not None and n_col.transform_space == "RELATIVE":
            try:
                m_inv = host.matrix_world.inverted()
            except ValueError:
                m_inv = Matrix.Identity(4)
            if sub_col is not None:
                for member in sub_col.objects:
                    member.matrix_world = m_inv @ member.matrix_world
                reset_group_members_face_masks(scene, sub_col)
            n_col.transform_space = "ORIGINAL"
        if group_has_connected_glass(scene, host):
            ensure_object_glass_cull_modifier(host)
        else:
            remove_object_glass_cull_modifier(host)
        host.display_type = "TEXTURED"
        host.hide_select = False

    lc_root = _find_layer_collection(context.view_layer.layer_collection, GROUPS_COLLECTION)
    if lc_root is not None:
        for clc in lc_root.children:
            clc.exclude = False
        lc_root.exclude = True

    settings.editing_group_collection = ""
    settings.editing_group_host = ""
    context.view_layer.update()

    for other in list(context.selected_objects):
        other.select_set(False)
    if host is not None:
        host.select_set(True)
        context.view_layer.objects.active = host

    clear_rail_snapshot(scene)
    sync_scene_rails(scene, seed_only=True)
    clear_glass_snapshot(scene)
    sync_scene_glass(scene, force=True)
    return host, f"Exited group edit for '{host.name if host is not None else sub_name}'."


def _deterministic_color_for_id(block_id: str) -> tuple[float, float, float]:
    h = hashlib.md5(block_id.encode("utf-8")).digest()
    return (0.25 + (h[0] / 255.0) * 0.65, 0.25 + (h[1] / 255.0) * 0.65, 0.25 + (h[2] / 255.0) * 0.65)


def _infer_shape_and_schema(block_id: str, states: TagCompound) -> tuple[str, str]:
    short = block_id.split(":", 1)[-1]
    if short in ("rail", "golden_rail", "detector_rail", "activator_rail") or "rail_direction" in states:
        return "RAIL", ("RAIL_CURVE" if short == "rail" else "RAIL_STRAIGHT")
    if short.endswith("_stairs") or "weirdo_direction" in states:
        return "STAIR", "STAIR"
    if short.endswith("_slab") or "minecraft:vertical_half" in states:
        return "SLAB", "SLAB"
    if short.endswith("_wall") or "wall_post_bit" in states:
        return "WALL", "WALL"
    if "trapdoor" in short:
        return "TRAPDOOR", "TRAPDOOR"
    if "fence_gate" in short:
        return "FENCE_GATE", "FENCE_GATE"
    if short.endswith("_chain"):
        return "CHAIN", "PILLAR"
    if "pillar_axis" in states:
        return "PILLAR", "PILLAR"
    if short.endswith("_pane") or short.endswith("_bars"):
        return "PANE", "NONE"
    if short.endswith("_fence"):
        return "FENCE", "NONE"
    if "hanging" in states:
        return "LANTERN", "LANTERN"
    if short.endswith("_glazed_terracotta"):
        return "CUBE", "GLAZED"
    if short in ("end_rod", "lightning_rod"):
        return "ROD", "FACING6"
    if "copper_bulb" in short:
        return "CUBE", "BULB"
    if "minecraft:cardinal_direction" in states:
        return "CUBE", "CARDINAL"
    return "CUBE", "NONE"


def populate_imported_region(
    context: bpy.types.Context,
    region: ImportedMapRegion,
    clear_existing: bool = True,
) -> tuple[int, int]:
    """Spawn all imported Bedrock map blocks into Blender preserving exact states and container BlockEntities."""
    scene = context.scene
    settings = scene.offsite
    configure_native_blender_environment(context, enable_snap=True)
    build_col = ensure_build_collection(scene)

    if clear_existing:
        settings.editing_group_collection = ""
        settings.editing_group_host = ""
        for obj in list(scene.objects):
            if is_offsite_block_object(obj):
                bpy.data.objects.remove(obj, do_unlink=True)

    # Auto-register any un-cataloged Bedrock block IDs offline (fast, zero blocking HTTP calls)
    known_ids = {b.block_id for b in get_all_block_defs(scene)}
    added_custom = False
    for v in region.voxels:
        if v.block_id in known_ids:
            continue
        known_ids.add(v.block_id)
        shape, schema = _infer_shape_and_schema(v.block_id, v.states)
        rgb = _deterministic_color_for_id(v.block_id)
        item = settings.custom_blocks.add()
        item.block_id = v.block_id
        item.label = v.block_id.split(":", 1)[-1].replace("_", " ").title()
        item.shape = shape
        item.state_schema = schema
        item.color = rgb
        bdef = BlockDef(
            block_id=v.block_id,
            label=item.label,
            category="CUSTOM",
            shape=shape,
            state_schema=schema,
            color=(rgb[0], rgb[1], rgb[2], 1.0),
            textures=FaceTextures.uniform(sanitize_slug(v.block_id)),
        )
        ensure_custom_block_assets(bdef, allow_network=False)
        added_custom = True

    if added_custom:
        reload_icons()

    min_x, min_y, min_z = region.bounds_min
    spawned = 0
    with suppress_glass_sync():
        for v in region.voxels:
            bdef = get_block_def(scene, v.block_id)
            # Inverse of (rx, ry, rz) = (bx, bz, -by) anchored at bounds_min:
            bx = v.wx - min_x
            by = min_z - v.wz
            bz = v.wy - min_y
            rot = bedrock_states_to_blender_euler(bdef.shape, bdef.state_schema, v.states)
            spawn_block_object(
                context,
                v.block_id,
                location=(bx, by, bz),
                rotation_euler=rot,
                waterlogged=v.waterlogged,
                raw_states=v.states,
                block_entity=v.block_entity,
                collection=build_col,
                select=False,
                sync_rails=False,
                sync_glass=False,
            )
            spawned += 1

    # Seed rail tracker with exact imported rail states (preserves existing switches/curves untouched!)
    sync_scene_rails(scene, seed_only=True)
    sync_scene_glass(scene, force=True)

    # Sync export settings so exporting back replaces the exact imported region seamlessly
    settings.target_x = min_x
    settings.target_y = min_y
    settings.target_z = min_z
    settings.anchor_mode = "ORIGIN"
    settings.has_imported_region = True
    settings.replace_imported_region = True
    settings.imported_min = region.bounds_min
    settings.imported_max = region.bounds_max
    settings.imported_dimension = str(region.dimension)
    settings.imported_source_kind = region.source_kind
    settings.imported_source_path = region.source_path
    settings.pack_name = f"Offsite - {region.world_name}"
    settings.build_slug = sanitize_slug(region.world_name, fallback="map_edit")

    return spawned, region.block_entity_count


def _horizontal_facing_from_vec(vec: Vector) -> int:
    if abs(vec.y) >= abs(vec.x):
        return 0 if vec.y >= 0.0 else 2
    return 1 if vec.x >= 0.0 else 3


def _six_dir_from_vec(vec: Vector) -> int:
    """Map a 3D Blender vector to Bedrock 6-way facing_direction (0=down,1=up,2=north,3=south,4=west,5=east)."""
    ax, ay, az = abs(vec.x), abs(vec.y), abs(vec.z)
    if az >= ax and az >= ay:
        return 1 if vec.z >= 0.0 else 0
    if ay >= ax and ay >= az:
        return 2 if vec.y >= 0.0 else 3
    return 5 if vec.x >= 0.0 else 4


def extract_orientation_from_matrix(
    shape: str,
    state_schema: str,
    rot3: Matrix,
) -> tuple[int, int, int, int]:
    """Derive Bedrock (facing, vertical_half, pillar_axis, six_dir) from a native Blender 3x3 matrix."""
    facing = 0
    vertical_half = 0
    pillar_axis = 0
    six_dir = 1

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
            pillar_axis = 0
        elif ax >= ay and ax >= az:
            pillar_axis = 1
        else:
            pillar_axis = 2
    elif state_schema == "CARDINAL":
        world_front = rot3 @ Vector((0.0, -1.0, 0.0))
        facing = _horizontal_facing_from_vec(world_front)
        six_dir = _six_dir_from_vec(world_front)
    elif state_schema == "GLAZED":
        world_front = rot3 @ Vector((0.0, -1.0, 0.0))
        facing = _horizontal_facing_from_vec(world_front)
        six_dir = {0: 2, 1: 5, 2: 3, 3: 4}[facing]
    elif state_schema == "WALL":
        # Local wall wings run along local X; if rotated 90 deg so local X points North/South -> facing=1
        world_x = rot3 @ Vector((1.0, 0.0, 0.0))
        facing = 1 if abs(world_x.y) > abs(world_x.x) else 0
    elif state_schema == "FENCE_GATE":
        world_front = rot3 @ Vector((0.0, 1.0, 0.0))
        facing = _horizontal_facing_from_vec(world_front)
    elif state_schema == "TRAPDOOR":
        world_up = rot3 @ Vector((0.0, 0.0, 1.0))
        if abs(world_up.z) >= 0.5:
            # Closed flat on bottom (world_up.z > 0) or top (world_up.z < 0)
            six_dir = 0
            vertical_half = 1 if world_up.z < 0.0 else 0
            world_back = rot3 @ Vector((0.0, 1.0, 0.0))
            facing = _horizontal_facing_from_vec(world_back)
        else:
            # Standing vertical open shutter facing world_up horizontal normal
            six_dir = 1
            vertical_half = 0
            facing = _horizontal_facing_from_vec(world_up)
    elif state_schema == "FACING6":
        world_tip = rot3 @ Vector((0.0, 0.0, 1.0))
        six_dir = _six_dir_from_vec(world_tip)
        facing = _horizontal_facing_from_vec(world_tip)
    elif state_schema == "BARREL":
        world_lid = rot3 @ Vector((0.0, 0.0, 1.0))
        six_dir = _six_dir_from_vec(world_lid)
        facing = _horizontal_facing_from_vec(world_lid)
    elif state_schema == "DISPENSER":
        world_mouth = rot3 @ Vector((0.0, -1.0, 0.0))
        six_dir = _six_dir_from_vec(world_mouth)
        facing = _horizontal_facing_from_vec(world_mouth)
    elif state_schema == "HOPPER":
        world_nozzle = rot3 @ Vector((0.0, 0.0, -1.0))
        six_dir = _six_dir_from_vec(world_nozzle)
        if six_dir == 1:
            six_dir = 0
        facing = _horizontal_facing_from_vec(world_nozzle)
    elif state_schema == "LANTERN":
        world_down = rot3 @ Vector((0.0, 0.0, -1.0))
        vertical_half = 1 if world_down.z > 0.2 else 0
    else:
        world_front = rot3 @ Vector((0.0, -1.0, 0.0))
        facing = _horizontal_facing_from_vec(world_front)
        six_dir = _six_dir_from_vec(world_front)

    return facing, vertical_half, pillar_axis, six_dir


def _resolve_states_for_object(
    obj: bpy.types.Object,
    bdef: BlockDef,
    rot3: Matrix,
    force_update_orientation: bool = False,
) -> TagCompound:
    facing, half, axis, six_dir = extract_orientation_from_matrix(bdef.shape, bdef.state_schema, rot3)
    raw_states = decode_nbt_b64(obj.offsite_block.raw_states_b64)
    if raw_states is not None:
        imp_rot = obj.offsite_block.imported_rot_euler
        cur_rot = obj.rotation_euler
        rot_changed = (
            force_update_orientation
            or abs(cur_rot.x - imp_rot[0]) > 1e-3
            or abs(cur_rot.y - imp_rot[1]) > 1e-3
            or abs(cur_rot.z - imp_rot[2]) > 1e-3
        )
        if rot_changed:
            return update_raw_states_with_orientation(raw_states, facing, half, axis, six_dir)
        return raw_states
    return build_bedrock_states(
        bdef.state_schema,
        facing=facing,
        vertical_half=half,
        pillar_axis=axis,
        six_dir=six_dir,
    )


def _find_basis_vertex_indices(base_verts: list[Vector], base_mid: Vector) -> tuple[int, int, int, Matrix] | None:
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


def _collect_voxels_from_single_object(
    context: bpy.types.Context,
    obj: bpy.types.Object,
    hash_to_bdef: dict[int, BlockDef],
    base_geom_cache: dict[str, tuple[int, list[Vector], Vector, tuple | None]],
) -> tuple[list[PlacedVoxel], list[tuple[float, float, float]], bool]:
    """Evaluate a single Offsite block, Ctrl+J multi-block mesh, or BlockGroup object (with all native modifiers).

    Returns (voxels, centers, is_modifier_expanded).
    """
    scene = context.scene
    is_group = is_offsite_group_object(obj)
    block_id = "" if is_group else get_object_block_id(obj)
    bdef_obj = None if is_group else get_block_def(scene, block_id)
    waterlogged_obj = False if is_group else get_object_waterlogged(obj)
    block_entity = None if is_group else decode_nbt_b64(obj.offsite_block.block_entity_b64)

    def get_base_geom(bid: str, shape_override: str | None = None) -> tuple[int, list[Vector], Vector, tuple | None]:
        key = shape_override or bid
        cached = base_geom_cache.get(key)
        if cached is not None:
            return cached
        shape_name = shape_override or get_block_def(scene, bid).shape
        res = _get_canonical_shape_geom(shape_name)
        base_geom_cache[key] = res
        return res

    # Fast path: ordinary single Offsite block with zero modifiers and single-block mesh
    base_mesh = obj.data
    if not is_group and not obj.modifiers and base_mesh is not None:
        n_base_expected, _, _, _ = get_base_geom(block_id)
        if len(base_mesh.vertices) == n_base_expected:
            depsgraph = context.evaluated_depsgraph_get()
            eval_obj = obj.evaluated_get(depsgraph)
            world_mat = eval_obj.matrix_world.copy()
            t = world_mat.translation
            center = (round(float(t.x), 4), round(float(t.y), 4), round(float(t.z), 4))
            bx, by, bz = grid_round(t.x), grid_round(t.y), grid_round(t.z)
            if is_rail_block_id(block_id):
                raw_st = decode_nbt_b64(obj.offsite_block.raw_states_b64)
                if raw_st is not None:
                    states = raw_st
                else:
                    states = build_bedrock_states(
                        bdef_obj.state_schema,
                        rail_direction=int(obj.offsite_block.rail_direction),
                        rail_powered=bool(obj.offsite_block.rail_powered),
                    )
            else:
                states = _resolve_states_for_object(obj, bdef_obj, world_mat.to_3x3())
            return (
                [PlacedVoxel(bx, by, bz, block_id, states, waterlogged=waterlogged_obj, block_entity=block_entity)],
                [center],
                False,
            )

    # Temporarily disable Mirror/Array vertex welding so every block instance keeps its full canonical vertex stride
    saved_merge_flags: list[tuple[bpy.types.Modifier, str, bool]] = []
    for mod in obj.modifiers:
        if mod.type == "MIRROR" and getattr(mod, "use_mirror_merge", False):
            saved_merge_flags.append((mod, "use_mirror_merge", True))
            mod.use_mirror_merge = False
        elif mod.type == "ARRAY" and getattr(mod, "use_merge_vertices", False):
            saved_merge_flags.append((mod, "use_merge_vertices", True))
            mod.use_merge_vertices = False

    out: list[PlacedVoxel] = []
    centers: list[tuple[float, float, float]] = []
    has_non_group_modifiers = any(
        m.type != "NODES" or m.name not in ("OffsiteGroupSource", GLASS_CULL_MOD_NAME)
        for m in obj.modifiers
    )
    try:
        depsgraph = context.evaluated_depsgraph_get()
        eval_obj = obj.evaluated_get(depsgraph)
        world_mat = eval_obj.matrix_world.copy()
        eval_mesh = eval_obj.to_mesh()
        try:
            n_eval = len(eval_mesh.vertices)
            if n_eval == 0:
                return out, centers, False

            attr_bid = eval_mesh.attributes.get(ATTR_BLOCK_ID)
            attr_vid = eval_mesh.attributes.get(ATTR_VERT_IDX)
            attr_wl = eval_mesh.attributes.get(ATTR_WATERLOGGED)
            attr_rm = eval_mesh.attributes.get(ATTR_RAIL_META)

            if attr_bid is not None and attr_vid is not None and len(attr_bid.data) == n_eval and len(attr_vid.data) == n_eval:
                bid_vals = [0] * n_eval
                vid_vals = [0] * n_eval
                attr_bid.data.foreach_get("value", bid_vals)
                attr_vid.data.foreach_get("value", vid_vals)
                wl_vals = [0] * n_eval
                if attr_wl is not None and len(attr_wl.data) == n_eval:
                    attr_wl.data.foreach_get("value", wl_vals)
                rm_vals = [0] * n_eval
                has_rm = attr_rm is not None and len(attr_rm.data) == n_eval
                if has_rm:
                    attr_rm.data.foreach_get("value", rm_vals)

                cursor = 0
                emitted_idx = 0
                while cursor < n_eval:
                    if vid_vals[cursor] != 0:
                        cursor += 1
                        continue
                    bid_h = bid_vals[cursor]
                    bdef = hash_to_bdef.get(bid_h)
                    if bdef is None:
                        cursor += 1
                        continue

                    is_rail = is_rail_block_id(bdef.block_id)
                    rail_var = RAIL_VARIANT_FLAT
                    rail_pw = False
                    shape_ov = None
                    if is_rail:
                        if has_rm:
                            rm = int(rm_vals[cursor])
                            rail_var = rm >> 1
                            rail_pw = bool(rm & 1)
                        shape_ov = (
                            "RAIL_SLOPE"
                            if rail_var == RAIL_VARIANT_SLOPE
                            else ("RAIL_CURVE" if rail_var == RAIL_VARIANT_CURVE else "RAIL_FLAT")
                        )

                    n_base, _base_pts, base_mid, basis = get_base_geom(bdef.block_id, shape_override=shape_ov)
                    if (
                        n_base <= 0
                        or cursor + n_base > n_eval
                        or vid_vals[cursor + n_base - 1] != n_base - 1
                        or bid_vals[cursor + n_base - 1] != bid_h
                    ):
                        cursor += 1
                        continue

                    wpts = [world_mat @ eval_mesh.vertices[cursor + i].co for i in range(n_base)]
                    cmin = Vector((min(p.x for p in wpts), min(p.y for p in wpts), min(p.z for p in wpts)))
                    cmax = Vector((max(p.x for p in wpts), max(p.y for p in wpts), max(p.z for p in wpts)))
                    chunk_mid = (cmin + cmax) * 0.5

                    if basis is not None:
                        i0, i1, i2, b_inv = basis
                        w_mat = Matrix((wpts[i0] - chunk_mid, wpts[i1] - chunk_mid, wpts[i2] - chunk_mid)).transposed()
                        chunk_rot3 = w_mat @ b_inv
                    else:
                        chunk_rot3 = world_mat.to_3x3()

                    cell_center = chunk_mid - (chunk_rot3 @ base_mid)
                    center = (
                        round(float(cell_center.x), 4),
                        round(float(cell_center.y), 4),
                        round(float(cell_center.z), 4),
                    )
                    bx, by, bz = grid_round(cell_center.x), grid_round(cell_center.y), grid_round(cell_center.z)
                    wl = bool(wl_vals[cursor]) if attr_wl is not None else waterlogged_obj

                    if is_rail:
                        rdir = extract_rail_direction_from_matrix(
                            can_curve=can_rail_curve(bdef.block_id),
                            variant_id=rail_var,
                            rot3=chunk_rot3,
                        )
                        states = build_bedrock_states(
                            bdef.state_schema,
                            rail_direction=rdir,
                            rail_powered=rail_pw,
                        )
                        be_payload = None
                    elif not is_group and bdef.block_id == block_id:
                        states = _resolve_states_for_object(
                            obj, bdef, chunk_rot3, force_update_orientation=(emitted_idx > 0)
                        )
                        be_payload = block_entity
                    else:
                        facing, half, axis, six_dir = extract_orientation_from_matrix(
                            bdef.shape, bdef.state_schema, chunk_rot3
                        )
                        states = build_bedrock_states(
                            bdef.state_schema,
                            facing=facing,
                            vertical_half=half,
                            pillar_axis=axis,
                            six_dir=six_dir,
                        )
                        be_payload = None

                    out.append(
                        PlacedVoxel(bx, by, bz, bdef.block_id, states, waterlogged=wl, block_entity=be_payload)
                    )
                    centers.append(center)
                    emitted_idx += 1
                    cursor += n_base
                return out, centers, (has_non_group_modifiers and len(out) > 1)

            # Legacy fallback for older .blend meshes without offsite_bid/offsite_vid attributes
            if is_group or bdef_obj is None or base_mesh is None:
                return out, centers, False
            n_base = len(base_mesh.vertices)
            if n_base == 0 or n_eval == n_base or (n_eval % n_base != 0):
                t = world_mat.translation
                center = (round(float(t.x), 4), round(float(t.y), 4), round(float(t.z), 4))
                bx, by, bz = grid_round(t.x), grid_round(t.y), grid_round(t.z)
                states = _resolve_states_for_object(obj, bdef_obj, world_mat.to_3x3())
                out.append(
                    PlacedVoxel(bx, by, bz, block_id, states, waterlogged=waterlogged_obj, block_entity=block_entity)
                )
                centers.append(center)
                return out, centers, False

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
                if basis is not None:
                    i0, i1, i2, b_inv = basis
                    w_mat = Matrix((wpts[i0] - chunk_mid, wpts[i1] - chunk_mid, wpts[i2] - chunk_mid)).transposed()
                    chunk_rot3 = w_mat @ b_inv
                else:
                    chunk_rot3 = world_mat.to_3x3()
                cell_center = chunk_mid - (chunk_rot3 @ base_mid)
                center = (
                    round(float(cell_center.x), 4),
                    round(float(cell_center.y), 4),
                    round(float(cell_center.z), 4),
                )
                bx, by, bz = grid_round(cell_center.x), grid_round(cell_center.y), grid_round(cell_center.z)
                states = _resolve_states_for_object(obj, bdef_obj, chunk_rot3, force_update_orientation=(c > 0))
                out.append(
                    PlacedVoxel(bx, by, bz, block_id, states, waterlogged=waterlogged_obj, block_entity=block_entity)
                )
                centers.append(center)
        finally:
            eval_obj.to_mesh_clear()
    finally:
        for mod, attr_name, orig_val in saved_merge_flags:
            setattr(mod, attr_name, orig_val)

    return out, centers, (has_non_group_modifiers and len(out) > 1)


def collect_voxels_with_centers_from_object(
    context: bpy.types.Context,
    obj: bpy.types.Object,
) -> list[tuple[PlacedVoxel, tuple[float, float, float]]]:
    """Evaluate one Offsite block or BlockGroup object and return (PlacedVoxel, exact_world_center) pairs."""
    hash_to_bdef = {block_id_hash(b.block_id): b for b in get_all_block_defs(context.scene)}
    voxels, centers, is_mod = _collect_voxels_from_single_object(context, obj, hash_to_bdef, {})
    if is_mod:
        mod_rail_idx = {i for i, v in enumerate(voxels) if is_rail_block_id(v.block_id)}
        stitch_modifier_rails(voxels, mod_rail_idx)
    return list(zip(voxels, centers))


def collect_voxels_from_object(context: bpy.types.Context, obj: bpy.types.Object) -> list[PlacedVoxel]:
    """Public helper to evaluate one Offsite block or BlockGroup object (used by Ungroup/Bake & Export)."""
    return [v for v, _c in collect_voxels_with_centers_from_object(context, obj)]


def _collect_placed_voxels_with_centers(
    context: bpy.types.Context,
) -> list[tuple[PlacedVoxel, tuple[float, float, float]]]:
    """Read all Offsite blocks, Ctrl+J joined meshes, and BlockGroups with their exact evaluated 3D world centers."""
    scene = context.scene
    hash_to_bdef = {block_id_hash(b.block_id): b for b in get_all_block_defs(scene)}
    base_geom_cache: dict[str, tuple[int, list[Vector], Vector, tuple | None]] = {}
    placed: list[PlacedVoxel] = []
    centers: list[tuple[float, float, float]] = []
    modifier_rail_indices: set[int] = set()

    for obj in scene.objects:
        if obj.hide_viewport or not is_offsite_exportable_object(obj):
            continue
        if _is_object_in_groups_library(obj):
            continue
        start_idx = len(placed)
        voxels, obj_centers, is_mod = _collect_voxels_from_single_object(context, obj, hash_to_bdef, base_geom_cache)
        placed.extend(voxels)
        centers.extend(obj_centers)
        if is_mod:
            for offset, v in enumerate(voxels):
                if is_rail_block_id(v.block_id):
                    modifier_rail_indices.add(start_idx + offset)

    if modifier_rail_indices:
        stitch_modifier_rails(placed, modifier_rail_indices)

    return list(zip(placed, centers))


def resolve_cursor_placement_cell(
    context: bpy.types.Context,
    surface_tolerance: float = 0.06,
) -> tuple[float, float, float]:
    """Resolve the Minecraft-style target placement location from Blender's 3D Cursor.

    When the 3D Cursor sits on any exposed face of an Offsite block (including blocks created by
    Array modifiers, Mirror modifiers, BlockGroups, or Ctrl+J, at integer or decimal-offset
    coordinates such as 0.5), returns the adjacent cell center across that clicked face (plus
    float spawn_offset). Otherwise falls back to grid_round of the 3D Cursor (plus float spawn_offset).
    """
    scene = context.scene
    cur = Vector(scene.cursor.location)
    off = scene.offsite.spawn_offset
    ox, oy, oz = round(float(off[0]), 4), round(float(off[1]), 4), round(float(off[2]), 4)

    voxels_with_centers = _collect_placed_voxels_with_centers(context)
    buckets: dict[tuple[int, int, int], list[tuple[float, float, float]]] = {}
    for _v, c in voxels_with_centers:
        bkey = (math.floor(c[0]), math.floor(c[1]), math.floor(c[2]))
        buckets.setdefault(bkey, []).append(c)

    def _find_owner_center(pt: Vector) -> tuple[float, float, float] | None:
        bx, by, bz = math.floor(pt.x), math.floor(pt.y), math.floor(pt.z)
        best: tuple[float, float, float] | None = None
        best_rank: tuple[float, float] | None = None
        fallback: tuple[float, float, float] | None = None
        fallback_rank: tuple[float, float] | None = None
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    for c in buckets.get((bx + dx, by + dy, bz + dz), ()):
                        ex = abs(pt.x - c[0])
                        ey = abs(pt.y - c[1])
                        ez = abs(pt.z - c[2])
                        cheb = max(ex, ey, ez)
                        dsq = ex * ex + ey * ey + ez * ez
                        if cheb <= 0.505:
                            rk = (cheb, dsq)
                            if best_rank is None or rk < best_rank:
                                best_rank = rk
                                best = c
                        elif max(ex, ey) <= 0.505 and ez <= 0.58:
                            rk = (cheb, dsq)
                            if fallback_rank is None or rk < fallback_rank:
                                fallback_rank = rk
                                fallback = c
        return best if best is not None else fallback

    def _is_center_occupied(tgt: tuple[float, float, float]) -> bool:
        bx, by, bz = math.floor(tgt[0]), math.floor(tgt[1]), math.floor(tgt[2])
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    for c in buckets.get((bx + dx, by + dy, bz + dz), ()):
                        if max(abs(tgt[0] - c[0]), abs(tgt[1] - c[1]), abs(tgt[2] - c[2])) < 0.25:
                            return True
        return False

    if buckets:
        depsgraph = context.evaluated_depsgraph_get()
        best_key: tuple[bool, bool, float, float] | None = None
        best_target: tuple[float, float, float] | None = None

        for obj in scene.objects:
            if obj.hide_viewport or not is_offsite_exportable_object(obj):
                continue
            if _is_object_in_groups_library(obj):
                continue

            eval_obj = obj.evaluated_get(depsgraph)
            eval_mesh = eval_obj.to_mesh()
            try:
                if len(eval_mesh.polygons) == 0:
                    continue
                world_mat = eval_obj.matrix_world.copy()
                try:
                    inv_mat = world_mat.inverted()
                except ValueError:
                    continue

                # Quick world AABB reject using evaluated bound_box before building BVHTree
                bb_world = [world_mat @ Vector(c) for c in eval_obj.bound_box]
                pad = surface_tolerance + 0.05
                if (
                    cur.x < min(p.x for p in bb_world) - pad
                    or cur.x > max(p.x for p in bb_world) + pad
                    or cur.y < min(p.y for p in bb_world) - pad
                    or cur.y > max(p.y for p in bb_world) + pad
                    or cur.z < min(p.z for p in bb_world) - pad
                    or cur.z > max(p.z for p in bb_world) + pad
                ):
                    continue

                is_single_unmodified = False
                if not is_offsite_group_object(obj) and not obj.modifiers and obj.data is not None:
                    bid = get_object_block_id(obj)
                    n_canon, _, _, _ = _get_canonical_shape_geom(get_block_def(scene, bid).shape)
                    if len(eval_mesh.vertices) == n_canon:
                        is_single_unmodified = True
                single_c0 = (
                    round(float(world_mat.translation.x), 4),
                    round(float(world_mat.translation.y), 4),
                    round(float(world_mat.translation.z), 4),
                )

                bvh = BVHTree.FromObject(eval_obj, depsgraph)
                inv3 = inv_mat.to_3x3()
                nmat = inv_mat.transposed().to_3x3()
                scale_pad = max(inv3.col[0].length, inv3.col[1].length, inv3.col[2].length, 1.0)
                local_cur = inv_mat @ cur
                hits = bvh.find_nearest_range(local_cur, surface_tolerance * scale_pad)
                if not hits:
                    continue

                for loc, norm, poly_idx, _ldist in hits:
                    wp = world_mat @ loc
                    world_dist = (wp - cur).length
                    if world_dist > surface_tolerance:
                        continue
                    wn = nmat @ norm
                    if wn.length < 1e-6:
                        continue
                    wn.normalize()

                    # Nudge 2% toward polygon centroid so hits on edges/seams sit strictly inside the face
                    if 0 <= poly_idx < len(eval_mesh.polygons):
                        p_face = world_mat @ loc.lerp(eval_mesh.polygons[poly_idx].center, 0.02)
                    else:
                        p_face = wp
                    p_in = p_face - wn * 0.02

                    if is_single_unmodified:
                        c0 = single_c0
                        owner_missing = False
                    else:
                        c0_found = _find_owner_center(p_in)
                        owner_missing = c0_found is None
                        c0 = (
                            c0_found
                            if c0_found is not None
                            else (float(grid_round(p_in.x)), float(grid_round(p_in.y)), float(grid_round(p_in.z)))
                        )

                    ax, ay, az = abs(wn.x), abs(wn.y), abs(wn.z)
                    if az >= ax and az >= ay:
                        d = (0, 0, 1 if wn.z >= 0.0 else -1)
                    elif ax >= ay:
                        d = (1 if wn.x >= 0.0 else -1, 0, 0)
                    else:
                        d = (0, 1 if wn.y >= 0.0 else -1, 0)

                    tgt = (round(c0[0] + d[0], 4), round(c0[1] + d[1], 4), round(c0[2] + d[2], 4))
                    # Prefer unoccupied target cell, then confirmed occupied source block, then closest distance, then +Z top
                    cand_key = (_is_center_occupied(tgt), owner_missing, round(world_dist, 4), -float(wn.z))
                    if best_key is None or cand_key < best_key:
                        best_key = cand_key
                        best_target = tgt
            finally:
                eval_obj.to_mesh_clear()

        if best_target is not None:
            return (
                round(best_target[0] + ox, 4),
                round(best_target[1] + oy, 4),
                round(best_target[2] + oz, 4),
            )

    # Free-space fallback: uniform grid_round (+ float spawn_offset)
    return (
        round(grid_round(cur.x) + ox, 4),
        round(grid_round(cur.y) + oy, 4),
        round(grid_round(cur.z) + oz, 4),
    )


def collect_placed_voxels(context: bpy.types.Context) -> list[PlacedVoxel]:
    """Read all Offsite blocks, Ctrl+J joined meshes, and BlockGroups (including native Array/Mirror/etc. modifiers)."""
    return [v for v, _c in _collect_placed_voxels_with_centers(context)]
