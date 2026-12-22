# Offsite (`K_Offsite`)

> **中文用户请阅读**：📖 [**中文用户手册（含 3 段操作演示视频与步骤截图）**](docs/USER_MANUAL_CN.md)

**Offsite** (`v0.3.0`) is a Blender 4.2+ / 5.2+ Extension for **Minecraft Bedrock Edition & Realms**: build from scratch using **official Minecraft textures**, an **image-led icon palette**, and **100% native Blender object controls**, or **import any coordinate range from a Bedrock / Realm map into Blender**, edit it natively, and **export it back to replace edited & deleted blocks** while **restoring special container & BlockEntity states** (chests with items & enchantments, double chests, barrels, shulker boxes, furnaces, hoppers, signs, and waterlogged states).

![Offsite Official Icon Palette & Native Textured Blocks](docs/images/01_palette_ui.png)

---

## Features

- **Official Minecraft Bedrock Textures (98 Built-in Blocks + Auto-Registration)**
  - Bundled official vanilla Bedrock textures (`Mojang/bedrock-samples`, 112 normalized `16×16` PNG textures & 98 `64×64` PNG icons) with crisp pixel-art **`Closest` interpolation**, upright world-aligned UVs, and Solid-mode Texture shading (`color_type = 'TEXTURE'`).
  - Includes full container & workstation blocks (`chest`, `trapped_chest`, `barrel`, `undyed_shulker_box`, `furnace`, `blast_furnace`, `smoker`, `dispenser`, `dropper`, `hopper`, `crafting_table`) and automatically registers unknown Bedrock block IDs offline during map import while preserving their raw NBT block states.
- **Image-Led Creative-Inventory UI & Native `Shift + A` Menu**
  - Large active-block official icon selector (`template_icon_view` popup gallery) paired with a dense 5-column **official Minecraft icon grid**, icon-only category tabs, and a **preserved container/BlockEntity status badge** (`PACKAGE` icon) for the selected block.
  - Native **`Shift + A → Offsite Bedrock Block`** menu with official icons for every block.
- **100% Native Blender Workflow (Zero Custom Modal Hijacking)**
  - Every placed or imported block is a real selectable Blender object sharing a lightweight linked textured `Mesh` datablock inside `Offsite_Build`.
  - Build and remodel using standard Blender muscle memory: **`G`** (1 m absolute grid snap), **`R`** (90° rotation snap), **`Shift+D` / `Alt+D`**, **`X` / `Delete`**, **`Ctrl+Z`**, **`S -1` / `Ctrl+M`**, and **unapplied `Array` / `Mirror` modifiers**.
  - One-click **Add** vs. **Swap** icon mode (or **`Alt` / `Shift` + Click** any block icon to swap selected blocks in-place).
- **Minecraft Bedrock & Realm Coordinate-Range Map Import (`From..To`)**
  - Pure-Python Mojang LevelDB reader (supports `CURRENT`/`MANIFEST`, SSTable `.ldb` Index-filtered blocks with raw-deflate/zlib decompression, `.log` WAL overlay, SubChunk `v8/v9`, and BlockEntity `0x31` NBT).
  - Supports **Local World Folders** (with automatic Windows Bedrock/GDK world & downloaded-Realm scanner), **`.mcworld` / `.mcstructure` archives**, and **Direct Realm Cloud Download** via Microsoft/Xbox Live device-code sign-in.
- **Region-Scoped Replace-Back & Container Status Restoration**
  - **Realm Behavior Pack (`.mcpack`) Replace-Back**: Automatically tracks the imported coordinate box and writes `minecraft:air` for deleted blocks inside the imported range (keeping surrounding terrain `-1` Structure Void untouched), tiles builds larger than `64×64×64` with `tickingarea` chunk preloading, and restores all BlockEntity data (`block_position_data` → `block_entity_data`) with updated `(x, y, z)` coordinates, updated facing orientation, and Double Chest `pairx`/`pairz` synchronization.
  - **Direct Offline World / `.mcworld` Patcher**: Patches edited subchunks (`v9`) and `0x31` BlockEntities directly into a new `.mcworld` copy or local LevelDB world without enabling cheats.

---

## Repository Structure

