# Shadowfall v0.2.4 — SF-P2-005 (candidate)

An offline top-down action RPG with a safe town and a persistent forest encounter region. All visuals are drawn by original procedural code; no third-party assets, music, models or networking. No Windows executable is included; open the Godot project.

## Windows
1. Install Godot 4.7.2 Stable Standard x86_64 from https://godotengine.org/download/windows/ (archive: https://godotengine.org/download/archive/). Extract the engine, preferably to `D:\Tools\Godot`.
2. Extract the project to `D:\Shadowfall` (the directory containing `project.godot`). Import that file in Godot Project Manager. Press F5 to start the adventure in town. F6 on forest.tscn runs the legacy arena fixture.
3. WASD move; left mouse button aim/attack (hold to repeat); Space rolls; 1–6 selects unlocked skill; K opens/closes skill upgrades near the town mentor; right mouse casts; nearby loot is collected automatically; E interacts with NPCs, portals and rest points; B opens/closes the live inventory; W/S or arrows select, Enter equips/uses, X drops, F sells near the town merchant, T shops near the merchant, U/I unequip weapon/armor; H uses a health potion outside the bag; R restarts the whole run.
4. From PowerShell inside project, use the **console** Godot executable for reliable CLI logs:

```powershell
$Godot = 'D:\Tools\Godot\Godot_v4.7.2-stable_win64_console.exe'
& $Godot --path (Get-Location).Path
& $Godot --headless --path (Get-Location).Path --editor --import
& $Godot --headless --path (Get-Location).Path --script res://tests/smoke.gd
```

Adjust the executable path to its actual filename. `tools/run.ps1` and `tools/test.ps1` are optional wrappers.

## Gameplay
- Four slimes in wave 1; wave 2 has two slimes, a skeleton and an archer; wave 3 onward has one of each including the elite. Each new wave adds 15% of base HP, rounded to nearest integer. Slimes have 30 base HP, 8 melee damage, 12 XP per kill. Walk into aggro range to attract them.
- Player starts with 100 HP, 12 base damage, 0.10 s windup + 0.26 s recovery, 0.65 s post-hit invulnerability. Aim via mouse. Attack geometry is a 39-unit sector with 0.95 rad half-angle. Can hit multiple monsters.
- Level 2 at 36 XP (three kills); each level raises maximum HP by 15 and attack by 3 and restores HP. Next level requirement increases by 12. After four kills the next wave starts after 1.5 s.
- Slimes have Idle, Chase, Attack, Hurt, Dead states. Patrol, bosses, audio and full menu are deliberately deferred.
- HUD and game-over screen use original procedural graphics, Simplified Chinese text and OS-provided fonts via SystemFont. No font files included.

## Tests
`tests/smoke.gd` tests stats, attack geometry, cooldown, actual scene instances, kill counting, next-wave transition, death and research event separation. It deliberately freezes actor physics and uses direct method calls; it does not test keyboard input, rendering, collision dynamics or real-time behavior. Verify those manually using the checklist. No Godot execution result is claimed by the authoring environment.

## Git
```powershell
git add .
git commit -m "feat: add loot, inventory, equipment and potions"
```
Preserve accepted tags through `v0.1.7`; tag `v0.2.0` only after acceptance. Ignore Godot's `.godot/` cache; commit generated `.uid` source metadata if Godot creates it.

See `docs/RESEARCH_CONTRACT.md`, `docs/DATASET_SCHEMA.md`, `docs/ACCEPTANCE.md` and `assets/ASSET_SOURCES.md`.

## SF-P1-002
See `docs/SF-P1-002_ACCEPTANCE.md` for the precise combat rules and local test matrix. Existing `docs/ACCEPTANCE.md` is historical v0.1.0 acceptance, including its old three-hit rule; in v0.1.1 three normal hits still kill a fresh slime, but critical hits can shorten this.

