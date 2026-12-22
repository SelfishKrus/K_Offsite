# Offsite (`K_Offsite`)

**Offsite** is a Blender 4.2+ / 5.2+ Extension for constructing Minecraft Bedrock Edition buildings with **official Minecraft textures**, an **image-led icon palette**, and **100% native Blender object controls**, exporting directly to coordinate-targeted **Behavior Packs (`.mcpack`)** for **Minecraft Realms** and local Bedrock worlds.

---

## Features

- **Official Minecraft Bedrock Textures (80 Built-in Blocks + Custom Block Auto-Fetch)**
  - Bundled official vanilla Bedrock textures (`Mojang/bedrock-samples`) with crisp pixel-art **`Closest` interpolation**, upright world-aligned UVs (accurate multi-face Grass Blocks, Logs, Bookshelves, Carved Pumpkins, Stairs, Slabs, Lanterns, and Torches), and Solid-mode Texture shading (`color_type = 'TEXTURE'`).
  - Adding any custom Bedrock block ID automatically fetches its official Bedrock texture and builds its `64×64` icon when online.
- **Image-Led Creative-Inventory UI & Native `Shift + A` Menu**
  - Large active-block official icon selector (`template_icon_view` popup gallery) paired with a dense 5-column **official Minecraft icon grid** and icon-only category tabs.
  - Native **`Shift + A → Offsite Bedrock Block`** menu with official icons for every block.
- **100% Native Blender Workflow (Zero Custom Modal Hijacking)**
  - Every placed block is a real selectable Blender object sharing a lightweight linked textured `Mesh` datablock inside `Offsite_Build`.
  - Build using standard Blender muscle memory: **`G`** (1 m absolute grid snap), **`R`** (90° rotation snap), **`Shift+D` / `Alt+D`** (duplicate/linked duplicate), **`X` / `Delete`**, **`Ctrl+Z`**, **`S -1` / `Ctrl+M`** (mirror), and even **unapplied `Array` and `Mirror` modifiers**—Bedrock orientations (`weirdo_direction`, `upside_down_bit`, `minecraft:vertical_half`, `pillar_axis`, `minecraft:cardinal_direction`, `hanging`) are derived automatically from each block's evaluated transform at export time.
  - One-click **Add** vs. **Swap Selected** icon mode (or **`Alt` / `Shift` + Click** any block icon to replace selected blocks in-place while keeping their positions and rotations).
- **Realm-Ready `.mcpack` Behavior Pack Exporter**
  - Pure-Python Little-Endian Bedrock NBT `.mcstructure` encoder (`format_version = 1`, zero external `pip` dependencies).
  - Automatically tiles builds larger than `64×64×64` into `64×64×64` `.mcstructure` chunks.
  - **Chunk-Safe Realm Deployment**: Uses a data-only `functions/tick.json` + scoreboard countdown state machine (`offsite_state`) that preloads one `64×64` horizontal column (`≤ 25` chunks) per batch via temporary `tickingarea` before calling `structure load`.

---

## Repository Structure

```text
K_Offsite/
├── addons/
│   └── offsite/                         # Blender 4.2+ / 5.2+ Extension Add-on (v0.2.0)
│       ├── blender_manifest.toml        # Blender Extension manifest
│       ├── __init__.py                  # Extension registration & Shift+A menu hook
│       ├── catalog.py                   # 80 Bedrock 1.21+ block definitions & texture maps
│       ├── asset_sync.py                # Official Mojang texture normalizer & 64x64 icon renderer
│       ├── icons.py                     # bpy.utils.previews official icon loader
│       ├── nbt_le.py                    # Pure-Python Little-Endian Bedrock NBT codec
│       ├── mcstructure.py               # .mcstructure serializer & 64x64x64 tiler
│       ├── mcpack.py                    # Behavior Pack (.mcpack) & tick state-machine generator
│       ├── scene_grid.py                # Native textured block objects & transform/modifier exporter
│       ├── operators.py                 # Palette click/swap, grid snap, voxelizer, pavilion & export
│       ├── ui.py                        # Image-led View3D > Sidebar > Offsite panels & Shift+A menu
│       └── assets/
│           ├── textures/                # 78 normalized 16x16 official Bedrock block/item PNGs
│           └── icons/                   # 80 official 64x64 Minecraft block/item icon PNGs
└── mcpack/
    ├── Offsite_Starter_Pavilion.mcpack  # Ready-to-import Realm Behavior Pack (Starter Pavilion at 0, 64, 0)
    └── offsite_behavior_pack/           # Unpacked Behavior Pack source layout
```

---

## Installing the Blender Extension

### Option 1: Build & Auto-Install via PowerShell (Blender 4.2+ / 5.2+)
```powershell
blender --command extension build --source-dir addons/offsite --output-dir dist
blender --command extension install-file -r user_default -e dist/offsite-0.2.0.zip
```

### Option 2: Install from Disk in Blender UI
1. Run `blender --command extension build --source-dir addons/offsite --output-dir dist`.
2. In Blender, open **Edit → Preferences → Get Extensions** (or **Add-ons**).
3. Click the top-right dropdown (`⌄`) → **Install from Disk...** and choose `dist/offsite-0.2.0.zip`.

---

## Building in Blender

Open the **3D Viewport Sidebar (`N`) → Offsite** tab (or press **`Shift + A → Offsite Bedrock Block`**):

1. Click **`1m / 90°`** (or **Init**) to configure Blender's native `1.0 m` absolute grid snap, `90°` rotation snap, and Solid Texture viewport display.
2. **Click any official Minecraft icon** in the palette to spawn that block at the 3D Cursor, then position/duplicate/rotate it using standard Blender tools (`G`, `R`, `Shift+D`, `Alt+D`, `X`, `Array`, `Mirror`).
3. **`Alt + Click` or `Shift + Click`** any block icon (or switch to **Swap** mode) to change all currently selected blocks to that block type without moving or rotating them.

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

1. In Blender's **Realm Behavior Pack Export** panel, set **Pack Name**, **Function Slug**, and **Target Minecraft Coordinates `(X, Y, Z)`**, then click **Export `.mcpack` for Realm**.
2. Double-click the exported `.mcpack` (or the included `mcpack/Offsite_Starter_Pavilion.mcpack`) to import it into Minecraft Bedrock.
3. In **Realms → Edit World → Behavior Packs → My Packs**, activate the pack (Cheats + Operator permissions required).
4. Join the Realm and run:
   ```mcfunction
   /function offsite/<your_slug>/deploy
   ```
   *(Starter pack: `/function offsite/starter_pavilion/deploy`)*

### Additional Generated Functions
- `/function offsite/<slug>/place_now` — Immediately places all tiles when already standing at the target site.
- `/function offsite/<slug>/cancel` — Cancels an active multi-batch deployment and removes the temporary `tickingarea`.
- `/function offsite/status` — Displays target coordinates, block count, and tile summary in chat.

---

## License

MIT License — see [LICENSE](LICENSE). The Blender Extension manifest declares `SPDX:GPL-3.0-or-later` compatibility for distribution within Blender's Extensions ecosystem.
