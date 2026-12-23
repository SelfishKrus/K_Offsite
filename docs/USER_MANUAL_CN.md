# Offsite 中文用户手册（Minecraft 基岩版 & Realm Blender 插件）

> **适用版本**：Offsite `v0.6.7` · **Blender 4.2+ / 5.2+ LTS** · **Minecraft Bedrock Edition（基岩版）1.26.70 & Realms 领域服**

**Offsite** 是一款面向 Minecraft 基岩版与 Realms 领域服的 Blender 官方扩展插件。你可以直接在 Blender 里使用**官方像素贴图与官方方块图标**搭建建筑，也可以把**现有基岩版存档或 Realm 领域服的指定坐标区域**导入 Blender 进行自由改造，最后**无损导出并替换回原地图 / Realm**——包括箱子里的物品、附魔装备、木桶、潜影盒、熔炉、告示牌文字与含水状态都会完整还原。

---

## 目录

1. [快速安装](#1-快速安装)
2. [第一章：官方图标面板与 Blender 原生搭建](#2-第一章官方图标面板与-blender-原生搭建)
   - [演示视频 1：搭建方块、原生阵列与一键换材质](#演示视频-1搭建方块原生阵列与一键换材质)
3. [第二章：导入基岩版 / Realm 地图区域与容器状态保留](#3-第二章导入基岩版--realm-地图区域与容器状态保留)
   - [演示视频 2：导入地图坐标范围与保留箱子物品改造](#演示视频-2导入地图坐标范围与保留箱子物品改造)
4. [第三章：导出并替换回 Realm 领域服或本地地图](#4-第三章导出并替换回-realm-领域服或本地地图)
   - [演示视频 3：导出替换行为包（.mcpack）与部署命令](#演示视频-3导出替换行为包mcpack与部署命令)
5. [坐标系换算与高级工具](#5-坐标系换算与高级工具)
6. [常见问题（FAQ）](#6-常见问题faq)

---

## 1. 快速安装

### 安装步骤（离线扩展包）

1. 构建或获取安装包 `dist/offsite-0.6.7.zip`（在项目根目录运行 `blender --command extension build --source-dir addons/offsite --output-dir dist` 即可打包；已内置全部 **466 张官方 16×16 像素贴图与 646 枚最新基岩版 1.26.70 官方建筑与铁轨方块 64×64 图标**，安装后**完全离线可用**）。
2. 打开 **Blender 4.2+** 或 **Blender 5.2+ LTS**。
3. 点击顶部菜单：**编辑（Edit） → 偏好设置（Preferences） → 获取扩展（Get Extensions）**。
4. 点击右上角下拉箭头 `⌄` → 选择 **从磁盘安装…（Install from Disk...）** → 选中 `offsite-0.6.7.zip` 并勾选启用。
5. 回到 3D 视图，按键盘 `N` 键展开右侧边栏，切换到 **`Offsite`** 标签页即可使用。

> **提示**：首次使用时建议点击面板顶部的刷新图标（初始化场景），会自动开启 **1 米绝对网格吸附**、**90° 旋转吸附**、**Solid 实体纹理显示模式**以及 **1:1 Minecraft 玻璃类方块渲染优化**（自动隐藏玻璃、染色玻璃、遮光玻璃、玻璃板、铜格栅、冰、黏液块、蜂蜜块等透明方块的背面与**相邻同种方块之间的共享内面及多余线框边**，同时开启透明阴影，在单块搭建、`BlockGroup` 成组/体素化、`Tab` 组内编辑与 `Array`/`Mirror` 阵列中均实时生效，导出基岩版仍 100% 保留内部方块）。

---

## 2. 第一章：官方图标面板与 Blender 原生搭建

Offsite 完全遵循 **Blender 原生交互习惯**——不会劫持你的鼠标左键，也不需要学习陌生的新热键。你放置的每一个方块都是标准的 Blender 网格对象（共享链接网格数据），因此你可以像操作普通物体一样使用全部 Blender 原生快捷键与修改器。

### 演示视频 1：搭建方块、原生阵列与一键换材质

- **播放 / 下载视频**：[▶ `01_block_building_and_native_tools.mp4`（720p H.264，含中文字幕）](videos/01_block_building_and_native_tools.mp4)

<video src="videos/01_block_building_and_native_tools.mp4" controls width="100%"></video>

![Offsite 官方图标面板与真实贴图方块](images/01_palette_ui.png)

### 核心操作指南

| 操作 | 方式 | 说明 |
| :--- | :--- | :--- |
| **挑选方块（不自动生成）** | 在右侧 **Offsite — Block Palette** 图标网格点击任意官方方块图标 | 支持按 10 大建筑分类与搜索筛选（共 **642 种最新基岩版建筑方块**，含全部 13 种木材、苍白橡木/白杨木、树脂砖/朱砂/硫磺/方解石/凝灰岩/铜系/黑石/深板岩、全部楼梯/半砖/墙/栅栏/栅栏门/活板门/铁栏/铁链、全 16 色混凝土/陶瓦/带釉陶瓦/羊毛/彩色玻璃）。**点击图标仅切换当前选中方块，不会误生成** |
| **像 Minecraft 一样通过 3D 游标放方块与铁轨** | 按 `Shift + 右键` 将 3D 游标点在任意方块表面（**完全兼容 `Array` 阵列、`Mirror` 镜像与 `BlockGroup` 生成的方块**），再点击 **`+ Add Block`**（或 `Shift + A`） | 自动识别点击的方块外露面法线，把新方块或铁轨直接放到对应面外侧的相邻格（如点在阵列桥面顶部即平铺在桥面上，点在侧面即向外延伸，不会错位叠进原方块）；下方的 **`Offset`** 偏移量支持小数精度（如 `0.5`，方便将方块紧贴 Blender `0..1` 网格线与 `Z=0` 地面），且与 3D 游标贴面放置、阵列、铁轨自动连接及导出完全对齐；在 `Array` 阵列铁轨旁继续铺设或修改阵列偏移时，铁轨也会实时自动朝向、爬坡并衔接 |
| **移动 / 旋转 / 复制 / 删除** | 原生快捷键 `G` / `R` / `Shift + D` / `Alt + D` / `X` / `Ctrl + Z` | 配合顶部 `1m / 90°` 吸附按钮，移动自动对齐整数网格，旋转自动对齐 90° 朝向（楼梯、原木、活板门竖立百叶窗、箱子、漏斗、熔炉朝向导出时自动换算） |
| **批量替换材质（Swap）** | 选中单个方块或 **`BlockGroup` 方块组**（含体素化结果与嵌套组）后点击 **`Swap Selected`** | 将选中的所有方块或方块组成员一键替换为当前激活的方块材质，无损保留位置、旋转朝向、含水状态与 `Array`/`Mirror` 修改器；替换玻璃类方块时自动启用/移除相邻玻璃内面剔除，替换 `Shift + D` 复制的单个方块组时自动写时复制隔离，不影响未选中的原组 |
| **成组与原生修改器（Block Groups）** | 选中多个方块直接按 **`Ctrl + G`** 成组，按 **`Tab`** 原地进入/退出组内编辑，按 **`Ctrl + Alt + G`** 拆散烘焙（普通非 Offsite 物体完全透传原生快捷键） | 使用 Blender 原生集合 + 几何节点组（`BlockGroup`），可对**整组不同方块**统一叠加 `Array` / `Mirror` / `Curve` / `Lattice` 修改器；按 `Tab` 时源方块直接原地解锁（阵列/镜像保持线框实时预览，且新放方块自动加入组内），导出时自动识别每个方块的种类与镜像朝向 |
| **含水方块（Waterlogged）** | 选中楼梯、半砖、栅栏等方块后，在顶部卡片勾选 **`Waterlogged`** | 导出至基岩版时自动写入 Layer 1 含水层（在方块组内同样保留） |
| **1:1 铁轨自动连接（全 4 种铁轨）** | 在 Utility 分类或搜索 `rail` 选择 **普通铁轨 / 动力铁轨 / 探测铁轨 / 激活铁轨** 并放置/拖动/复制 | 1:1 还原 Minecraft 原版 `RailState` 连接机制：实时自动形成 **90° 弯道（`rail_direction 6..9`）**、**45° 爬坡斜轨（`2..5`）**、**2 连接饱和锁定（已有直线不被旁侧新轨掰弯）**、**T 字路口东南法则（默认 South-East，勾选 `Powered / Switched` 即按红石切换分支）**，动力/探测/激活铁轨严格限制直线与斜坡并支持点亮态贴图，且兼容 `Array` 斜坡阵列与 `Mirror` 镜像反射 |
| **一键生成示例建筑** | 点击图标网格底部的 **`Pavilion`** 按钮 | 自动生成 327 个原生方块组成的示例凉亭（自动叠加当前 `Spawn Offset`） |

![使用原生 Blender 工具构建的 327 方块示例凉亭](images/02_native_building.png)

---

## 3. 第二章：导入基岩版 / Realm 地图区域与容器状态保留

你可以把**本地基岩版世界**、**导出的 `.mcworld` 存档**、**`.mcstructure` 结构文件**，甚至直接通过微软/Xbox 账号登录拉取 **Minecraft Realms 领域服云端存档**，截取指定坐标范围 `From (X1, Y1, Z1)` 到 `To (X2, Y2, Z2)` 导入 Blender 进行改造。

### 演示视频 2：导入地图坐标范围与保留箱子物品改造

- **播放 / 下载视频**：[▶ `02_import_map_and_container_edit.mp4`（720p H.264，含中文字幕）](videos/02_import_map_and_container_edit.mp4)

<video src="videos/02_import_map_and_container_edit.mp4" controls width="100%"></video>

![导入地图与 Realm 坐标范围面板](images/03_import_panel.png)

### 第一步：选择地图来源

在右侧 **`Import Map / Realm Region`** 面板顶部，根据你的地图位置选择以下三种模式之一：

1. **`World Folder`（本地存档 / 已下载的 Realm 备份文件夹）**
   - 点击 **`Scan Local / Downloaded Realms`** 自动扫描 Windows 本机 Minecraft 基岩版目录（支持 UWP 与 GDK/GDK Preview 路径），直接点击扫描出的世界名称即可选中；也可以手动指定包含 `db/` 子目录的世界文件夹。
   - **Realm 推荐方式（最稳妥）**：在游戏内进入 **Realms 设置 → 世界 → 下载世界**，下载后即可直接在本机 `World Folder` 中扫描到！
2. **`.mcworld / .mcstructure`（压缩存档或结构文件）**
   - 直接选择导出的 `.mcworld`（自动解压读取 LevelDB 区块数据与方块实体）或 `.mcstructure` 文件。
3. **`Realm Cloud`（直连 Realms 云端下载）**
   - 点击 **`Sign In`** 获取微软设备登录码并在浏览器完成 Xbox Live 授权 → 点击 **`Complete Sign-In`** 刷新你的领域服列表 → 选中目标 Realm 后点击 **`Download Realm & Import Region`** 即可直接下载最新备份并导入。
   - 登录凭证仅保存在 Blender 本地用户配置目录（`offsite_auth`），不会写入 `.blend` 工程文件。

### 第二步：输入坐标范围并导入

1. 选择维度 **`Dim`**：`Overworld`（主世界，Y: `-64..319`）、`Nether`（下界，Y: `0..127`）或 `The End`（末地，Y: `0..255`）。
2. 输入要导入的 Minecraft 整数坐标起止点：
   - **`From (X1, Y1, Z1)`**：区域起点坐标（例如 `-4, 63, -4`）
   - **`To (X2, Y2, Z2)`**：区域终点坐标（例如 `10, 70, 10`）
   - *注：X1/X2 顺序填反也没关系，插件会自动规范化为最小到最大边界。*
3. 点击 **`Import Map Region`**。插件会：
   - 自动解析基岩版 LevelDB `v8/v9` 子区块调色板与方块状态（包括未在内置图鉴中的模组/装饰方块，也会离线自动注册并完整保留原始 NBT 状态）；
   - 将导入区域的最小角 `(min_x, min_y, min_z)` 映射到 Blender 原点 `(0, 0, 0)`，并自动将导出目标坐标锁定为原世界坐标；
   - **完整提取并绑定该区域内全部方块实体（BlockEntity / NBT）**。

### 第三步：在 Blender 中编辑建筑并保留容器状态

![选中储物箱查看保留的容器物品与 NBT 状态](images/04_container_status.png)

当你在 Blender 中选中一个导入的**储物箱、大箱子、木桶、潜影盒、熔炉、高炉、烟熏炉、发射器、投掷器、漏斗或告示牌**时：

- 右侧顶部卡片会实时显示 **`PACKAGE` 状态徽章**，例如：
  `Chest ('Treasure Chest': 3 stacks — diamondx64, netherite_swordx1, golden_applex16)`
- 面板顶部统计栏会同步显示当前场景包含多少个保留状态的特殊方块，例如 `401 blocks (4 BE)`。
- **支持自由移动与旋转**：你可以用 Blender 原生 `G` 移动箱子、`R` 旋转箱子朝向，甚至 `Shift + D` 复制箱子——内部所有物品槽位、数量、附魔词条、自定义名称（`CustomName`）以及含水标记都会**自动跟随新的坐标与朝向**，并在导出回游戏时精准还原！
- **支持删除旧方块**：直接用 `X` 删除不需要的旧墙体或屋顶方块，导出回原区域时会自动把被删位置替换为空气，同时绝不影响导入范围外的任何地形或箱子。

---

## 4. 第三章：导出并替换回 Realm 领域服或本地地图

编辑完成后，展开右侧 **`Export / Replace Back`** 面板即可一键导出。如果是从现有地图导入的区域，面板顶部会自动显示已锁定的导入范围（如 `Imported: (-4, 63, -4)..(10, 70, 10)`），并默认勾选 **`Replace Edited & Deleted Blocks`**。

### 演示视频 3：导出替换行为包（.mcpack）与部署命令

- **播放 / 下载视频**：[▶ `03_export_replace_realm_mcpack.mp4`（720p H.264，含中文字幕）](videos/03_export_replace_realm_mcpack.mp4)

<video src="videos/03_export_replace_realm_mcpack.mp4" controls width="100%"></video>

![Export / Replace Back 面板与替换模式部署命令](images/05_export_replace.png)

### 方式 A：通过行为包 `.mcpack` 替换到 Realm 领域服（推荐，无需整包重传存档）

1. 确认 **`Replace Edited & Deleted Blocks`** 已勾选（确保你在 Blender 中删掉的旧方块会在游戏里被正确清除，而被保留/移动的方块与箱子物品完整覆盖回去，且**范围外地形 100% 保持原样**）。
2. 确认 **`Target Minecraft Coordinates (X, Y, Z)`**（导入区域时已自动填好原地图起点坐标；新建建筑时请填写你希望落地的游戏坐标）。
3. 点击 **`Export .mcpack (Replace on Realm)`** 保存 `.mcpack` 行为包。
   - 若建筑超过 `64×256×64`，插件会自动无痕切分为多个 64×64 结构瓦片，并在函数里自动注入 `tickingarea` 预加载指令，防止远端区块未加载导致缺块。
4. **在 Realm 领域服部署步骤**：
   1. 双击生成的 `.mcpack` 文件，Minecraft 基岩版会自动弹出“正在导入 → 成功导入行为包”。
   2. 在 Minecraft 中打开 **Realms 设置 → 行为包 → 启用刚导入的 Offsite 行为包**（并确保领域服已开启“作弊/管理员指令”）。
   3. 进入你的 Realm 领域服，打开聊天栏执行插件面板底部一键复制的部署指令：
      ```mcfunction
      /function offsite/<你的建筑代号>/deploy
      ```
   4. 建筑会立即落位到指定坐标，你删掉的旧块被清除，移动/旋转后的箱子与内部所有物品、附魔、告示牌文字全部原样恢复！

### 方式 B：离线直接写回本地存档 / `.mcworld`（无需开启作弊）

如果你是从 **`World Folder`** 或 **`.mcworld`** 导入的地图，且不想在游戏里开启作弊指令：

1. 在 **`Export / Replace Back`** 面板点击 **`Patch Local World / .mcworld Directly`**。
2. 选择要输出的 `.mcworld` 文件路径（或直接写回本地存档目录；插件绝不会覆盖原 `.mcworld` 文件，始终写出安全的新副本）。
3. 插件会直接通过内置纯 Python LevelDB 编码器重写对应子区块（SubChunk v9）与方块实体记录（`0x31` BlockEntity），**范围外的一切区块与容器原封不动**。
4. 双击输出的新 `.mcworld` 即可在本地打开，或在 **Realms 设置 → 替换世界** 上传回领域服（全程无需开作弊，成就系统不受影响）。

---

## 5. 坐标系换算与高级工具

### Blender 与 Minecraft 基岩版坐标对照

| Blender 3D 视图轴 | Minecraft 基岩版世界轴 | 方向说明 |
| :---: | :---: | :--- |
| **`+X`** | **`+X`（东 / East）** | 水平向右 |
| **`+Y`** | **`-Z`（北 / North）** | 水平向前（基岩版北向为 `-Z`） |
| **`+Z`** | **`+Y`（上 / Up）** | 垂直高度（主世界限制 `-64 .. 319`） |

### 内置实用工具（`Tools & Custom Blocks` 折叠面板）

- **Block Groups & Native Modifiers（方块成组与原生修改器）**：直接支持 Blender 原生快捷键 **`Ctrl + G`**（成组）、**`Tab`**（原地进入/退出组内方块编辑，编辑期间新添加方块自动入组并实时反映到阵列/镜像预览）与 **`Ctrl + Alt + G`**（烘焙拆散），同时对普通 Blender 物体保持原生快捷键透传，并提供快捷 **`+ Array`** / **`+ Mirror`** 按钮。
- **Box Fill（盒体填充）**：按网格坐标快速生成实心块体（Solid）、空心房间外壳（Hollow）或批量清空（Clear）。
- **Mesh to Bedrock Blocks（网格体素化）**：选中任意普通 Blender 3D 模型一键体素化为颜色最匹配的 Minecraft 方块建筑。采用世界空间 `3×3×3` 子体素体积采样 + 6 邻域空心壳体算法，精准还原 1 格厚墙体、房间内腔、门洞缺口与薄片结构，彻底消除墙体内侧多生成一圈方块的问题；默认勾选 **`Group Result (Block Group)`** 与 **`Remove Original Mesh`**，体素化后会自动成组选中并移除原始网格（`Ctrl + Z` 可一键撤销还原原网格，按 `Tab` 可原地编辑或 `Ctrl + Alt + G` 拆散）；勾选 **`Voxelize from Boundary`（默认开启）** 时，例如 `3×3×3 m` 的立方体会精确生成 **`3×3×3`（27 块）** 方块，并支持叠加 `Spawn Offset`。
- **Add Custom Bedrock Block（自定义方块）**：添加任意基岩版或第三方 Add-On 方块 ID、朝向模式与材质颜色，立即加入右侧图标调色板。

---

## 6. 常见问题（FAQ）

<details>
<summary><b>Q1：为什么我放入的方块在 Blender 视图里看起来是纯灰色的，没有像素贴图？</b></summary>

Blender 默认的 Solid 实体着色模式使用 `Material` 纯色显示。点击右侧 Offsite 面板顶部的刷新按钮（初始化场景），或在 3D 视图右上角着色下拉菜单中将 **Color** 切换为 **`Texture`** 即可立即显示高清官方像素贴图。
</details>

<details>
<summary><b>Q2：移动导入的大箱子（Double Chest）时有什么注意事项？</b></summary>

如果两格大箱子在 Blender 中**同时平移相同的偏移量**（或保持原地不动），插件会自动同步更新两半箱子的 `pairx` / `pairz` 配对坐标，在游戏里仍保持相连大箱子且两半物品全部完整。如果只单独拆开移动其中一半，插件会自动清除失效的配对标记，使其安全变成独立单箱且不丢失内部物品。
</details>

<details>
<summary><b>Q3：导出时提示 Overworld Y 超出范围（-64..319）怎么办？</b></summary>

Minecraft 基岩版主世界的合法建筑高度为 `Y = -64` 到 `Y = 319`。请检查 `Target Y` 与建筑高度之和是否超出此区间；若目标维度为下界或末地，可适当调整 `Target Y` 或在面板中取消勾选 `Overworld Y Guard (-64..319)`。
</details>

<details>
<summary><b>Q4：Realm 里运行 <code>/function offsite/.../deploy</code> 提示找不到函数或权限不足？</b></summary>

请依次检查：
1. 你在 Realm 中拥有 **操作员（Operator）** 权限，且世界设置中已开启 **启用作弊（Activate Cheats）**；
2. 行为包已在 **Realms 设置 → 行为包 → 已激活** 中启用并重新进入领域服；
3. 如果想在**不开作弊**的情况下更新 Realm，请使用第三章的 **方式 B（导出 `.mcworld` 后在 Realm 设置中替换世界）**。
</details>