## SF-P1-003
See `docs/SF-P1-003_ACCEPTANCE.md` for new rules and both test suites. `tests/smoke.gd` is unchanged (62 checks expected); `tests/skills_smoke.gd` adds real PhysicsServer ray queries and skill tests. No local Godot execution was available during patch authoring.

## SF-P1-004
See `docs/SF-P1-004_ACCEPTANCE.md`. Existing smoke and skills tests are unchanged. Run `tests/inventory_smoke.gd` (54 checks on the full path). Inventory holds eight individual items; gold does not occupy slots. The game continues while the bag is open. No persistent save or shop yet.

## SF-P1-005
Simplified Chinese HUD, inventory, skill labels, notifications, combat feedback and window title. Internal item IDs, labels, RNG and gameplay rules are unchanged. See `docs/SF-P1-005_ACCEPTANCE.md`. Changing the project display name may change the default `user://` path; no persistent save system exists yet.

## SF-P1-006 — 中文背包与旅行商店 (v0.1.5 candidate)
- B 打开/关闭背包；W/S 或上下方向键选择；Enter 使用/穿戴；U/I 卸下武器/护甲；X 丢下选中物品（可用 E 重新拾取）；F 出售选中背包物品。
- T 打开临时旅行商店（默认购买）；Tab 切换购买/出售；W/S 或上下方向键选择，Enter 交易；T 返回背包，B 关闭面板。商店没有库存限制，战斗继续。只有存活且动作就绪才能交易。
- 购买价格固定，出售为购买价格的一半向下取整。出售/丢弃装备前先卸下。满背包拒绝购买，金币不足不扣钱。装备和金币仍随 R 重开重置。
- 四套既有测试不变，新增 `tests/shop_smoke.gd`。详见 `docs/SF-P1-006_ACCEPTANCE.md`。本轮不引入导航、NPC、存档或 Python。

## SF-P1-007 — 精英怪物与森林导航
森林新增三个实体障碍，敌人采用四连通 AStarGrid2D、Manhattan 启发式、直接路径与限频重规划。第三波起加入暗影守卫，交替使用普通攻击和大范围蓄力攻击。详见 `docs/SF-P1-007_ACCEPTANCE.md`；六套测试中的前五套保持不变。

## SF-P1-008
Four gear qualities; legendary weapon/armor, distinct weapon hit effects, armor tint/impact flash, K skill upgrade panel, three skill slots with slot 3 locked initially, and linear wave HP scaling. See `docs/SF-P1-008_ACCEPTANCE.md`.


## SF-P2-001 — 灰烬镇与幽影森林
- F5 从灰烬镇安全区域开始。靠近商人、导师、恢复点、传送入口按 E；森林入口在镇东侧，返回入口在森林西侧。T/K 快捷面板及实际买卖、技能强化须在对应 NPC 范围内；背包仍可随时使用。
- 同一运行场景内切换区域，不重载玩家；等级、生命、金币、背包、装备、技能等级、森林怪物实例、掉落及波次计时保留。离开森林冻结波次与怪物；投射物和短时反馈被清理。R 重新开始整局，不是存档。
- 26px 自动拾取，按距离与掉落ID排序，障碍遮挡检查；满背包自动收取金币部分，物品保留。X 丢弃后必须离开范围再回来才能自动收取。打开面板或死亡暂停收取。
- `forest.tscn` 是历史竞技场测试入口，保留远程商店/导师与原子 `try_pickup()` 测试接口，正常游戏无 E 拾取。旧七套测试保持原文件，新 `adventure_smoke.gd` 51项检查。见 `docs/SF-P2-001_ACCEPTANCE.md`。
- 当前仍是两个固定屏幕区域、森林波次战斗，无地牢、磁盘存档或大型世界地图。

