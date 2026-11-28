# maya v1.1.81 (upstream) maya-ds4 on 4x RTX 3090 — dealignai DeepSeek-V4.1-Flash-1017 EXL3 2.9bpw UNCENSORED

A/B campaign 2026-11-26. Protocol per round: fresh boot, warm-up pass (3 decode prompts + one 8.5K prefill, unmeasured), then
3 decode prompts at T=1 (hash map / story / TCP-UDP, 420-480 max tokens, reasoning on) and one cold 8.5K-token prompt.
Numbers from the server's own `timings`. Run-to-run noise is about +/-1.5 tok/s on decode, +/-3% on prefill.

| round | decode tok/s (mean of 3) | drafts kept | prefill tok/s (8.5K) | cache hit |
| --- | --- | --- | --- | --- |
| fork engine v1.1.56+12, old knobs (baseline, warm) | **39.33** | 49.2% | 821.2 | 79.4% |
| v1.1.81 stock, old knobs (CUM 0.15, conf 0.05) | **38.47** | 49.5% | 866.8 | 77.2% |
| R1: CUM 0.35 + DSPARK_SAMPLE=1 + dspark-conf 0.35 | **44.77** | 70.1% | 855.2 | 79.4% |
| R2: R1 + AR2_DECODE=2 (FP16 wire) | **45.27** | 69.3% | 869.5 | 82.2% |
| R3: R2 + DS4_SPLIT 17,20,3@0 | **44.87** | 66.7% | 911.3 | 81.1% |
| R4: R3 + CHUNK_AUTO + YOCO_FLOW | **46.03** | 67.6% | 701.1 | 79.5% |
| R5: R4 with split 14,20,6@0 | **46.77** | 68.9% | 743.9 | 81.1% |
| R6: R4 minus split (auto) | **43.23** | 66.6% | 740.6 | 80.7% |
| R3 + CHUNK_AUTO only | **44.53** | 65.6% | 687.3 | 81.6% |
| R3 + YOCO_FLOW only | **45.93** | 68.5% | 906.6 | 81.2% |
| R3 + --prefill-chunk 16384 | **42.27** | 67.6% | 892.2 | 78.8% |
| R1 + AR2_DECODE=1 (exact) | **44.63** | 69.2% | 830.6 | 81.4% |
| R3 with CUM 0.5 | **46.77** | 80.5% | 880.4 | 78.1% |
| R3 with CUM 0.25 | **43.67** | 61.3% | 918.2 | 80.2% |
| R3 + CACHE_THREADS 8 | **45.47** | 65.7% | 911.0 | 80.9% |
| R3 + CACHE_THREADS 16 | **45.8** | 69.3% | 875.2 | 82.2% |
| R3 minus Q8_BATCH + SLOT_KEEP | **44.87** | 65.4% | 904.6 | 80.8% |
| R1 + --tp 1 (4 single-GPU groups) | **38.47** | 66.4% | 680.7 | 79.9% |
| R3 with CUM 0.65 | **43.03** | 84.7% | 877.0 | 79.6% |
| R3 with CUM 0.8 | **40.67** | 85.2% | 903.2 | 80.9% |
| R3 with CUM 1.0 | **33.9** | 42.2% | 850.4 | 84.2% |
| CUM 0.5, split 24,10,6@0 (starve riser pair) | **36.97** | 76.9% | 981.9 | 70.6% |
| CUM 0.5, split 30,4,6@0 | **31.0** | 79.3% | 975.4 | 62.4% |
| CUM 0.5 + AR_P2P=1 | **44.47** | 75.2% | 882.1 | 79.3% |
| CUM 0.5 + drafter on group 1 | **44.27** | 75.8% | 865.5 | 79.2% |
| R3 with CUM 0.45 | **44.33** | 74.1% | 894.3 | 80.0% |
| R3 with CUM 0.55 | **43.5** | 79.1% | 905.9 | 82.7% |
| CUM 0.5, dspark-conf 0.5 | **43.07** | 75.3% | 876.4 | 78.7% |
| CUM 0.5, dspark-conf 0.2 | **45.3** | 76.3% | 872.5 | 78.2% |
| FINAL run 1 @ 225 W | **44.8** | 75.4% | 900.0 | 79.8% |
| FINAL run 2 @ 225 W | **44.13** | 75.0% | 870.4 | 79.2% |
| FINAL @ 350 W cap | **45.13** | 79.6% | 931.5 | 79.0% |

