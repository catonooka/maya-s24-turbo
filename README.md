# maya-s24-turbo

**Current headline (2026-11-08): GLM-5.3-Flash on 3× RTX 3090 + 247G DRAM — two tiers:
QUALITY EXL3-3.05bpw at 70.6 t/s decode / 1637 t/s fresh-100k prefill, SPEED Maya-S24 at
87.8 t/s decode (client code 94) / 1002 t/s @8k prefill. Per-card, above every 3090-class
row in the upstream speed table.** See `models/glm-5.3-flash/` and the History log below (newest first).

**GLM-5.3-Flash (Maya-S24 quant) on 2× RTX 3090: tuned to 59 t/s thinking-on at 262k context —
with a full measurement log, an agent-session where the model built its own benchmark toolkit,
and hard receipts for every lever accepted or rejected.**

Now also home to the **DeepSeek-V4.1-Flash-1017 campaign** ([`models/deepseek-v4.1-flash-1017/maya-s-gguf/`](models/deepseek-v4.1-flash-1017/maya-s-gguf/)):
the 748B MoE served on the same rig — 10.4 → 33-35 t/s decode, 144 → **783 t/s** cold prefill,
fully validated for quality and vision — and to the **EXL3-2.9 quality tier campaign**
([`models/deepseek-v4.1-flash-1017/exl3-2.9/`](models/deepseek-v4.1-flash-1017/exl3-2.9/)): the same 320B-class MoE at KL≈0.03 vs FP, 262k context,
decode 30.8-32.5 t/s warm / prefill 835 t/s @103k, a verified multi-GPU prompt-skip (+8% free),
LAN serving with four thinking tiers, and the two stream-timeout fixes that stop idle-timeout
kills on streaming clients (queue heartbeats + streamed tool arguments). See the History log below.