## SF-P2-002 — 大型幽影森林 (v0.2.1 candidate)
- F5 主场景为 `scenes/exploration.tscn`。灰烬镇保持480×270；幽影森林960×544，480×270视口，镜头跟随且中心限制在边界内，M切换小地图。
- 四个独立营地；进入150px激活四只怪物；营地清理后冷却18秒，离开180px以外后重新待激活。营地阶数=营地序号(1起)+已清理次数，怪物HP沿用15%线性阶数增长。活跃怪物仍可追击跨营地，不实现脱战归位或全局波次刷新。
- 15×8探索格，实际访问记一次，M地图仅显示已访问格与已发现营地。进度向下取整。每营地宝箱首次清理后可按E打开一次，固定奖励生成地面掉落，仍自动拾取（满背包金币可收、物品保留）。
- 返回灰烬镇冻结森林敌人、计时与探索数据；回森林继续。不保存到磁盘。R重新开始整局。
- 旧 `forest.tscn` 与 `adventure.tscn` 保留作为历史回归入口，八套测试脚本不变。新增 `tests/exploration_smoke.gd`（47项）。

## SF-P2-003 — 遗忘地牢 (v0.2.2 candidate)
- 主场景为 `scenes/dungeon_adventure.tscn`。从幽影森林东侧 (920,270) 靠近入口按 E；清理两个不同森林营地才能进入，反复刷同一营地不算两个。地牢西侧 (36,270) 按 E 返回森林，再从森林西侧回镇。
- 地牢960×544，三个独立房间，四只怪物/房，阶数4、5、6。清除房间解除实体门禁并重建当前导航；最后一房有两只暗影守卫。地牢房间本局不刷新。每房一次性宝箱，自动拾取；最终宝箱曜日圣剑+80金币。通关解除首领封印，仅提示后续开放，不包含首领战。
- 森林、村庄、地牢的怪物与地面掉落互相隔离。地图切换保留玩家及成长状态、冻结非活动区域，清除飞行投射物。M切换当前区域小地图；R重开。无磁盘存档。
- 旧九套测试文件保持不变。新增 `tests/dungeon_smoke.gd`（62项预期）。详见 `docs/SF-P2-003_ACCEPTANCE.md`。

### v0.2.3 — Story and quest journal (SF-P2-004)
Main scene: `story_adventure.tscn`. In Ashen Town approach the elder at (240,108) and press E. J opens/closes the journal; W/S or arrows select; Enter accepts or claims at the elder only; B/E also close it. Three sequential main quests and three independent side quests; existing combat/exploration progress counts retroactively. The gear objective requires rare or better equipped at claim, and consumes no gear. Rewards directly credit gold and normal XP once. The journal does not pause enemies. R resets this run; no disk save or boss fight yet. Historical scenes keep prior rules.

## v0.2.4 — arsenal
New main scene `arsenal_adventure.tscn` adds three weapon profiles, 12-slot inventory with five-unit potion stacks, expanded 12-product merchant and six skills with 16 upgrade rows. Legacy fixtures retain original capacity/skill/stock rules. See `docs/SF-P2-005_ACCEPTANCE.md` for controls, prices and tests. `tools/test.ps1` now runs all 12 suites with exact expected counts and logs. No disk saves yet.

## v0.2.5 — SF-P2-006: presentation polish
The main scene is `scenes/polished_adventure.tscn`. It inherits the accepted arsenal scene with `presentation_mode = true`. Geometry, simulation and research payloads are unchanged. Canvas-items stretch renders the same logical 480×270 layout at the window resolution; HUD text uses linear filtering and outlines. Original procedural player/enemy art, forest tiles/obstacles, town roofs, dungeon stonework, skill icons, and local WAV cues are included. F6 mutes/unmutes, F7/F8 change effect volume by 10 percentage points (0–100, default 65). Settings are in-memory only. Optional `python tools/generate_audio.py` regenerates assets; Python is not a runtime dependency.
Run `powershell -ExecutionPolicy Bypass -File .\tools\test.ps1 -Godot <path-to-console-exe>` after extraction. All 12 prior suites remain byte-identical; presentation adds 37 expected checks (629 total). See `docs/SF-P2-006_ACCEPTANCE.md`.

