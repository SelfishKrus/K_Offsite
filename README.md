# Offsite (`K_Offsite`)

**Offsite** is a Blender 4.2+ / 5.2+ Extension for constructing Minecraft Bedrock Edition buildings block-by-block inside Blender and exporting them as coordinate-targeted **Behavior Packs (`.mcpack`)** that work reliably on **Minecraft Realms** as well as local Bedrock worlds.

---

## Features

- **In-Blender Bedrock Block Palette (70+ Built-in Blocks + Custom Block IDs)**
  - Categorized Bedrock 1.21+ blocks: Stone & Masonry, Wood & Pillars, Stairs, Slabs, Glass & Lighting, Concrete & Wool, and Nature & Decor.
  - Supports Bedrock directional & state properties (`weirdo_direction` & `upside_down_bit` for stairs, `minecraft:vertical_half` for slabs, `pillar_axis` for logs/pillars, `hanging` for lanterns, `minecraft:cardinal_direction`, `persistent_bit` for non-decaying leaves, and Layer-1 `waterlogged` blocks).
  - Add any custom Bedrock block ID (including custom add-on blocks) directly from the sidebar.
- **Fast Geometry Nodes Voxel Authoring & Native Undo**
  - Stores placed blocks on a single `Offsite_VoxelGrid` point mesh with custom `POINT` attributes and instances procedural 3D block prototypes via Geometry Nodes—keeping `.blend` persistence and `Ctrl+Z` undo intact even on large builds.
  - **Interactive Place / Break Tool** in the 3D Viewport with live `1m` grid raycasting, wireframe cursor preview, and Minecraft-style eyedropper pick-block.
  - **Box Fill (Solid / Hollow / Clear)** and **Mesh-to-Block Voxelizer** (convert standard Blender meshes into Bedrock blocks using active block or nearest material color).
- **Realm-Ready `.mcpack` Behavior Pack Exporter**
  - Pure-Python Little-Endian Bedrock NBT `.mcstructure` encoder (`format_version = 1`, zero external `pip` dependencies).
  - Automatically tiles builds larger than `64×64×64` into `64×64×64` `.mcstructure` chunks.
  - **Chunk-Safe Realm Deployment**: Solves Bedrock's unloaded-chunk `tickingarea` race condition using a data-only `functions/tick.json` + scoreboard countdown state machine (`offsite_state`) that streams one `64×64` horizontal column (`≤ 25` chunks) per batch—no `@minecraft/server` API version lock-in and no 100-chunk `tickingarea` failures.

---

## Repository Structure

```text
K_Offsite/
├── addons/
│   └── offsite/                       # Blender 4.2+ / 5.2+ Extension Add-on
│       ├── blender_manifest.toml      # Blender Extension manifest
│       ├── __init__.py                # Extension registration
│       ├── catalog.py                 # Bedrock 1.21+ block catalog & state schemas
│       ├── nbt_le.py                  # Pure-Python Little-Endian Bedrock NBT codec
│       ├── mcstructure.py             # .mcstructure serializer & 64x64x64 tiler
│       ├── mcpack.py                  # Behavior Pack (.mcpack) & tick state-machine generator
│       ├── scene_grid.py              # Voxel grid, procedural prototypes, Geometry Nodes & raycast
│       ├── operators.py               # Interactive builder, voxelizer, sample pavilion & export ops
│       └── ui.py                      # View3D > Sidebar > Offsite panels
└── mcpack/
    ├── Offsite_Starter_Pavilion.mcpack  # Ready-to-import Realm Behavior Pack (Starter Pavilion at 0, 64, 0)
    └── offsite_behavior_pack/           # Unpacked Behavior Pack source layout
```

---

## Installing the Blender Extension

### Option 1: Build & Install via Blender CLI (Recommended, Blender 4.2+ / 5.2+)
```powershell
blender --command extension build --source-dir addons/offsite --output-dir dist
```
Then in Blender:
1. Open **Edit → Preferences → Get Extensions**.
2. Click the top-right dropdown (`⌄`) → **Install from Disk...**.
3. Select the built `dist/offsite-0.1.0.zip` package.