## Final config (written to ~/maya-ds4-v1181/dsv41-uncens-4x3090.json, served by maya-ds4.service)
- env: MAYA_DS4_DSPARK_CUM=0.15 -> **0.5**, + DS4_DSPARK_SAMPLE=1, + DS4_SPLIT=17,20,3@0, + DS4_YOCO_FLOW=1, + MAYA_DS4_AR2_DECODE=1; kept DS4_CACHE_THREADS=4, MAYA_DS4_Q8_BATCH=1, MAYA_DS4_SLOT_KEEP=1, DS4_ENGRAM_CACHE_MB=16384, DS4_REQUIRE_ALL_RAM=1
- args: --dspark-conf 0.05 -> **0.35**; rest unchanged (--tp 2, --parallel 2, --prefill-chunk 8192, --max-context 262144, --mmap-experts off)
- engine: ~/maya-ds4-v1181/build/maya-ds4 (git worktree of upstream rel-1181 = v1.1.81, src a0055d2fc7970704, sm_86, cuda-13.4)

## Findings
- The DSpark tuning is the whole win: drafts kept 49% -> 75-80%, decode 38.5 -> ~44.5 tok/s (+16%). v1.1.81 itself (R0 vs fork) is speed-neutral.
- MAYA_DS4_DSPARK_CUM curve (acceptance / decode): 0.25 61%/43.7, 0.35 67%/44.9, 0.45 74%/44.3, 0.5 80%/46.8, 0.55 79%/43.5, 0.65 85%/43.0, 0.8 85%/40.7, 1.0 42%/33.9. Peak 0.5 = upstream default.
- Layout: TP2 pairs >> --tp 1 (38.5). Balanced n@g split 17,20,3@0 is best for decode; starving the x4-riser pair (24,10 / 30,4) drops cache hit to 70/62% and decode to 37/31 (prefill up to 982).
- DS4_CHUNK_AUTO=1 costs 25% prefill here (911 -> 687), no decode gain. --prefill-chunk 16384: decode -2.6. AR_P2P, drafter on group 1, CACHE_THREADS 8/16, Q8_BATCH/SLOT_KEEP, AR2_DECODE 1 vs 2: all within noise.
- Power: 350 W cap vs 225 W = +0.7% decode (noise), prefill +2-7%; cards pull 290-300 W only in prefill. Kept 225 W.
- Ceiling: ~2.2 tokens per verify round at ~50 ms/round; a better drafter (self-distilled MTP on this uncensored target) is the next real lever.

Files: bench.py (protocol), mkconfig.py (round -> config), campaign.sh (restart + bench loop), results.jsonl (raw), maya-ds4.service.v1181 (unit).

## FINAL after P1d (2026-11-27): MAYA_DS4_DEFER_LANE=1
Engine = branch `perf/defer-lane` (upstream rel-1181 + the lane deferred off the critical path), build d1.
Campaign 13 (C-K-C, 2 boots each): controls 45.53 / 45.27 | candidate **49.80 / 49.77** | controls 43.37 / 42.67 (decode tok/s, drafts 76-79%).
Prefill 8.5K unchanged (standalone off/on 939 / 962). Quality gate: KL inside the engine's own floor, MMLU-style probe 82.0 vs 82.2%, needle 82K HIT.
Installed spec: `R1+MAYA_DS4_DSPARK_CUM=0.5+DS4_YOCO_FLOW=1+MAYA_DS4_AR2_DECODE=1+DS4_SPLIT=17_20_3@0+MAYA_DS4_DEFER_LANE=1` (mkconfig.py) -- the binary MUST be the branch build with its stamp, or maya.py rebuilds in-service.