## v0.2.6 — 暗影领主
正常主场景 `boss_adventure.tscn`。清理三个地牢房间后，在封印圣殿东侧按 E 唤醒暗影领主。三个阶段，转换阈值 420/210 HP，转换 0.9 秒免疫；转换上限伤害截断。允许退回村庄，Boss 与守卫保持原实例；敌方投射物在切换区域时清除。最终掉落曙光战甲及180金币，120经验直接结算。守卫无经验及掉落。Boss 不受击退与硬直影响，仍可减速。旧场景保留原封印预览。正式结局及存档后续实现。

## v0.2.7 — 破晓之时 (SF-P3-002)
主场景 `ending_adventure.tscn` 继承 Boss 冒险。第四章任务 `main_dawn` 追加在原有六条任务之后，前三章交付后解锁；Boss 已击败可追溯计入目标。长老处接受并交付后获得200金币、150经验，首次通关结算自动显示。Enter/V/B/J/E关闭；通关后回镇按V回顾结算。时长为通关前正常物理帧累积的模拟秒数（含菜单时间，不是挂钟）；首次交付后冻结。结算不改变自由探索、装备、任务、区域或怪物状态。R重开清空本局，仍无磁盘存档。旧场景保持六条任务。新增60项预期检查，共757项；运行 `tools/test.ps1` 验证全部15套。

### v0.2.8 — 主菜单与安全存档（SF-P3-003）
F5 在灰烬镇手动存档；返回村庄、与恢复点交互、领取任务奖励后自动存档。Esc 或 R 打开暂停菜单（R 不再直接销毁进度）。可在镇内保存并返回标题画面，其他区域只能放弃未保存进度后返回。主菜单支持开始新游戏、继续游戏、音效设置及退出；存在可用存档时，新游戏需要再次确认，下次存档才覆盖旧进度。主档损坏时自动尝试上一份有效备份。首次通关结算及奖励领取标记保留。正式存档为 `user://shadowfall_save_v1.json`，独立设置为 `user://shadowfall_settings_v1.json`。当前是安全检查点，不是任意战斗帧存档；恢复时取消未结算攻击预警、路径缓存、投射物及临时表现。旧版历史场景不读写磁盘存档。

## v0.3.0 (release candidate)
Difficulty selection for new games, backwards-compatible saves and display settings, death checkpoint reload and F9 frame diagnostic. See `docs/PLAYER_GUIDE.md` and `docs/SF-P3-004_ACCEPTANCE.md`. Run `tools/test.ps1` and `tools/export_windows.ps1` with the matching Godot executable.

### SF-P4-001 research pilot (game v0.3.0 remains unchanged)
See `docs/SF-P4-001_ACCEPTANCE.md`. Explicit `--script res://tools/research_capture.gd` with a graphical display, independent from player saves. `tools/research/validate_pilot.py` verifies the separate public/private artifacts. No formal dataset or fault injection yet.

Research SF-P4-002: opt-in `tools/research_fault_capture.gd`, `tests/fault_smoke.gd` and `tools/research/validate_fault.py`. Proposed eight visual faults plus clean control on actual potion purchases; experimental infrastructure only. See `docs/SF-P4-002_ACCEPTANCE.md`.

Research SF-P4-003: `tools/research_equivalence_capture.gd`, `tests/equivalence_smoke.gd`, `tools/research/validate_equivalence.py`. Six constructed hidden-state pairs; exact RGB observation equality required under explicit mask + stale-frame fault. See `docs/SF-P4-003_ACCEPTANCE.md`. No formal dataset or model training.

### SF-P4-004 candidate
See docs/SF-P4-004_ACCEPTANCE.md for controlled purchase dataset capture and fixed context-group split.