### Option 2: Direct Symlink / Local Repository
Point a local Extension Repository in Blender Preferences to `addons/` or zip the contents of `addons/offsite/` (with `blender_manifest.toml` at the archive root) and install from disk.

---

## Building in Blender

Open the **3D Viewport Sidebar (`N`) → Offsite** tab:

1. Click **Init** (or **Starter Pavilion** to spawn a complete multi-block showcase build immediately).
2. Pick a block from **Block Palette & Orientation** and click **Interactive Place / Break Tool**.
3. **Interactive Viewport Shortcuts**:
   - `Left-Click`: Place active block onto the hovered block face (or `Z = 0` ground plane on an empty canvas)
   - `Right-Click` or `X`: Break targeted block
   - `Alt + Left-Click`: Pick Block (eyedropper copies block type & orientation)
   - `R`: Rotate facing (`North → East → South → West`)
   - `V`: Toggle vertical half (`Bottom ↔ Top` for slabs, upside-down stairs, and hanging lanterns)
   - `A`: Cycle pillar axis (`Y Vertical → X East-West → Z North-South`)
   - `Middle-Mouse / Scroll`: Orbit, pan, and zoom normally
   - `Esc` or `Q`: Exit interactive tool

### Coordinate Mapping (`Blender ↔ Minecraft Bedrock`)
Offsite uses a proper right-handed transformation (`det = +1`, zero mirroring):

| Blender Axis | Minecraft Axis | Direction |
| :--- | :--- | :--- |
| `+X` | `+X` | **East** |
| `+Y` | `-Z` | **North** (marked by the `Offsite_Compass` arrow) |
| `+Z` | `+Y` | **Up** |

In **Blender Origin** anchor mode (default), a block at Blender `(bx, by, bz)` lands at exact Minecraft coordinates `(Target X + bx, Target Y + bz, Target Z - by)`.

---

## Importing Into Minecraft Bedrock & Realms

1. In Blender's **Realm Behavior Pack Export** panel:
   - Enter a **Pack Name**, **Function Slug**, and **Target Minecraft Coordinates `(X, Y, Z)`**.
   - Choose **Preserve Terrain (Structure Void)** (leaves empty cells untouched) or **Carve Interior (Fill Air)**.
   - Click **Export `.mcpack` for Realm**.
2. **Import into Minecraft Bedrock**:
   - Double-click the exported `.mcpack` file (or try the included `mcpack/Offsite_Starter_Pavilion.mcpack`). Minecraft Bedrock imports the Behavior Pack automatically.
3. **Activate on your Realm**:
   - Open **Realms → Edit World → Behavior Packs → My Packs**, activate your Offsite pack, and ensure **Cheats** are enabled with Operator permissions.
4. **Deploy In-Game**:
   - Join the Realm and run the generated command in chat:
     ```mcfunction
     /function offsite/<your_slug>/deploy
     ```
     *(For the included starter pack: `/function offsite/starter_pavilion/deploy`)*
   - Offsite automatically registers a temporary `tickingarea` around each `64×64` column, waits 20 ticks (`1.0 s`) for Realm chunks to load, places all structure tiles at your exact `(X, Y, Z)` coordinates, cleans up the temporary `tickingarea`, and announces completion in chat.

### Additional Generated Functions
- `/function offsite/<slug>/place_now` — Immediately places all tiles in the current tick (when you are already standing at the target coordinates).
- `/function offsite/<slug>/cancel` — Aborts an in-progress multi-batch deployment and removes the temporary `tickingarea`.
- `/function offsite/status` — Displays target coordinates, block count, and tile summary in chat.

---

## License

MIT License — see [LICENSE](LICENSE). The Blender Extension manifest declares `SPDX:GPL-3.0-or-later` compatibility for distribution within Blender's Extensions ecosystem.