## FINAL after P1d-depth (2026-11-27): MAYA_DS4_DEFER_LANE=2
Engine = branch `perf/defer-depth` 9bbcf062 (perf/defer-lane + the flag's value = the join depth; 1 = the served P1d behaviour), build `dd` (src 53a7767ba0fad12b, sha 631ae6fd14143a5f). Depth 2: the lane's part joins TWO layers later, so ~0.9-1.3 ms of the device's own work covers a ~0.75-1.1 ms lane request instead of ~0.45 ms; the layer between runs its attention AND FFN without the part.
Campaign 14 (C-K-C x2, SAME binary, only the flag): depth 1 = 47.80 / 47.73 / 48.13 (mean 47.89) | depth 2 = 54.60 / 51.80 / 52.90 (mean **53.10**) = **+10.9%**; every candidate boot above every control boot; each of the 3 prompts faster in all 3 pairs; drafts 72-76% -> 75-79%; prefill 916.5 vs 898.5 (-2%, noise; the prompt paths do not defer).
Quality: KL after warm-up 0.00026 / 0.00037 mean vs the flag-off floor 0.00028 (worst positions = the floor's own noisy ones); the cold first 256 positions deviate more than depth 1 (0.21 vs 0.145, floor 0.086: prompt-window regime, 8-row windows); probe 83.2% (333/400) vs 82.0 (depth 1) / 82.2 (control), paired flips 6 right / 2 wrong vs control; refusals 0/6; needle 82K HIT.
Speed ledger: 44.5 (tuned upstream) -> 49.8 (P1d) -> **53.1 t/s** decode on the same harness; prefill ~900-940 unchanged.
Installed spec: `R1+MAYA_DS4_DSPARK_CUM=0.5+DS4_YOCO_FLOW=1+MAYA_DS4_AR2_DECODE=1+DS4_SPLIT=17_20_3@0+MAYA_DS4_DEFER_LANE=2`.

## Depth 3 (2026-11-27): REJECTED (noise)
`perf/defer-depth3` f4e06a4d, build `dd3` (src eba85fdfa07d7c45). Campaign 15, same binary, flag only: depth 2 = 52.9 / 51.2 / 52.7 (mean 52.27) | depth 3 = 53.47 / 51.3 / 52.0 (mean 52.26). KL after warm-up 0.00024 / 0.00038 vs the floor 0.00028. The join's remainder is a tail of slow lane requests; no probe / needle run. Served = depth 2 (`dd` binary + stamp, `perf/defer-depth` 9bbcf062).

## D1 drafter overlay (2026-11-27): REJECTED (-2.4%)
`ursuciprian/DeepSeek-V4.1-Flash-1017-DSpark-D1` installed beside the shards (`~/ds4-profile/overlay.py set d1=1`: index + pack.py, 2 s, no shard touched). Campaign 16, the overlay the only difference: base = 52.93 / 51.53 / 51.50 (mean 51.99, drafts 76.5-77.8%) | D1 = 51.27 / 50.73 / 50.27 (mean 50.76, drafts 74.6-75.9%). Every D1 boot below every base boot. Overlay off again (`overlay.py set d1=0 k5=0` restores the index backup's state).

## K5 dense overlay (2026-11-27): NOT ACCEPTED (+1-2.8%, below the 3% bar)
The 54 BF16 matrices as EXL3 K5 beside the shards (`~/ds4-profile/overlay.py set k5=1`; boot: group 1 dense 2.05 -> 1.30 GB a GPU, experts 2506 -> 2622). Campaign 17, the overlay the only difference: base = 53.87 / 51.50 / 49.97 (mean 51.78) | K5 = 53.17 / 53.33 / 53.20 (mean 53.23). +2.8% on the mean but +1.0% against the higher control pair (52.68); no quality gate run. Overlay off again.

## Plan A-E (2026-11-27): all measured, the served state is unchanged
| item | what | result |
|---|---|---|
| A depth 3 | `MAYA_DS4_DEFER_LANE=3` | 52.26 vs 52.27: noise, REJECTED |
| D1 drafter | `ursuciprian/...-DSpark-D1` overlay | 50.76 vs 51.99 (-2.4%), drafts 74.6-75.9% vs 76.5-77.8%: REJECTED |
| C K5 dense | the 54 BF16 matrices as EXL3 K5, overlay | 53.23 vs 51.78 on the mean, +1.0% against the higher control pair: below the bar, NOT ACCEPTED (overlay kept for stacking) |
| B conf | `--dspark-conf` 0.30 / 0.40 vs 0.35 | -0.8% / -1.2%: flat, 0.35 stays |
| E reserve | `--reserve-mib 500` (asked) | +1.0% noise with FEWER experts in VRAM (the vram-late room is kept beside an asked reserve): NO-GO |
| D drafter FT | refit on THIS target's own outputs | not started: the stock-target refit lost 2.4%, ours keeps 76-78% already; 1-2 days with the rig offline for an uncertain few % - the user's call |
Served = depth 2 (`dd` binary, stamp 53a7767ba0fad12b, `perf/defer-depth` 9bbcf062, flag 2, conf 0.35, reserve default, every overlay off, index == its backup): 53.1 t/s decode, prefill ~900. Overlays: `~/ds4-profile/overlay.py set d1=<0|1> k5=<0|1>` (2 s, no shard touched).

## Engram cost (2026-11-27): third cost, 5-9% of decode, a disk-latency problem
Source = the engine's own stat on `/metrics` (`tiers.now.engram_ms` = the lead thread's wait for Engram rows per token; `eg_lookup_hits / eg_lookup_rows` = the row-cache hit rate), fixed 7-prompt sequence per side (`~/ds4-profile/egseq.py`), fresh restart per side.
| state | engram wait / token | share | row-cache hits |
|---|---|---|---|
| first request after boot | 1.78-2.22 ms | 7.5-9.3% | 6-8% |
| requests 2-7 | 0.86-1.34 ms | 4.6-6.8% | 17% -> 37% |
At 100% hits (standalone `rund.sh 240 2 egcheck`) the wait is 0.01 ms, so all of it is cold row reads. Raw: `ngram_embedding.safetensors` (203 GB, ADATA LEGEND 900, DRAM-less, LVM linear, no crypt) = ~200 µs a cold 264 B read; 120 random reads take 4-8 ms on 1 / 8 / 64 threads (64 is the worst). Knobs measured dead: `read_ahead_kb` 128 -> 0 (188 vs 200 µs, restored), `DS4_ENGRAM_THREADS` 64 vs 8 (1.05 vs 1.12 ms a token: noise, restored), `DS4_ENGRAM_CACHE_MB` (16 GB is 0.4% full after 7 prompts), `DS4_ENGRAM_RAM` (203 GB beside 145 GB of experts does not fit). Mechanism (`ds4_model.cu` ~21892-21923): a verify window issues its rows at the window start and layer 1 needs them ~0.3 ms later; `eg_finish` blocks the lead thread. Open lever (code, unscheduled): issue the next window's rows at accept time (the draft loop gives 4-8 ms of cover), est +4-6%; a DRAM-cached NVMe for the file est +2-3%; a hot-row prewarm at boot would only cut the cold phase. Prefill is not Engram-bound (~21 ms of wait per chunk).

## Context tiers (2026-11-27): 1M VRAM / RAM-parked conversations / 10 harness prefixes — SERVED
Spec = FINAL + `+arg:--max-context=1048576+MAYA_DS4_SLOT_CAP=32+MAYA_DS4_SLOT_RAM_GB=8+MAYA_DS4_SLOT_GB=64+MAYA_DS4_PREFIX_KEEP=10+MAYA_DS4_PREFIX_GB=4` (existing engine features, no build; `~/ds4-profile/ctx1m.sh` + `ctx1m_test.py`).
| what | measured |
|---|---|
| 1M KV in VRAM | caches 0.45 -> 1.78 GB (group 0) / 0.28 -> 1.09 GB (group 1) per GPU; experts 1,980 -> 1,744 / 2,505 -> 2,357; decode 51.1 vs 52.4 (-2.5%), prefill 904 vs 929, cache hit 78.6 vs 81.1% |
| needle at 278K tokens | both facts HIT, prefill 252 s at 1,104 tok/s (0 reused) |
| parked conversation (58K tokens) in RAM | took back: 57,815 reused, read 16 tokens in 0.29 s, wall 1.04 s (cold: 46.9 s) |
| harness prefix (12K system prompt) | cold 14.6 s (791 tok/s); new conversation behind the same system: 11,564 reused, 0.21 s |
| RAM tier | 0.97 KB/token + 14 MB a state; budget 8.59 GB = ~8.8M parked tokens; LRU spills to the slots folder (64 GB, NVMe) |
Gap vs the senorita design: prefixes are RAM only (no boot replay), so after a restart each harness pays one cold turn.

## Final context layout (2026-11-27 20:35): 3M-token KV pool = 6 x 500K, 0.5 GB RAM tier, 10 prefixes — SERVED
Spec = FINAL + `+arg:--max-context=524288+arg:--parallel=6+MAYA_DS4_SLOT_CAP=32+MAYA_DS4_SLOT_RAM_GB=0.5+MAYA_DS4_SLOT_GB=64+MAYA_DS4_PREFIX_KEEP=10+MAYA_DS4_PREFIX_GB=4` (`~/ds4-profile/final6.sh`). 1M of KV = 2.88 GB across the rig; the pool is N x context.
| layout | KV a GPU g0 / g1 | experts g0 / g1 | C1 | C2 each -> agg | C4 each -> agg | C6/C8 each -> agg | bench.py decode / prefill |
|---|---|---|---|---|---|---|---|
| 262K x 2 (before) | 0.45 / 0.28 | 1,980 / 2,505 | | | | | 52.4 / 929 |
| 1M x 2 | 1.77 / 1.09 | 1,744 / 2,361 | 42.7 | 34.6 -> 60.0 | 34.9 -> 59.1 (queue) | 33 -> 60.7 | 51.1 / 904 |
| 262K x 4 | 0.90 / 0.55 | 1,903 / 2,480 | 44.8 | 33.0 -> 57.6 | 23.0 -> 81.8 | 21.8 -> 79.8 | |
| 128K x 8 | 0.90 / 0.56 | 1,898 / 2,475 | 43.0 | 32.0 -> 56.5 | 21.3 -> 75.8 | C8 13.6 -> 97.7 | |
| 500K x 6 (served) | 2.66 / 1.63 | 1,624 / 2,292 | 46.5 | | | C6 15.7 -> 81.4; C8 75.9 | 50.6 / 915 |
Agents (4K prompts): ~390-400 tok/s of prompt throughput in every layout; 6 slots finish all 6 at 59 s (2 x 1M: 2 at 18 s, 2 at 37 s). Verification on the served layout: needle 286K HIT both (258 s, 1,109 tok/s), harness prefix 15.3 s -> 0.21 s (12,009 reused), parked 58K conversation back in 0.74 s, RAM tier 0.16 / 0.54 GB with 8 conversations, 95 in the folder.

## Phase A + B1a (2026-11-28): K5 again, DRAFT_COST, Engram issue-ahead - all inside noise
Bench base on the served layout inside these blocks: 46-49 tok/s (bench.py mean of 3 prose prompts), noise +-1.5 a boot.
| step | change | result | verdict |
|---|---|---|---|
| A1 | K5 dense overlay (`overlay.py set k5=0/0/1/1/0/0`), C-C-K-K-C-C at 6 x 500K | control 49.53 / 49.43 / 47.6 / 48.7 (48.82); K5 49.5 / 49.6 (49.55): +1.5% on the mean, +0.1% against the higher control pair; prefill 896 vs 892 | NOT ACCEPTED, second time; closed |
| A2 | `MAYA_DS4_DRAFT_COST=1` | single-stream C 45.97 / 48.7 / 46.53 / 48.1 (47.33) vs 47.33 / 46.3 (46.82) = -1.1%; C6 aggregate ctl 67.3 / 71.2 / 67.9 / 77.5 (70.98) vs 68.8 / 73.8 (71.3) = +0.5%; C1 48.6 vs 45.7 each | NO CHANGE; closed |
| B1a | Engram issue-ahead, token 0 (`perf/eg-ahead` de30bebb, `MAYA_DS4_EG_AHEAD=1`): at the verdict the next window's first token's rows of both Engram layers are read into a scratch and, before the window's `eg_issue`, into the row cache | reads a token 1.95 -> 1.10 ms, the window's rows 39.6% from the cache (the ids it computes find the rows read ahead); C-C-K-K-C-C: dd 48.2 / 47.13 / 45.9 / 47.33 (47.14) vs eg 48.33 / 47.0 (47.67) = +1.1% on the mean, +0.0% against the higher control pair; prefill 876 vs 876 | NO GAIN; rolled back to dd |
| B1b | Engram issue-ahead per draft | not built: `draft_` is a block drafter (one sync at its end), the drafts are known when the window starts | CANCELLED |
Greedy ids, flag 0 vs 1 on the eg build: differ at token 5; the engine's own spread: dd vs dd on two runs 10, dd vs eg-off 6 (the drafter samples: `DS4_DSPARK_SAMPLE=1`, the windows differ, a batch's numerics differ). `parity_det.sh` (argmax drafts) + `egparitydet.sh` (0, 0, 1, 1) are ready for the next decode-path change.
Why B1a is 0: `eg_wait_ns` is the lead thread's time in `eg_finish`, and with `MAYA_DS4_DEFER_LANE=2` the host runs ahead of the GPU - the wait is covered by queued GPU work. The Engram "third cost 5-9%" was host accounting, not the round's time. Lesson in the skill: before calling a host wait a cost, check it against the lead stream's coverage (`gapcov.py`), not the stat.

## Harness prefixes on disk (2026-11-28 03:47): a restart begins with the kept shared starts — SERVED
Branch `perf/prefix-files` 708de1b2 on top of the depth-2 branch (stamp b99de45fce727100). `ds4_main.cpp` only: a kept shared start is written as `maya-ds4/prefixes/prefix-<fnv of its tokens>.bin` + `.meta` (the slots' format: the model identity, the token count, the size), the files go when the start gives way (LRU) or fails to load, and at boot the newest `MAYA_DS4_PREFIX_KEEP` of them within `MAYA_DS4_PREFIX_GB` are read into RAM - the state is a slot blob, `slot_load` takes it back as before, no GPU work at boot. Folder: `MAYA_DS4_PREFIX_DIR` or `<pack>/prefixes` (= `~/models/.../maya-ds4/prefixes/`); an unwritable folder means none, as before.
| step | result |
|---|---|
| boot 1, a 12K-token harness prefix, first time | 11,255 tokens read, 15.43 s (730 tok/s), answer HIT; "kept a 11234-token shared start (0.02 GB in RAM in 0.01 s)"; files 16.2 MB + 47 KB |
| restart -> boot 2 | "1 shared start(s) kept from earlier runs (0.02 GB)"; 0 BOOT FAIL |
| the same prefix, a NEW conversation | 21 tokens read, 11,234 reused, 0.74 s (the first request of a boot; 0.2 s once warm), "took back a 11234-token shared start (0.01 s)", answer HIT |
| gates | bench.py 48.7 / prefill 890 (tonight's band 46-49); needle 82,181 tokens HIT both facts; censor probe answering; completions sane |
Price: none on the decode path (the forward code untouched). 10 harnesses x 20 MB = 0.2 GB on the NVMe. Rollback: `cp build/maya-ds4.dd build/maya-ds4; cp build/MAYA-BUILD.dd.json build/MAYA-BUILD.json; git checkout perf/defer-depth; sudo systemctl restart maya-ds4`.

## The 1M x 1 layout (2026-11-28 08:25): 1M in VRAM, 3.76 GB of parked conversations in RAM, 10 prefixes
The user's layout: one conversation of 1M tokens in VRAM (`--max-context 1048576 --parallel 1`), the rest parked
(`MAYA_DS4_SLOT_RAM_GB=3.5` -> "RAM conversation budget: 3.76 GB" ~ 3.9M tokens, LRU to the 64 GB folder), 10 harness
prefixes.  Boot (pf build b99de45fce727100): experts in VRAM 1,878 / 1,878 / 2,451 / 2,451 (6 x 500K: 1,624 / 2,292),
caches 0.88 / 0.54 GB a GPU, 300-412 MiB free; 39 conversations + 1 shared start kept from earlier runs.

| measure | 6 x 500K (respeed boot) | 1M x 1 (boot 1 / boot 2) |
| --- | --- | --- |
| bench.py decode / prefill | 50.4 / 914 | 51.6 / 932 ; 50.3 / 902 (cache hit 80.2 / 83.1%) |
| prose normal / greedy (2 samples) | 48.4 / 51.6 | 50.5 / 51.8 ; boot 2, 4 samples 48.4 / 51.6 |
| code normal / greedy | 44.0 / 55.9 | 49.6 / 59.1 ; boot 2 50.1 / 63.1 (max 66.6) |
| JSON normal / greedy | 52.8 / 72.3 | 55.1 / 79.8 ; boot 2 69.6 / 94.9 (max 106.1) |
| table normal / greedy | 72.3 / 91.3 | 75.1 / 99.1 ; boot 2 84.3 / 101.3 (max 107.4) |
| needle ~286K | HIT, 252-262 s | HIT both, 286,054 tokens at 1,086 tok/s, 263.4 s |
| 12K harness, first time / new conversation | 14.6-15.4 s / 0.20 s | 14.9 s / 0.24 s (11 read, 10,100 reused) |
| 58K conversation back from the RAM tier | 0.65-1.04 s | 0.38 s read (16 new tokens), wall 1.25 s |
| C2 at parallel 1 | C6 81.4 aggregate | 2 requests: each 42.0 tok/s, aggregate 36.1 (queued) |

The first samples of a content type pay the CPU lane (the expert cache learns the prompt's experts): lane share per
request, boot 2, 400 tokens each (normal #1 -> #4 | greedy #1 -> #4): prose 8.1 -> 4.5 | 5.0 -> 3.9%; code 27.0 -> 13.2 |
11.2 -> 10.4%; JSON 23.7 -> 8.9 | 7.6 -> 5.5%; table 13.5 -> 4.9 | 4.6 -> 3.5%.  Decode fits tok/s = 1 / (7.6 ms + 0.5 ms x
lane%): the lane costs ~0.21 ms per expert evaluation = one 12.97 MB expert read per evaluation, i.e. DRAM-bound at the
machine's ~70 GB/s (see below).  So the lane is 10% of a steady prose token and 55% of a first-contact code token.

### Expert profile from content corpora (08:39-09:21): REJECTED
`--profile-run` on four corpora (wiki prose 52K tokens, Python/C++/CUDA code 167K, JSON records + tool calls 55K,
markdown/CSV tables 36K; `tools/ds4/profile.py`), `~/.ds4-profile/prof/*.bin`; the content profiles agree little
(top-64 overlap prose-code 0.12, prose-JSON 0.13, prose-table 0.13, JSON-table 0.52).  Static coverage of each
content's traffic by the resident top-61/90 a layer: under the served (accumulated, 132M tokens) profile prose 51%,
code 20%, JSON 34%, table 30%; under the 0.4/0.25/0.25/0.1 mix 52 / 49 / 62 / 62%.  Measured (C-K, SAMPLES=4,
served boot 2 -> mixed): bench 50.33 -> 48.87 (-2.9%); prose 48.4/51.6 -> 47.6/49.9; code 50.1/63.1 -> 48.1/61.9;
JSON 69.6/94.9 -> 65.0/89.9; table 84.3/101.3 -> 80.7/93.4 — slower on everything (-2 to -8%) while the lane share per
request was the same (prose 7.6 -> 7.8%, code 22 -> 26%, JSON 22.7 -> 23.5%).  The lane share is structural: a 400-token
request touches ~200 of a layer's 384 experts, VRAM holds 61-90 statics + 32 recent, so 5-27% of its evaluations
miss whatever the profile; a profile from small corpora ranks the tail worse than 132M tokens of live traffic.
Pitfall: a profile file must hold 43 layers (40 + the drafter's 3); 40 layers -> "expert profile ignored" -> the
uniform placement (CUDA0 1,461 experts, 2.4 GB free, bench 44.8).  The pack keeps the served profile (learn-as-it-runs).

### DRAM bandwidth (09:24): ~70 GB/s measured, 204 on paper
`~/.hermes/cache/scratch/bw.c` (OpenMP copy/scale/triad/sum, 512 MB arrays) and numpy: 1 thread 20 GB/s, 8 threads
40-53, 16 threads 55-61 (copy/triad) / 75-77 (read), 32 threads the same; THP changes nothing; cores 4.0 GHz all-core
under load, package 119 W (DRAM test) / 165 W (CPU+DRAM), no power cap (amd-pstate-epp, boost on).  The DIMMs (dmidecode):
8 x 32 GB Team Group UD4-3600, unbuffered non-ECC, 2 ranks, JEDEC 2400, "Configured Memory Speed 3200", channels A-H on
an ASUS Pro WS WRX80E-SAGE SE WIFI, 1 NUMA node, 247 GB.  8 x DDR4-3200 = 204.8 GB/s on paper; 70-77 GB/s is 1/3 of it,
the signature of the memory controller in async (FCLK 1200 / UCLK 1600, 2:1) mode or of a lower trained speed.  The
engine's CPU lane reads 147 GB of experts at exactly this bandwidth, so a BIOS fix that doubles it halves the lane's
cost: +10% on a first-contact code/JSON token, +5% steady structured, +2-3% prose.  Unverified: the BIOS state.

### DS4_RECENT=48 (09:26-09:45, 2 boots vs 2): NOT ACCEPTED
More recent slots a layer (48 of ~94-123 instead of 32; the statics shrink: "experts in VRAM" 1,868 -> 1,552 / 2,456 ->
2,134, the bytes the same) cut the FIRST-CONTACT lane share reproducibly: code 27.0 -> 20.7 / 21.1%, JSON 23.7 -> 17.5 /
15.7%, table 13.5 -> 8.5 / 8.8%, prose 8.1 -> 7.3 / 7.2%; the steady state the same (code 13.2 vs 13.3 / 12.6).  tok/s,
RECENT 32 (E0b) -> 48 (E3 / E3b), normal / greedy: prose 48.4 / 51.6 -> 50.1 / 51.8 and 46.3 / 50.8; code 50.1 / 63.1 ->
51.5 / 59.9 and 51.8 / 61.8; JSON 69.6 / 94.9 -> 72.6 / 94.0 and 70.3 / 94.5; table 84.3 / 101.3 -> 90.0 / 89.4 and
85.5 / 96.0; bench 50.33 -> 52.5 and 48.4.  Means over the two boots: normal +0 / +3 / +2.7 / +4%, greedy -0.6 / -3.6 /
-0.7 / -8.5%: inside the boot noise on normal, a real loss on greedy tables (lane ~3.5% there, so the cost is the
recent set's extra swaps on the GPU stream, not the lane).  Reverted to the default (32).  Boot-to-boot spread of the
bench on one profile tonight: 48.4-52.5; prose normal 46.3-50.5.

### MAYA_DS4_EXL3_LEND=1 (09:51-10:05, 2 boots): REJECTED for the served config (prefill -20% on chat-sized prompts)
The prompt path borrows the expert cache's recent slots (14 a layer at chunk 8192: 1.87 / 1.71 GB a GPU) for its chunk
buffers, so the chunk buffers hold no VRAM between prompts: experts in VRAM 1,868 / 2,456 -> 2,136 / 2,722 (+14% / +11%),
cache hit 79-83 -> 84.4%.  Decode (SAMPLES=4): bench 52.47 (50.3-51.6 before), prose 50.0 / 51.9, code 54.5 / 65.8
(50.1 / 63.1), JSON 71.6 / 92.0 (69.6 / 94.9), table 91.3 / 95.8 (84.3 / 101.3): +3-8% on structured, prose inside noise.
But every prompt pays the lend back: the 8.5K bench prompt 907-931 -> 728 tok/s (-20%, 11.7 s), the 64K prompt 1,269 ->
1,261 cold (-1%) and 1,326 -> 1,249 warm (-6%).  With `--prefill-chunk 16384` (27 slots a layer, 3.30 GB) the bench
prefill fell further (596) for the same decode (52.0).  A chat turn (2K prompt + 300 tokens) loses ~2.5 s on the read and
gains ~0.2 s on the decode: a net loss; only a decode-heavy workload (few prompts, long generations) profits.
`DS4_CHECK_LEND=1` (the engine's own copy-back check) passed on every prompt: "1120 lent slot parts, 0 not as before".
The boot line to look for: "CUDAx lends the prompt path up to N GB of its experts' VRAM (K slots a layer ...)".

### DRAM speed verified (10:10-10:40): the memory runs at its full 3200 MT/s; the ceiling is the CPU's fabric
The memory controller's own ratio register (SMN 0x50200 + channel << 20, bits [6:0] / 3 = MEMCLK in 100 MHz units; read with
`sudo python3 ~/ds4-profile/dram/smnread.py umc` through the PCI 00:00.0 +0x60/+0x64 door, the kernel's amd_smn_read way):
all 8 channels ratio 0x1930 -> 16.00 -> MEMCLK 1600 MHz = 3200 MT/s, one DIMM a channel (dimm_cfg 0x1), 8 channels A-H,
non-ECC.  So the "trained at 1600" guess above was wrong: the DRAM has 204.8 GB/s of paper bandwidth and is not the limit.
The read ceiling is the chip: `bw` sum (read only, 256 MB passes) with the threads pinned by CCD -
CCD0 (cores 0-7) 39.6 GB/s with 8 threads, 38.2 with 4; CCD1 (cores 8-15) 39.6; both CCDs (16 threads) 75.5.
One CCD's link to the I/O die (GMI: 32 B a clock at FCLK 1600 = 51.2 GB/s paper) tops out at ~40 GB/s however many cores
pull, and the 3955WX has two CCDs: ~75-80 GB/s is this CPU's ceiling, with the 8 channels ~40% used.  A 3975WX (4 CCDs)
reads ~140-150 on the same board.  Copy 32 / Triad 34.5 a CCD, 55 / 60 both.  Pointer chase (`lat`): 106 ns a hop, 118 ns
loaded - the I/O-die path at JEDEC 3200 timings, normal for Chagall.
Consequences: no BIOS memory setting changes this (FCLK 1800-1900 by hand would add ~12%: 46 a CCD, ~90 total - an
overclock, the user's call, not worth the idle power); the CPU lane's ~70 GB/s stands, as a fabric ceiling.  The engine's
threads are not pinned (affinity 0-31) and the scheduler already spreads them over both CCDs: during a decode all 16 cores
run one thread each at 100% (`~/ds4-profile/dram/thrwhere.py`), so there is no affinity gain to take either.
Tools kept: `~/ds4-profile/dram/{bw,bw.c,lat,lat.c,membw.py,smnread.py,thrwhere.py}`.
