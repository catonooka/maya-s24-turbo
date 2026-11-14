# GLM-5.3-Flash 4x3090 — careful bench + campaign record (2026-11-14)

## Configuration under test
- `exl3-ck0-m15m.json` on **4x RTX 3090** (gpu [0,1,2,3], `--layer-split auto`): 1.5M context
  pool, 262,144 KV positions resident in VRAM, DFlash2 Q4_K_M drafter, spec=8,
  DEFER_CPU=2, CKPT_EVERY=0, KV_INT8, RAM_RESIDENT (whole 125 GB pack pinned in DRAM),
  8 conversation slots in /dev/shm (48 GB), WARM_PROMPT=2048, DFLASH_TL instrument.
- Engine: maya v1.1.56 fork branch `glm3-3090x3` (+ FETCH_WIDE port, serve spec-default patch,
  and the new opt-in MAYA_GLM_FIXED_MOVES knob, commit c28109c6).
- Power: stock 225 W caps, no clock lock.

## Careful bench (official `--bench`, 3 consecutive runs, same day/script)
| run | decode mean | code / prose-expo / HTML | prefill @2k | prefill @8k |
|---|---|---|---|---|
| r1 | 83.6 | — | — | 563 |
| r2 | 84.9 | — | — | 562 |
| r3 | 83.1 | 83.5 / 77.2 / 88.6 | 415 | 562 |
| **mean** | **83.9 ± 0.9** | | | 562-563 |

Raw receipts: `benches/4gpu-1114/bench-m15m-r{1,2,3}.txt`.

## Power sweep (ck0-4GPU, official bench ladder, same day)
| cap | decode mean | pf @2k | pf @8k |
|---|---|---|---|
| 225 W | 83.2 | 444 | 656 |
| 240 W | 83.5 | 455 | 677 |
| 255 W | 84.8 | 461 | 690 |
| **260 W** | **86.0** | 462 | 698 |
| 280 W | 85.7 | 470 | 716 |
| 300 W | 86.6 | 474 | 728 |