```text
K_Offsite/
├── README.md
├── docs/
│   ├── USER_MANUAL_CN.md                # Simplified Chinese User Manual (step-by-step)
│   ├── images/                          # 5 live Blender 5.2 UI screenshots
│   └── videos/                          # 3 recorded 720p H.264 MP4 tutorials (with CN subtitles)
├── addons/
│   └── offsite/                         # Blender 4.2+ / 5.2+ Extension Add-on (v0.3.0)
│       ├── blender_manifest.toml        # Blender Extension manifest
│       ├── __init__.py                  # Extension registration & Shift+A menu hook
│       ├── catalog.py                   # 98 Bedrock 1.21+ block definitions & state codecs
│       ├── asset_sync.py                # Official Mojang texture normalizer & 64x64 icon renderer
│       ├── icons.py                     # bpy.utils.previews official icon loader
│       ├── nbt_le.py                    # Pure-Python Little-Endian Bedrock NBT codec
│       ├── bedrock_leveldb.py           # Pure-Python Bedrock LevelDB & .mcworld reader/patcher
│       ├── realms_client.py             # Microsoft/Xbox Live OAuth & Bedrock Realms API client
│       ├── mcstructure.py               # .mcstructure serializer, region air-carving & BE restorer
│       ├── mcpack.py                    # Behavior Pack (.mcpack) & tick state-machine generator
│       ├── scene_grid.py                # Native textured block objects, map import & export collector
│       ├── operators.py                 # Palette click/swap, map/Realm import, world patch & export
│       ├── ui.py                        # Image-led Sidebar > Offsite panels & Shift+A menu
│       └── assets/
│           ├── textures/                # 112 normalized 16x16 official Bedrock PNG textures
│           └── icons/                   # 98 official 64x64 Minecraft block/item icon PNGs
└── mcpack/
    ├── Offsite_Starter_Pavilion.mcpack  # Ready-to-import Realm Behavior Pack (Starter Pavilion at 0, 64, 0)
    └── offsite_behavior_pack/           # Unpacked Behavior Pack source layout
```

---

## Installing the Blender Extension

### Option 1: Build & Auto-Install via PowerShell (Blender 4.2+ / 5.2+)
```powershell
blender --command extension build --source-dir addons/offsite --output-dir dist
blender --command extension install-file -r user_default -e dist/offsite-0.3.0.zip
```

### Option 2: Install from Disk in Blender UI
1. Build `dist/offsite-0.3.0.zip` (or download from releases).
2. In Blender, open **Edit → Preferences → Get Extensions**.
3. Click the top-right dropdown (`⌄`) → **Install from Disk...** and choose `dist/offsite-0.3.0.zip`.

---

## Workflows

### 1. Build with Official Textures & Native Blender Tools
Open **3D Viewport Sidebar (`N`) → Offsite** (or press **`Shift + A → Offsite Bedrock Block`**):
1. Click **`1m / 90°`** (or **Init**) to configure `1.0 m` absolute grid snap, `90°` rotation snap, and Solid Texture display.
2. Click any official Minecraft icon to place blocks at the 3D Cursor and edit with **`G` / `R` / `Shift+D` / `Alt+D` / `X` / `Array` / `Mirror`**.
3. Use **Swap** mode (or **`Alt + Click`**) to replace selected blocks in-place.

### 2. Import a Bedrock / Realm Map Range & Edit Containers
1. Open **Import Map / Realm Region** and select **`World Folder`** (use **Scan Local / Downloaded Realms**), **`.mcworld / .mcstructure`**, or **`Realm Cloud`**.
2. Choose Dimension (`Overworld` / `Nether` / `The End`) and enter integer coordinates **`From (X1, Y1, Z1)`** to **`To (X2, Y2, Z2)`**, then click **Import Map Region**.
3. Select any imported chest, barrel, shulker box, furnace, or sign to see its preserved items/status badge in the top hero card; move (`G`), rotate (`R`), or delete (`X`) blocks freely—container NBT follows the block's new coordinates and orientation automatically.

### 3. Export Back to Replace Edited Blocks on Realms or Local Worlds
- **Replace on Realm (`.mcpack`)**: Keep **`Replace Edited & Deleted Blocks`** checked, click **Export `.mcpack` (Replace on Realm)**, double-click to import into Bedrock, activate on your Realm, and run:
  ```mcfunction
  /function offsite/<your_slug>/deploy
  ```
- **Direct Offline Patch (No Cheats)**: Click **Patch Local World / `.mcworld` Directly** to write edited subchunks and restored BlockEntities into a new `.mcworld` file (uploadable via *Realms → Replace World*) or local world folder.

### Coordinate Mapping (`Blender ↔ Minecraft Bedrock`)

| Blender Axis | Minecraft Axis | Direction |
| :--- | :--- | :--- |
| `+X` | `+X` | **East** |
| `+Y` | `-Z` | **North** (`Offsite_Compass` arrow) |
| `+Z` | `+Y` | **Up** (Overworld `-64..319`) |

---

## License

MIT License — see [LICENSE](LICENSE). The Blender Extension manifest declares `SPDX:GPL-3.0-or-later` compatibility for distribution within Blender's Extensions ecosystem.