Newest (2026-11-26..28): the **4× RTX 3090 EXL3-2.9 UNCENSORED campaign on upstream v1.1.81**
([`models/deepseek-v4.1-flash-1017/exl3-2.9/v1181-4x3090-ab/`](models/deepseek-v4.1-flash-1017/exl3-2.9/v1181-4x3090-ab/)):
the same 320B-class MoE (dealignai pack) at **50-52 t/s decode** (prose 48.4 / code 50.1 / JSON 69.6 / table 84.3 normal;
51.6-101.3 greedy), **prefill 900-930 t/s @8.5K, 1,100-1,270 @32K-128K**, a **1M-token context in VRAM** with 3.76 GB of
parked conversations in RAM (~3.9M tokens) and 10 harness prefixes kept on disk (a 12K system prompt: 15.4 s cold ->
0.74 s after a restart). From a 38.5 t/s stock start: 33 knob rounds, then engine patches (lane deferral depth 2,
prefixes on disk), each accepted only on a control-candidate-control bench with parity + needle gates; every lever
measured and the rejected ones logged, including the host audit that showed the CPU lane is bound by the 2-CCD fabric
(~75 GB/s), not by the DRAM (verified at 3200 MT/s from the controller's register).

This is a **tuning + verification record** on top of [mw00/project-maya](https://github.com/mw00/project-maya),
the engine that makes running GLM-5.3-Flash on consumer GPUs possible at all.
All credit for the engine, the Maya-S24 quant, the MTP drafting, KV streaming, and the
CPU/PCIe expert lanes belongs to its author (**@mw00**) and contributors — see [Credits](#credits).

**Hermes Agent** ([Nous Research](https://hermes-agent.nousresearch.com)) is the main harness for the
research and code in this repo — campaigns, patches, benches, and validation runs are all driven
through it, with human review at every gate.

## The result (2026-10-13/14)

| metric | stock v1.1.5 (this rig) | + this repo's tuning | repo README reference¹ |
|---|---|---|---|
| decode, official bench (greedy, thinking-off) | 49.2 t/s @ 262k | **52.2 t/s** @ 262k | 53.0 t/s @ 131k |
| decode, production (thinking-on, t=0.6) | ~41.9 (v1.0.24 stack) | **57–59 t/s** | — |
| prefill 8k | 1009 t/s | **1014 t/s** | 885 t/s |
| context served | 262k | **262k** (131k↔262k benches a tie) | 131k |
| functional battery | — | **8/8** (tools incl. GLM native dialect, SSE, 17k needle, greedy, vision) | — |
| thinking-level suite | — | **10/10** (off/low/high/max × OpenAI+Anthropic, streaming, determinism) | — |

¹ `@briepala`'s 2×3090 report ([project-maya #135](https://github.com/mw00/project-maya/issues/135), v1.1.2) —
the closest published same-class hardware. Their 53.0 vs our 52.2 on the official bench is inside the
±4–5% run-to-run noise band, at double the context window. Their run was stock settings; ours adds the
tuning stack below and vision enabled.

## Hardware

2× RTX 3090 24 GB (No Nvlink, 300 W cap) · Threadripper PRO 3955WX · 247 GB DDR4 · NVMe.
Everything here should reproduce on any 2×24 GB + ~128 GB RAM box.

## The tuning stack

Launcher (`tuning/run-maya-s24-tuned.sh`) + config (`tuning/config-snapshot.json`):

```bash
export STRATA_GLM_RAM_RESIDENT=1    # pin every non-VRAM expert in RAM — disk reads drop to 0.00/tok
export STRATA_GLM_PROMOTE_MIN=6     # stop VRAM slot churn on one-off experts
export STRATA_GLM_KV_INT8=1         # 544 B/token/layer latent cache (vs 1024)
export STRATA_GLM_MTP_KEEP=2        # draft keeps its 2 best-scored missing experts
export STRATA_GLM_SPEC_SAMPLE=1     # exact-distribution speculative sampling
export STRATA_GLM_SPEC_CANCEL=1     # cancel a wrong draft's pass early
# config "env": STRATA_GLM_PCIE_SHARE=0.25  (from ./maya.sh --calibrate; engine default 0.60 → 43.4
#                                          t/s stock, 0.25 → 48.8 on this rig)
# config "args": --kv-streaming on --expert-profile <repo>/data/expert-profile-glm.bin
```

Two operational rules that matter as much as the flags:

1. **Serve from the system slice** (`sudo systemd-run --uid=1000 --gid=1000 --unit=maya ...`).
   A pinned-RAM engine load from a user-slice terminal is killed by `systemd-oomd`
   (memory-pressure kill at 50%) — silent, empty logs, looks like a crash.
2. **Re-diff the config after touching `./maya.sh --setup`/`--calibrate`** — setup rewrites
   `--max-context` (to 32768) and `host` (to localhost-only) on every run.

Full lever-by-lever history with measurements: [`tuning/CURRENT-SETTINGS.md`](tuning/CURRENT-SETTINGS.md).

## Measured and rejected (negative results, so nobody re-tests them blind)

| lever | result | why |
|---|---|---|
| DFlash2 drafter | 29.1 vs 47.3 t/s (MTP) | verify passes multiply CPU-expert work on an offload-bound rig; the repo's own `--calibrate` measured and auto-rejected it |
| `--parallel 2/4` | C1 59→33 t/s; C4 aggregate 44 < serial 59 | conversation-parallel reorganization of the 2-GPU layer-split forfeits MTP draft overlap; concurrency pays on single-GPU rigs only |
| 131k vs 262k context | tie | kv-streaming + INT8 KV made context ~free here |
| manual CPU-lane threads, power-cap raises, PROMOTE_FILL | neutral or worse | auto-calibration already at parity; decode is expert-fetch-bound, not power-bound |

## benchkit — the model benchmarked itself

In a 6-stage agent session (driver: `agent-session/longtask_driver.py`, ~35.6k tokens of context
exercised at the full 262k window), the served GLM-5.3-Flash **wrote its own benchmark and health
toolkit** — spec → bench → functional battery → log-tailing monitor → HTML report → CLI — with
validator gates between stages and a self-repair turn (it fixed its own monitor crash from raw
error text in one shot). Every stage passed; a human reviewed and fixed the driver-side bugs
(session-history duplication, cwd, monitor backfill between engine stat emissions).

```bash
python3 -m benchkit quick                     # 1 probe, C1
python3 -m benchkit full --bench-out r.json --functest-out f.json
python3 -m benchkit monitor --duration 60 --interval 5 --out mon.jsonl
python3 -m benchkit thinking_test             # 10-check thinking-level suite
```

Its own measured verdict: 58.78 t/s single-stream (vs 59.2 human-bench baseline), 8/8 functional,
per-stream collapse under concurrency — independently re-derived from its own data.

## Repository layout

```
models/                          one folder per MODEL, one subfolder per QUANT (convention)
  glm-5.3-flash/
    exl3-3.05bpw/                QUALITY tier (3x3090): serving exl3-ck0.json + full knob ladder + run-exl3.sh + NOTES.md
    maya-s24/                    SPEED tier (3x3090): serving s24-dflash-p32k.json + ladder + run-s24.sh + NOTES.md
    maya-s-v2-iq2_xxs/            old 2-GPU quant config (archived)
    maya-xs-iq1_s/               REJECTED (U-curve law) — NOTES.md only
    2x3090-era/                  original 2-card campaign archive (v1.0.x-v1.1.20, mixed quants)
    reports/                     campaign reports + research (newest: exl3-prefill-ttft-REPORT.md)
  deepseek-v4.1-flash-1017/
    maya-s-gguf/                 earlier DSV41 campaign (748B, S24-class quant)
    exl3-2.9/                    DSV41 EXL3-2.9 campaign: research→apply ladder, receipts, quality gates,
                                 LAN tutorial, rig writeups, stream-timeout patches + fix docs
    exl3-2.9/v1181-4x3090-ab/   4x3090 v1.1.81 campaign (2026-11-26..28): PLAN.md + RESULTS.md (every lever, dated),
                                 results.jsonl (120 bench rows), campaign logs, engine patches (served pf 708de1b2 +
                                 the not-merged eg-ahead), tools/ (bench gates, layout tests, DRAM/fabric audit),
                                 config/ (the served 1M x 1 json), bench.py + mkconfig.py + the systemd unit
tuning/           lever history, launcher, config snapshot, official bench logs
benchkit/         self-benchmark toolkit (model-authored, human-reviewed)
results/          full_results.json, functest 8/8, monitor samples, HTML report
agent-session/    PLAN.md, the agent driver, session/stage logs
p2p-campaign/     PCIe BAR1 P2P driver work
```

Live engine tree: `~/maya-glm3` (worktree, branch `glm3-3090x3` = upstream v1.1.56
+ FETCH_WIDE `efe38c3c` + STRATA_SPEC_DEFAULT `6eed2be3`). Configs here are the
canonical copies; the worktree mirrors them.

## History log

### 2026-11-26..28 — DeepSeek-V4.1-Flash-1017 EXL3-2.9 UNCENSORED on 4× RTX 3090 (upstream v1.1.81): 38.5 → 50-52 t/s decode, 1M × 1 layout

Record: [`v1181-4x3090-ab/PLAN.md`](models/deepseek-v4.1-flash-1017/exl3-2.9/v1181-4x3090-ab/PLAN.md) (rules + ledger, one row a step)
and [`RESULTS.md`](models/deepseek-v4.1-flash-1017/exl3-2.9/v1181-4x3090-ab/RESULTS.md) (dated sections, numbers, log lines to look for).
Pack: dealignai `DeepSeek-V4.1-Flash-1017-EXL3-2.9bpw-UNCENSORED` (147 GB of routed experts, 43 layers x 384 experts, k=6).
Engine: a worktree of upstream rel-1181 (v1.1.81); the served build is `perf/prefix-files` 708de1b2
(= v1.1.81 + 3 commits, `patches/engine-v1.1.81-to-pf-708de1b2-served.patch`). Protocol: fresh boot, warm-up, 3 decode
prompts + one cold 8.5K prompt (bench.py); a code step is accepted only when it beats BOTH control pairs by >= 3% with
no prompt regressing > 3%, and passes parity (flag on vs off of the same build, deterministic), the needle and the unit
tests; a config term is judged on 2 boots each, inside one block (boot-to-boot spread 48.4-52.5 on one profile).

- **11-26 - the knob ladder (33 rounds, [results.jsonl](models/deepseek-v4.1-flash-1017/exl3-2.9/v1181-4x3090-ab/results.jsonl)).**
  Baseline: the old fork engine 39.33, v1.1.81 stock 38.47 t/s. The DSpark tuning is the whole win: `MAYA_DS4_DSPARK_CUM`
  0.15 -> 0.5 (curve: 0.25 61% kept / 43.7, 0.5 80% / 46.8, 0.8 85% / 40.7, 1.0 42% / 33.9) + `DS4_DSPARK_SAMPLE=1` +
  `--dspark-conf 0.35` -> 44.8-46.8, drafts kept 49 -> 75-80%. Layout `DS4_SPLIT=17,20,3@0` (balanced n@g per pair;
  starving the riser pair: 37 / 31 t/s), `DS4_YOCO_FLOW=1`, `MAYA_DS4_AR2_DECODE=1` -> **44.5 t/s served**, prefill 900.
  No / negative: `DS4_CHUNK_AUTO` (-25% prefill), `--prefill-chunk 16384` (-2.6 decode), `--tp 1` (38.5), AR_P2P, drafter on
  group 1, `DS4_CACHE_THREADS` 8/16, `AR2_DECODE=2`, a 350 W cap (+0.7%, kept 225 W). v1.1.83 fetched later, not adopted.
- **11-27 - decode anatomy and the CPU lane** (PLAN phases 1-4; the live round: ~67 ms, ~3 tokens; the lane's cost is the
  lead stream waiting, not host stalls - `tools/gapcov.py` before any "host stall" claim). **P1d `MAYA_DS4_DEFER_LANE=1`**
  (a window's MoE layer runs without the lane's part on the critical path) 44.5 -> **49.8**, accepted; **depth 2**
  (`perf/defer-depth` 9bbcf062) -> **53.1 on the control pair**, accepted and served; depth 3 = noise, rolled back.
  Closed: P3b-i/iii, P2a, P4 (`--tp 4`: slower, banned), P2b, P1b, P1c, perf/win-pipe, perf/win32 (32-row prefill windows
  blocked by the vendored EXL3 GEMV's 16-row limit), D1 DSpark drafter overlay (-2.4%), K5 dense overlay (+1-2.8%, under
  the bar, twice), drafter confidence sweep (flat), reserve slot (no gain), `MAYA_DS4_DRAFT_COST` (no change).
  Engram: disk-latency bound (a cold row ~200 us on NVMe), knobs dead; the 203 GB table cannot be RAM-locked.
  Decode matrix ([tools/decode_matrix.py](models/deepseek-v4.1-flash-1017/exl3-2.9/v1181-4x3090-ab/tools/decode_matrix.py), prose / code / JSON / table,
  normal + greedy) and the long-prefill figures (32K-128K: 1,100-1,270 t/s) added to the protocol.
- **11-27 - context tiers.** 1M VRAM / RAM-parked conversations / 10 harness prefixes (upstream's slots + prefixes):
  1M x 2 served; the concurrency sweep (C1-C8) -> 6 x 500K served (50.6 / 915); corrected to the user's layout next day.
- **11-28 - Phase A/B and the 1M x 1 layout.** A1 K5 at 6 x 500K (not accepted, 2nd), A2 `DRAFT_COST` (no change);
  B1a Engram issue-ahead (`perf/eg-ahead` de30bebb, `patches/engine-eg-ahead-de30bebb-not-merged.patch`): +0.0%, no gain;
  B1b per-draft issue-ahead impossible (the block drafter has one sync). **B2 prefixes on disk
  (`perf/prefix-files` 708de1b2): the kept shared starts survive a restart - a 12K harness prefix 15.43 s cold -> 0.74 s
  first request after a restart, SERVED 03:47.** **L1 the 1M x 1 layout SERVED 08:25:** `--max-context 1048576 --parallel 1`
  (one conversation, 1M in VRAM: experts 1,878 / 2,451 a GPU, caches 0.88 / 0.54 GB) + `SLOT_RAM_GB=3.5` (3.76 GB parked,
  ~3.9M tokens, LRU to the slots folder) + 10 prefixes; bench 51.6 / 932 and 50.3 / 902; matrix (4 samples) prose 48.4 / 51.6,
  code 50.1 / 63.1, JSON 69.6 / 94.9, table 84.3 / 101.3 (peak 107.4); needle 286K HIT at 1,086 t/s; a 58K conversation
  back from RAM in 0.38 s. L2 expert profile from content corpora (`--profile-run`, 4 corpora mixed): -2 to -8%, REJECTED
  (a request touches ~200 experts a layer, VRAM holds 94-123: the lane share is structural). L3 `DS4_RECENT=48`: fewer
  first-contact misses but a wash on normal and -8.5% on greedy tables, NOT ACCEPTED.
- **11-28 - the host audit.** `MAYA_DS4_EXL3_LEND=1` (the prompt path borrows the recent slots for its chunk buffers):
  +14% / +11% experts in VRAM, decode +3-8% on structured content, but every prompt pays it back (8.5K: 907-931 -> 728 tok/s,
  -20%); REJECTED for chat/agent use. DRAM: ~70 GB/s read with 16 threads; the memory controller's ratio register
  (`tools/dram/smnread.py`, SMN 0x50200 + channel << 20) says **3200 MT/s on all 8 channels** - the memory is fine; the
  ceiling is the 2-CCD chip (one CCD's link to the I/O die tops at 39.6 GB/s with 4 or 8 threads, both: 75.5), so no BIOS
  setting changes it and the "2x DRAM" estimate was withdrawn. Pointer chase 106 ns. The engine's threads are unpinned and
  the scheduler already spreads them over both CCDs (all 16 cores at 100% in a decode).
- **Served (maya-ds4.service :8080, `config/dsv41-uncens-4x3090.json`):** `R1` env (`DS4_CACHE_THREADS=4`,
  `MAYA_DS4_Q8_BATCH=1`, `DS4_SLOT_KEEP=1`, `DS4_ENGRAM_CACHE_MB=16384`, `DS4_REQUIRE_ALL_RAM=1`, `DS4_DSPARK_SAMPLE=1`) +
  `MAYA_DS4_DSPARK_CUM=0.5 DS4_YOCO_FLOW=1 MAYA_DS4_AR2_DECODE=1 DS4_SPLIT=17,20,3@0 MAYA_DS4_DEFER_LANE=2
  MAYA_DS4_SLOT_CAP=32 MAYA_DS4_SLOT_RAM_GB=3.5 MAYA_DS4_SLOT_GB=64 MAYA_DS4_PREFIX_KEEP=10 MAYA_DS4_PREFIX_GB=4`; args
  `--tp 2 --dspark on --dspark-conf 0.35 --prefill-chunk 8192 --threads on --mmap-experts off --max-context 1048576
  --parallel 1`; 4x3090 at 225 W; 50-52 t/s prose, 10-25 W idle.
- **Left:** the boot warm-up drop-in (`tools/warmup.sh`, written, not installed - needs the owner's yes); a drafter refit on
  this model's own outputs (days); prefill first-chunk pipelining; Engram in RAM (203 GB, no room).

### 2026-11-14 — GLM-5.3-Flash 4×3090 upgrade + careful bench (EXL3 tier)

- **Follow-up:** the v1.1.63 merge was REVERTED after reproduction testing caught a
  3-GPU decode regression (ck0-3GPU: 63.6 vs the 69.1 record, -8%; 4-GPU serving
  unaffected). `glm3-3090x3` reset to the pre-merge fork (c28109c6), engine rebuilt,
  revert bench 82.4 in-band. Rule added: upstream merges need a throwaway branch +
  record-config reproduction bench (ck0-3GPU is the canary) before adoption.

- Serving config `exl3-ck0-m15m.json` moved to **4× RTX 3090** (gpu [0,1,2,3], layer-split auto):
  official bench **83.9 ± 0.9** mean over 3 consecutive runs (code 83.5 / prose-expo 77.2 /
  HTML 88.6), prefill 415 @2k / 562 @8k. Same-config 3-GPU measured 49.7 the same day —
  the 4th card is what pays for the 1.5M pool (3-card cpu lane was 39% of the wall).
- Power sweep 225→300 W (ck0-4GPU): decode knee at **260 W** (86.0 mean, plateau above),
  prefill climbs linearly to 300 (728 @8k). 225 W stays the standing cap by decision;
  300 W + clock lock pair-bench: 88.9 mean. Clock locks stick at idle at 300 W (60-73 W/card).
- Long-context gate: 125k-token prefill **1644 tok/s**, KV streaming 99.92% VRAM hits,
  turn-2 at depth 1.26 s; warm add-on decode 47-53 t/s at 7.5k depth; expert-tier placement
  self-warms within one turn (19 → 4 RAM fetches/tok).
- Acceptance forensics: DFlash2 ~53%/draft flat across positions, Q6_K drafter flat,
  draft-depth economics break-even, MTP NextN 63.5-88.7% acceptance but 1-deep and slower;
  round anatomy = 4.8 ms drafts + 26-29 ms verify window through 4 parts (the wall).
- 8 env knobs A/B'd flat (Tier-1 surface exhausted); MAYA_GLM_FIXED_MOVES ported from
  upstream e0ee1293 and committed on glm3-3090x3 (c28109c6); the four v1.1.63 speed
  commits are link-mode gated (dead on layer-split); upstream 2-blocks/SM GEMV already
  shipped in maya's own kernels.
- Remaining levers: window-wide CUDA graphs per part (+5-10% decode est), compute-don't-copy
  prefill (+35% @8k analog). Report: `models/glm-5.3-flash/reports/4gpu-bench-1114.md`
  (+ `4gpu-blockers-1114.md`, `4gpu-research-1114.md`), raw benches under
  `models/glm-5.3-flash/benches/4gpu-1114/`.

### 2026-11-08 — GLM-5.3-Flash prefill/TTFT/long-context campaign (3x3090, EXL3 tier)

- **Evening additions:** vision enabled (mmproj + on-demand encoder — gate now 8/8); all 7
  thinking levels verified at parity with the official z.ai API (enabled/low/high/max identical);
  serving config moved to `exl3-ck0-m15m.json`: 1.5M context pool (256k KV window in VRAM +
  latent cache pinned in DRAM), conversations capped at 256k (`STRATA_CONV_MAX`, local patch,
  0.2s rejection), old conversations' KV offloaded to RAM slots (`/dev/shm` tmpfs, 0.1s saves).
  TTFT root-caused from engine instrumentation: prefill wall = expert-copy lane over PCIe
  (97% of chunk wall, 24 GB/s saturated, compute fully hidden) — the lever is VRAM/bytes ratio
  and prefix reuse, not config. Upstream: PR #912 (spec-default + SERVER_ENV registration —
  config env reaches the engine only) and issue #913 (speed report + CKPT_EVERY + slot-tax).

- **CKPT_EVERY=0 found and promoted**: fresh 100k reads 960 → **1637 t/s** (+70%,
  63s wall). Only the periodic prompt cuts die; system-prompt + last-turn snapshots
  survive, so conversation restore barely degrades. New serving config
  `models/glm-5.3-flash/exl3-3.05bpw/exl3-ck0.json`.
- **Slot-tax law measured**: a 2nd concurrent long-context read on a warm engine
  runs 2.1-2.6× slower regardless of config — fresh-boot probe1 is the only valid
  A/B arm. This exposed a fake-boot trap (sibling units hold :8080; the launcher
  now glob-stops all `glm3-*` units and we verify the invocation id).
- Community cross-check (per card): nobody on 3090-class beats us — EXL3 23.5/card
  vs #414's 14.7; S24 29.3/card vs #349's 25.2. Small-chunk prefill wins (#414
  `--prefill 1024`, #89 chunk 2048) tested and rejected: they're NVMe/mmap regimes;
  we're RAM_RESIDENT, chunks only lose pipeline depth (1024 = 459/690 vs p32k 454/734).
- PREFILL_CALC, KV_RESIDENT 65536, adapt 2/192, Q6_K drafter, CPU_SHARED=0: all flat
  or worse — closed with receipts.
- Repo restructured: `models/<model>/<quant>/` convention (this commit), engine
  patch committed on the fork (`6eed2be3`).

### 2026-11-07 — GLM-5.3-Flash on 3x RTX 3090: two tiers built from scratch

- Rig: 3× 3090 (slots 1/5/7) + 247G DRAM, 250W/GPU boot-durable cap, engine worktree
  on upstream v1.1.56 + FETCH_WIDE port (`efe38c3c`).
- **QUALITY tier EXL3-3.05bpw**: 48.5 → 53.6 (DFlash2) → 69.1 t/s (+30%) via
  `MAYA_GLM_DEFER_CPU=2` (overlap CPU-lane experts with next-layer attention; never
  stack TRUNK_KEEP_MAP on it). Gate 7/8.
- **SPEED tier Maya-S24**: MTP 80.6 → DFlash2 85.6 → **87.8 t/s** with
  `--prefill 32768`. Client spec=8: code 94 / prose 77. Prefill 1002 @8k, ~926 @100k.
- **Quant U-curve law measured**: EXL3 125G=53 → S24 89G=87.8 (knee) → XS 73G=50.0.
  Below ~2.3bpw on sm86, dequant compute eats byte savings.
- spec=8 made server-default (STRATA_SPEC_DEFAULT, env-gated server.py patch).
- 100 t/s verdict: on 3 cards EXL3 is a bytes/token wall; remaining prose gap =
  DFlash2 draft acceptance (creative ~46 t/s), not memory/CPU/kernels.
- llamAmpere + Strata + TensorFold mined; disk-guard.sh born (150G floor, ~/cores trap).

### 2026-10-26 (II) — Successful distill from Maya repo

Our fixes went upstream, and upstream's came back — the loop closed cleanly:

- **Up absorbed ours**: v1.1.28 ships our queue-heartbeats and DSML tool-arg streaming fixes (theirs cite #403). Our standalone commits for both were dropped in the rebase as redundant; repo patches + FIX docs remain for the record. Verified their version passes our socket-level probe (`probe_stream_gap.py`: max silent gap 367.6 s → **8.8 s** = think time only, 4,775 incremental arg-delta reads on a 21k-char `write`).
- **We absorbed theirs**: v1.1.28's conversation slots, 512K/1M contexts, tensor-core prompt attention (prefill **947 t/s @25k**), plus two upstream bugs we found and fixed on the way (#363 thinking-budget clamp; see the entry below).
- Engine = `v1.1.28 + 6 commits` (branch `recall-tensorfold`), all catonooka; everything gated before swap (quality 7/7 at small max_tokens, recall PASS, 14/14 unit). Live on `:8080`.

### 2026-10-26 — Upstream v1.1.28 looted: slots, 512K ctx, prefill 947 t/s; 2 upstream bugs fixed

Rebased our Recall work onto project-maya **v1.1.28** (from base 0128fb3e ≈ v1.1.20; upstream had absorbed our queue-heartbeat and DSML-streaming fixes, so only Recall carries). Took: conversation slots across restarts, 512K/1M contexts, tensor-core prompt attention (+14–28% prefill: **947.6 t/s @25k**, was 737–835). Fixed upstream **#363 thinking-budget clamp** (any max_tokens ≤ 1024 got a 1-token think budget → chain-math 362→323; now a small request reserves a quarter of its own tokens). Fixed our Recall record loader (a damaged record tail sized a 4.6 TB allocation and aborted the engine at boot; lengths now capped + regression test, 14/14). #476's one-GPU 2× decode path doesn't apply to our 2-GPU layer-split (flags `DS4_STREAM_WIN/DS4_LAND/DS4_STREAM_ZC` noted for a single-GPU bench later). Gates: quality 7/7 at small max_tokens, recall PASS, decode 21.2–23.5 t/s warm. Details: `FIX-v1128-upgrade.md`; patch regenerated vs v1.1.28.

### 2026-10-25 (II) — TensorFold research applied: Recall record drafter (+40% on repeats), TCP_NODELAY, indexer-skip

A full research pass over [ashhart/TensorFold](https://github.com/ashhart/TensorFold) (MIT) — docs,
kernels, changelog — cross-checked against our engine's source before ranking. Three applies landed
([FIX doc](models/deepseek-v4.1-flash-1017/exl3-2.9/deepseek-campaign-1024/FIX-tensorfold-recall.md),
[patch](models/deepseek-v4.1-flash-1017/exl3-2.9/deepseek-campaign-1024/patches/tensorfold-recall.patch)):

- **Recall** — TensorFold's `--recall` on our unused `SuffixDrafter`: a persistent token-id record
  across requests and restarts proposes earlier continuations before the DSpark drafter; every copied
  token is target-verified, so replies are byte-identical by construction. Their offer policy ported
  (match-length land-rate buckets, expected-tokens vs DSpark rate, cooldown + probe decay, dedup).
  Measured live: repeat prompts **+40% (21.3→12.7 s)**, code probe **26.1 t/s vs 22.0 baseline**,
  byte-identical answers 5/5, quality gate 7/7 unchanged
- **TCP_NODELAY** on the serve socket (their #929) — streamed chunks leave immediately
- **QSA indexer scoring skip** below the dense boundary (their #1054) — micro-win on this pack
  (`index_topk 512`), real on the GLM tier and prefill's early chunks; bit-identical (identity
  selections never read the scores)

Rejected with evidence (in the FIX doc): split-K down-proj (our grid isn't idle-bound), grouped
experts + cancelled-prefill retention (already owned), FP8 prompts (their own KL tables), NVFP4 /
speed-up mode / RoCE (wrong hardware).

### 2026-10-25 — DSML tool-arg streaming: the second idle-timeout fix

The queue-heartbeats fix (below) stopped queue-wait timeouts, but long turns still
died at `pi-ai stream idle timeout after 300000ms` whenever the model wrote a
**large tool call**. Root cause: the DSML rewriter buffered the entire parameter
value until its closing tag — a 12k-token `write` was byte-silent for ~6 minutes
(max silent gap **367.6 s** measured on the wire; engine healthy at 33 t/s
throughout, all 9 cancelled generations in the log died mid tool-call, exactly
~300 s after their last streamed byte).

Fix ([`FIX-dsml-tool-args-stream.md`](models/deepseek-v4.1-flash-1017/exl3-2.9/deepseek-campaign-1024/FIX-dsml-tool-args-stream.md),
[`patches/dsml-tool-args-stream.patch`](models/deepseek-v4.1-flash-1017/exl3-2.9/deepseek-campaign-1024/patches/)):
string-parameter values now stream as the model writes them (JSON-escaped body
out incrementally, only a possible closer-prefix held back; new verbatim `stre`
scanner state via `<arg_stre>`; raw values stay whole). Closing-tag semantics
verified identical to DeepSeek's reference decoder. After: max silent gap
**11.3 s** (= the prefill), 12,269 argument deltas, args intact (51,830 chars),
throughput unchanged. Also fixes the queue-heartbeats counter leak
(`test_server.GoneClients`, failing since that patch). 71/71 parser/DSML tests
green incl. 3 new **timing** tests — the old suite only checked the sum of
deltas, which is why a fully-buffered implementation passed it.

### 2026-10-24/25 — DSV41 EXL3-2.9 (320B, 262k ctx): research→apply campaign + serving hardening

The quality tier moves to EXL3-2.9bpw (KL≈0.03 vs FP). Full campaign in
[`models/deepseek-v4.1-flash-1017/exl3-2.9/deepseek-campaign-1024/`](models/deepseek-v4.1-flash-1017/exl3-2.9/deepseek-campaign-1024/) — DeepSeek-paper/kernel
research (DeepGEMM, inference overview, DeepEP) distilled into an apply ladder, one lever per boot,
every step measured and quality-gated.

- **Decode restored 21 → 30.8-32.5 t/s warm** (26-29 fresh) — RCA of a 33-35 "regression": three
  stacked causes (STREAM unpin −3-4, tp2 shape −4-6, cache-hot bench method −4-5); production
  shape = pr344 binary + tp1 + old env pins (STREAM=0, PROMPT_SKIP=2) + Q8_BATCH + SLOT_KEEP
- **Ladder verdicts**: v1.1.25 binary tie · Q8_BATCH free · SLOT_KEEP free (conversations survive
  restarts) · lane-SMT REJECTED (21.6→13.5) · chunk 16k REJECTED · DSPARK_CUM 0.3 REJECTED
  (draft acceptance 5/5→1/2) · DS4_AHEAD tie (all-RAM)
- **Multi-GPU prompt-skip verified active** (+8% prefill @103k, answers bit-exact in mode 1):
  docs said "one GPU only" — source showed the multi-GPU path exists; our pack's Engram layers
  sit before the cut, so skip engages on the tp1 split with no patch at all
- **TP flip workflow**: `flip-tp.sh` — tp2 prefill shape (1149 t/s @100k) ↔ tp1 decode shape,
  one command, conversations survive (SLOT_KEEP)
- **Queue-heartbeats fix** ([`FIX-queue-heartbeats.md`](models/deepseek-v4.1-flash-1017/exl3-2.9/deepseek-campaign-1024/FIX-queue-heartbeats.md)):
  queued requests were byte-silent → pi-ai clients died at streamIdleTimeoutMs 300000;
  now 50 ms keep-alives (2104 over a 105 s queue wait measured), both OpenAI + Anthropic dialects
- **LAN serving**: 0.0.0.0 + OpenAI/Anthropic dialects + vision, four Hermes thinking tiers
  (`dsv41`/`-high`/`-low`/`-fast`), `reasoning_effort` none/low/high/max or 1-100 budget
  ([tutorial](models/deepseek-v4.1-flash-1017/exl3-2.9/deepseek-campaign-1024/DSV41-LAN-TUTORIAL.md))
- **Profile (DS4_PROF)**: 124.85 ms/token = attention 19.6 + CPU-lane wait 44.9 + down+post 49.3
  → next decode jump is engine work (CPU-lane wait), not config
- **Quality gates 4/4 and 7/7** (17×19, greedy, needle BANANA-7741 @30k across the skip band, ASCII);
  thinking-prose nondeterminism traced to DSpark drafting + CPU lane (final answers stable, gate
  re-verified) — plus one gate bug caught (expected chain-math value was wrong, model was right)
- **Rig part-selection writeups** for the campaign's hardware choices (boring parts carry the
  result: 8-channel RAM = the RAM tier, 128 PCIe lanes = the fetch path)

### 2026-10-20/21 — DeepSeek-V4.1-Flash-1017: 10.4 → 33-35 t/s decode, 144 → 783 t/s prefill

The same rig serves the 748B-parameter MoE (40×384 experts, Engram tables) from local files
only — no downloads. Full campaign in [`models/deepseek-v4.1-flash-1017/maya-s-gguf/`](models/deepseek-v4.1-flash-1017/maya-s-gguf/).

- **vLLM custom stack 10.4 t/s** → **maya-ds4 engine 17.5** — tiered experts (VRAM hot set /
  CPU lane / bulk chunk DMA) beat per-token PCIe streaming; every ported vLLM idea measured
  flat or negative across 8 experiments (route bias ×5, tiers, EC profile, chunks, DMA)
- **17.5 → 33-35** — tp1 layer-split (whole experts per card, both cards packed) + DSpark MTP;
  `--threads on` unlocks chunked prefill on the split: 144 → 518 t/s
- **518 → 783 t/s prefill @25K** — PR#344 build (multi-GPU prompt skip, all-reduce off SMs)
  with tp2 + chunk 8192 + `DSPARK_CUM/STREAM=0/CACHE_THREADS=4`
- **Validated**: 9/9 functional (JSON, tools, 8K needle, multi-turn) · 5/5 vision · 10/10 QA ·
  21.8K-doc both needles · OpenAI + Anthropic APIs
- Honest blockers: decode 50 t/s needs a smaller quant (S24-class download) or an EXL3
  stream-lane patch; the 44-53 t/s community rows are GLM, not DeepSeek

### 2026-10-18 — v1.1.15 three-quant ladder: EXL3-3.05 crosses 50 t/s

All three GLM quants tuned on one rig at 262K context ([`v1.1.15-ladder/`](v1.1.15-ladder/)):
**S24 63.6** (70.3 stat, 1258 t/s prefill) · **2bpw 55.2** · **EXL3-3.05 50.0** (52.7 stat).
New lever everywhere: `STRATA_GLM_MISS_SKIP_W` (upstream #228; knees 0.14 S24/EXL3, 0.12 2bpw,
+9-13%), swept per-request with no restart. FETCH_WIDE kernel kept from the EXL3 era.
Validation per quant: functest 8/8; EXL3 arithmetic A/B byte-identical between tiers.

### 2026-10-15 — EXL3-3.05bpw era: 29.2 → 44 t/s decode, 1016 t/s prefill (2×3090)

The quality tier moves to EXL3-3.05bpw (KL 0.068 vs FP; ~3× closer than S24's 2.3bpw class).
Full campaign in [`exl3/`](exl3/): trace, patches, and every lever measured.

- **29.2 → 31.7** — our engine patches: deep prefetch (`PREFETCH_N=8 @fetch/rank4/blocks8`) + wide-fetch
  kernel (32 B loads, expert-parallel grid; `FETCH_WIDE=1`)
- **31.7 → 35.9** — upstream [#194](https://github.com/mw00/project-maya/pull/194): the EXL3 CPU lane's
  AVX2+FMA tier (Zen 2 ran scalar before — 7.05 → 0.51 ms/expert). CPU now computes ~24 experts/token
  overlapped with PCIe fetches
- **35.9 → 36.4** — upstream [#188](https://github.com/mw00/project-maya/pull/188) merged on top
  (split-K CPU experts, prompt CPU share; needed an AVX2 graft — its rows path was AVX-512-only)
- **36.4 → 37.3** — `SPEC_CANCEL=1` (abort the head GPU's doomed pass on a wrong draft) +
  `SPLIT=22` (rebalanced layer split; the auto-search misprices the post-lane balance)
- **37.3 → 43-45 t/s** — `TRUNK_KEEP=6` speed tier: route ranks 7-8 of RAM-tier experts skipped.
  **Not lossless** (KL ~0.02 class) but gate-verified at parity: functest 8/8 ×4, thinking 9/10
  (T3 trait pre-dates it), arithmetic probe suite byte-identical to baseline, and the one miss
  (chain-math) reproduces identically with TK off — A/B-proven pre-existing, not a regression
- **Prefill**: 822 t/s @8K → 908 @20K → **1016 @33K** → 995 @65K (auto/8192 chunks; 32K chunks
  measured worse on 2×3090)
- Sustained check: 5 runs 43.0-44.8 MEAN, no drift; expert pools 98.5% full, zero disk reads
- Bottleneck trace + rejected levers: [`exl3/SETTINGS-EXL3.md`](exl3/SETTINGS-EXL3.md) and
  [`exl3/CURRENT-FINDINGS.md`](exl3/CURRENT-FINDINGS.md); research base for the next jump
  (multi-draft verify windows, AcceptMoE-class pruning): [`exl3/`](exl3/)

### 2026-10-13/14 — Maya-S24 era: 49.2 → 59 t/s @ 262k

The original campaign (table above): env stack + calibration + benchkit, 52.2 greedy / 59
thinking-on, functest 8/8, thinking 10/10. S24 stays on disk as the speed rollback tier.

## Credits

- **[mw00/project-maya](https://github.com/mw00/project-maya)** — the entire engine: Strata-style
  tiered expert serving, the Maya-S24 quant of GLM-5.3-Flash, MTP-block speculative drafting,
  KV streaming, CPU/PCIe expert lanes, the speed calibration, and the benchmark used for the
  official numbers here. The 41.9→49.2 t/s jump in this record is simply *upgrading to their
  v1.1.x work*; this repo's contribution is the ~+6% tuned stack on top and the verification suites.
- **@briepala** — the 2×3090 speed report ([issue #135](https://github.com/mw00/project-maya/issues/135))
  used as the reference row, and the reminder that clean engine-line receipts make reports reproducible.
- **zai-org** — [GLM-5.3-Flash](https://huggingface.co/zai-org/GLM-5.3-Flash) (MIT).
- Contributions referenced during tuning: **@needmorevram** (KV streaming, CPU expert sharing),
  **@sociolog** (speculative sampling/cancel), the project-maya contributor community.

Engine: MIT (project-maya). This repo's scripts and notes: MIT. No model weights are included.

## Honest ceiling note

On 2×3090 + S24, decode is bounded by resident-expert count, not config: ~59 t/s thinking-on is
the measured ceiling of this quant on this hardware. 80 t/s needs more VRAM, an AVX-512 CPU,
or a faster upstream quant — not more flags. Watch project-maya's releases; the engine ships fast.

## 2026-11-07 evening: 100 t/s push
- Wall analysis: EXL3-3.05 (125G pack) on 3x24G VRAM = bytes wall; 100 t/s club on 3090s runs S24-class quants (#349: 4x3090 S24+MTP 100.8; #414: 8x3090 EXL3-4.05 117).
- spec tune sweep (per-request): spec=8 knee, prose +20%, code flat; 16/nmin backfire.
- S24 downloaded/imported/packed (v1.1.56 packer, vision files included), tuned 3gpu configs s24-mtp-3gpu.json / s24-dflash-3gpu.json.
- Launcher run-s24.sh: sudo systemd-run (polkit blocks user systemd-run now), absolute paths + WorkingDirectory (transient units start at /).
- S24+MTP first window stat: decode 12.96 ms/tok = 77.2 t/s, MTP acceptance 82-83%.