Decode knee at **260 W** (+3.4% over 225), plateau above (280 within noise, 300 +0.9).
Prefill climbs linearly to 300 (+10.9% over range). At 300 W the clocks hold 1890-1950 MHz
under load; a clock lock there also buys nothing more (88.9 vs 86.6 = +2.6, inside the
noise of the sweep's spread). 300W+lock pair bench on m15m: 88.9 mean (86.6/84.7/95.2),
prefill 450/629. **User decision: 225 W stays the standing cap.**
Receipts: `bench-p{225,240,255,260,280,300}.txt` (in the engine worktree) + summary
`power-sweep.txt`.

## Config pair on 4 cards (225 W)
| | m15m (1.5M window) | ck0 (262k window) |
|---|---|---|
| decode mean | 82.1-83.9 | 83.7 |
| prefill @2k / @8k | 415-416 / 562-563 | 443-444 / 650-656 |
The 1.5M pool costs almost nothing on 4 cards (the 3-card starvation — cpu lane 39% of
wall, 49.7 t/s — was a 3-card problem). ck0 keeps a +15% @8k prefill edge; both configs
stand, switch via `run-exl3.sh <config>`.

## Long-context stability gate
- 125,029-token prompt: prefill **1644 tok/s** sustained (4x31296 chunks, 76 s), KV streaming
  99.92% of 3.93M block reads from VRAM (6.7 MiB RAM), coherent answer, follow-up turn at
  depth = 1.26 s (snapshot/delta reuse, 103-token delta prefill). No OOM/death.
- Warm add-on questions (same conversation, 7.5k depth): total wall 1.6-1.9 s, engine decode
  47-53 t/s. Tier self-warm measured: first turn on fresh content 19 RAM fetches/tok at 93.6%
  hit, next turn 4-7 fetches at 98.7% — placement adapts within one turn.
- Literal 1.5M-token fill not run (~45+ min prefill); pool and streaming path verified to 125k.

## Acceptance forensics (DFlash2, temp 1.0)
- Per-draft acceptance ~53% and FLAT across positions (survival k=1..8: 56.9/29.7/15.4/8.1/
  4.5/3.0/2.4%); Q6_K drafter FLAT vs Q4 (35.3 vs 34.1% prose); depth economics BREAK-EVEN
  (7-ready rounds 41.4 ms vs 34.6 shallow for +16% commits; p_cum 0.9 calibrator already optimal).
- MTP NextN block (native, in pack): 63.5% prose / 88.7% code acceptance but 1-deep → LOSES
  on t/s (58.4/63.8 vs 60.6/77-81). Pipelined-window law re-confirmed on 4 cards.
- Round anatomy (DFLASH_TL): ~4.8 ms drafts + 26-29 ms verify window through 4 parts,
  3.02 tok committed per 34.3 ms round. The window is the wall, not the drafter.
- Client levers: prose acceptance jumps at lower temp/top_p (quality trade, user's call).

## Knob verdicts (all same-day A/B, engine lines as truth)
FLAT and removed: clock lock (-lgc; 225 W cap throttles to 1380-1935 MHz regardless),
POOL_CPUS spread, GROUP_EXPERTS=1, PREFILL_CPU_GATE=1, PREFILL_CALC=1, AHEAD=2+READ,
KDA_GRAPH=1 (refused under DFlash2 spec gate), spec-depth/DFLASH_MIN/_CUM tuning.
KEPT: WARM_PROMPT=2048 (first request skips cold path, +4.7 s boot), DFLASH_TL instrument,
FIXED_MOVES knob (speed-flat, placement-determinism opt-in, commit c28109c6).

## Upstream recon (v1.1.63 vs our v1.1.56 base, 73 commits)
- All 4 candidate commits (e0ee1293, 002adc8e, d964fea0, 6cd197cf) are LINK-MODE gated
  (AMD/remote helper) — dead knobs on a layer-split rig. FIXED_MOVES was the only portable
  piece; ported.
- 2-blocks/SM GEMV (exllamav3 ff88a8de2): maya already has it (EXL3_BOUNDS kMinBlocksMv=2-3).
- HIP-only upstream decode work does not transfer to sm_86.

## Remaining levers (queued, need kernel surgery)
1. Window-wide CUDA graphs per part (launch-gap kill; mm3 engine proves full-forward capture
   in-tree; SM util 41-50% during decode = the gap). Est +5-10% decode.
2. Compute-don't-copy prefill (route few-row RAM-tier experts to the CPU lane; PR #967 analog
   measured +35% @8k on a copy-bound rig; hooks exist, flow-level split does not).

## v1.1.63 merge — REVERTED (3-GPU decode regression found)

Upstream origin/main (v1.1.63, 74 commits) was merged into `glm3-3090x3` (e37d7f55),
benched speed-neutral on 4-GPU m15m (83.0 ± 1.3 vs 83.9 ± 0.9) and briefly adopted.
Reproduction of the Nov 7 record on the merged engine exposed a regression:
**exl3-ck0.json on 3 GPUs (the exact 69.1-record setup) reads 63.6 mean
(62.7/60.2/67.9), -8% vs the 69.1 record** — split identical (15/15/15), all knobs
echoed, prefill matching (438 @2k). Cause: upstream absorbed FETCH_WIDE differently
from our graft (knob still echoed but the graft's wide-fetch behavior is not
equivalent on the 3-GPU path where CPU-lane fetch batching matters most); 4-GPU
m15m is unaffected (the wide benefit is smaller there and the merge bench overlapped).
**Decision (user): merge reverted, upstream merges shelved.** `glm3-3090x3` reset to
c28109c6 (pre-merge + FIXED_MOVES), engine rebuilt, FETCH_WIDE=1 live again,
revert bench 82.4 mean (81.7/77.2/88.4, prefill 417/563) — in-band. Raw:
`bench-ck0-3gpu-repro.txt`, `bench-revert-run1.txt` (engine worktree).
Rule for future upgrades: upstream first merges into a throwaway branch AND the
record configs get a reproduction bench (ck0-3GPU is the canary — it caught this)
before the serving branch moves.

## Serving state at record time
m15m on 4x3090, 225 W, v1.1.63-merged glm3-3090x3 (e37d7f55), invocation 0a7980b5,
/v1/models healthy, ctx 1,572,864 advertised.
