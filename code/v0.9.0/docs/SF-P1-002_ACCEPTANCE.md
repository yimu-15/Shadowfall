# SF-P1-002 — v0.1.1 Combat Feel

Baseline: user-accepted v0.1.0 (commit 73b45a9), Godot 4.7.2, Windows. This update replaces the listed source files, not project.godot, local UID files or Git metadata. No external assets or Python dependencies. This is an unexecuted candidate until local Godot tests pass.

## Gameplay contract

- WASD unchanged; LMB held repeats attacks. Aim locked on intent; windup 0.10 s, then impact, then 0.26 s recovery. Movement is 45% during both phases; attacks and rolls mutually exclusive. No input buffering or animation cancel. Timings are quantized by 60 Hz physics.
- Space on press starts roll when ready and stamina >=30; move direction, else last facing. Roll speed 235 px/s; nominal duration 0.22 s; immune while roll state active; original collision masks remain unchanged (cannot pass walls or monsters). No held-key auto-repeat. Stamina 100, cost 30, regeneration 24/s after 0.65 s from roll start and only outside roll. Regen capped at 100. Roll does not reset ordinary hit immunity.
- Slimes show an orange-red circular warning for 0.32 s, within 20 px start radius, 24 px impact radius; 8 damage if player in radius and not immune. Cooldown 0.95 s after resolution. Positive damage interrupts warning, with at least 0.35 s cooldown. Idle/chase/hurt/dead retained.
- Critical probability 15%, one random draw per resolved swing (shared across targets), damage round(base*1.5), actual applied damage displayed. Crit RNG seed 1730, spawn seed 1729. Lethal damage cancels unresolved player attack. No new enemy/XP/level balance changes.
- World camera shake for 0.12 s on actual damage; normal hit 1.5, crit 3, player damage 2.5 internal pixels (nominal amplitude). Camera returns to zero; HUD remains fixed. Shake does not consume gameplay RNG or move actors. Real mouse coordinates still follow the rendered camera; deterministic experiments should disable shake or explicitly standardize camera/input mapping.

## Manual test matrix

| ID | Action | Expected |
|---|---|---|
| M01 | Launch via F5/CLI | Four slimes, HP 100, LV1, ATK12, STA100, no recurring errors |
| M02 | WASD, diagonal movement, map edges | Moves, diagonal speed normalized, no wall penetration |
| M03 | Click toward slime; turn mouse immediately | Windup, slash in locked direction, no early hit, recovery, next attack |
| M04 | Hold LMB; press Space while attacking | Repeats after cooldown; roll rejected during attack |
| M05 | Space with/without WASD | Directional roll / facing roll, visible trail, STA drops by 30 |
| M06 | Roll repeatedly when ready | Insufficient stamina prevents roll; later regeneration restores it; <=100 |
| M07 | Hold Space without releasing | Only one roll per press |
| M08 | Roll into wall or enemy | Collision remains, no tunneling through wall |
| M09 | Approach slime without attacking | Orange warning first, then HP loss if still in range |
| M10 | Leave warning circle before impact | No damage from that slime |
| M11 | Time roll across impact | No damage while rolling; normal damage resumes later |
| M12 | Hit warning slime | Warning disappears, no delayed hit from canceled warning |
| M13 | Attack until a CRIT appears | Gold CRIT number, larger shake; damage capped by remaining enemy HP |
| M14 | Hit enemy / take damage | World shakes briefly, HUD fixed, then camera resets |
| M15 | Kill three slimes, then fourth | LV2 HP115 ATK15 XP0 after 3; next wave after 4; XP12 |
| M16 | Die then R | Game over then reset HP, XP, level, wave, stamina |
| M17 | Headless smoke | PASS failures=0; no parse/runtime errors |
| M18 | Run offline without Python | Game works normally |

Manual M10-M12 can be isolated by approaching only one slime. No new research dataset yet. The smoke tests freeze actors and exercise direct timing methods; they do not certify actual input, rendering, physics collisions, real-time alignment or measured frame rates. For visual inspection use actual screenshots. For research pairing see RESEARCH_CONTRACT.md.
