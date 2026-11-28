# DSV41 on maya-ds4 (4x3090): custom-work plan, one change at a time

Baseline (FINAL config, 3 boots): decode 44.1 t/s mean (44.8 / 44.1 / 43.4), prefill 870-930 tok/s on 8.5K,
drafts kept 75-80%, expert cache hit 80%. Noise: +/-1.5 t/s decode, +/-3% prefill.

## Rules for every step
- Worktree `~/maya-ds4-v1181` (upstream rel-1181), one branch per step: `perf/<step>`. Never touch `~/maya-glm3`.
- Build: `~/.hermes/cache/scratch/build_ds4_1181.py` through `sudo systemd-run --unit=maya-ds4-build -p MemoryMax=64G`
  (the terminal worker's 4G cgroup OOM-kills nvcc; the cap keeps the build off the live engine's 147G RAM). ~4 min.
- Bench: `campaign.sh "<spec>"` rounds (warm-up pass, 3 decode prompts x 420 tok, nonce 8.5K prefill), control ->
  candidate -> control, 2 boots each. Accept if the mean beats both controls by >= 3% and no prompt regresses > 3%.
  The harness leaves the LAST round's config installed: restore with `mkconfig.py "<FINAL spec>" <cfg> && sudo systemctl restart maya-ds4`.
- Gates for any code change (all must pass before a bench counts):
  1. Parity. REVISED (the reference engine is NOT token-deterministic run-to-run: two rel-1181 runs on the same
     short prompt diverge at token 11, expert-cache moves differ 163 vs 179; its own last-row logits differ by max
     3.7 / mean 0.67 abs at 8K). Arbiter now = the prompt's LAST row of logits (`DS4_DUMP_LAST`, the prompt fed in
     one piece with `--window N`, no generation): `~/ds4-profile/parity_logits_new.sh <tag> short 8k [40k]`.
     (a) for changes meant to be bit-exact (pipeline, graphs, kWin): pipe/flag ON == OFF of the SAME build,
     `cmp` equal, short + 8K + 40K; the flag-off build vs rel-1181 within the reference's spread.
     AMENDED: `cmp` is unattainable - lockstep itself is not bit-stable across processes (short prompt, three
     rel-1181-path boots: max 2.0-4.3 / mean 0.34-0.55 abs; the engine says why at pick_path: placement and path
     round differently, `--no-expert-cache` is the repeatable mode). Gate (a) = ON vs OFF within the lockstep's
     own boot-to-boot spread, and far from it: the pipe measured max 3.2e-3 / mean 5.3e-4 on the short prompt.
     (b) for quality-changing steps (1d): the 1d gate below. Exact-token lists are kept only as a sanity print.
  2. Needle retrieval at 40K (existing test) HIT.
  3. Engine unit tests touched by the change (`tests/ds4_cpu_split_test.cpp`, lane parity, graph tests) pass.
  4. 3 boots stable, VRAM <= 23.9 GB/GPU, no "cache moved" blow-up, output not looping (read 2 answers).
- Profile again after each accepted step (the nsys recipe in skill dsv41-maya-serving) before choosing the next.

## Where the time goes (decode, ~67 ms live round, ~3 tokens)
real GPU compute ~34% | CPU-lane waits ~15% | inter-kernel launch gaps ~13% | host prep before the embed ~9% |
tiny-kernel tail + all-reduce + hand-off latency + idle ~29%.  Prefill: HBM-bound expert reads per 16-row window,
groups idle 45-60% in hand-offs.

## Phase 1 - CPU lane (expected +8-12% decode) -------------------------------------
1a. `MAYA_DS4_CPU_SPLIT_COLS=1`: upstream's column split for small calls (ds4_cpu_exl3.hpp `exl3_experts_cols`,
    bit-exact per tests/ds4_cpu_split_test.cpp), shipped "off by default until measured". MEASURED: noise live
    (long and short context, control-candidate-control), +10% only in short standalone samples. Rejected, kept off.
1d. (the structural lane fix, port of GLM's `MAYA_GLM_DEFER_CPU=1`, SETTINGS.md ~152) a MoE layer's CPU-lane experts
    join the residual after the NEXT layer's mixer instead of before that layer's read, so the lane's work overlaps
    the next layer's attention: no wait_seq on the critical path (~15% of the round). "Changes the answers" (a one-layer
    lag of 14% of the expert contribution) -> quality gate: greedy parity is NOT expected; instead KL vs baseline
    <= 0.01 on a 2K-token sample, MMLU-style probe within 0.5 pp, uncensor probe unchanged, needle 40K. Effort 1 day.
1b. Build `tests/ds4_lane_bench.cpp`, measure per-expert latency at 1/2/4 entries x split widths; if the floor is the
    four step barriers, fuse steps 1->2 and 3 (two batches instead of four) in `exl3_experts_cols`. Same bits.
1c. Expert hot-set: `--profile-run <corpus>` on a representative corpus (chat + code mix), compare cache hit and
    "cache moved" per request. Target hit 85-90% (lane work -25-50%). No code. Also check whether prefill evicts
    decode-hot experts (cache moved 476 per 188 tokens in the trace).

## Phase 2 - CUDA graphs (expected +12-18% decode) ---------------------------------
2a. Dense per-layer segment, one graph per (GPU, layer, T rows): mirror `maya/core/graph.hpp` CapturedGraph and
    the key scheme of `src/core/glm_layer_graphs.hpp` (cpu_plan, residual/other buffer pointers, all_resident, T).
    Capture the launch run inside one layer visit on one GPU: norms -> attention -> router -> shared expert ->
    `route_publish` -> VRAM expert kernels -> `wait_seq` (reads host sequence numbers at replay: capturable) ->
    `win_down` -> `ar2`. Keep the cross-group hand-off (`xfer_put`/`xfer_get`) eager between graphs
    (TensorFold's rule: graphs split at the collectives). PDL edges (`pdl_wait`/`pdl_trigger`) are recorded by
    stream capture on CUDA 12.3+; verify with a capture test before relying on it.
    Invalidate on buffer swap / expert-cache move (the cache rewrites slot lists: data, not shape; rows change -> key).
2b. Drafter + verify prep: the ~3.8 ms between the hand-off and the first embed is host time (markov kernels are
    0.3 ms). Mark it with `DS4_RUN_TRACE`, move the per-round host work out of the critical path (prepare the
    next round's inputs while the relay runs) or into a graph with 2a.
    Note: graphs and side-stream tricks exclude each other (maya #1147) - pick graphs.

## Phase 3 - Prefill (expected 880 -> 1,300-1,600 tok/s) ----------------------------
3a. 30 min diagnosis: `--ids @ids-prefill.txt --verbose` with `DS4_RUN_TRACE=1`: per-window hand-off latency vs
    the other group's stage time; how many windows are in flight (the hand-off is a single flag + counter,
    `dhand_flag`/`xcnt`, ds4_model.cu ~14041/17515/17821).
3b. Then in order: (i) a ring of 2-4 in-flight windows per hand-off (the ds4 twin of ik2 #1257/#1265's mapped
    host-memory ring; same bits) so group 0 runs window k+1 while group 1 runs window k; (ii) prompt window rows
    NOTE (measured): the windows path only takes prompts under chunk_min (512 tokens; above, pick_path chose the
    chunked flow for 8.5K: "CPU lane 0", experts streamed); (i) DONE - see the ledger: no gain, the windows path is
    bound by the one serial CPU-lane service thread; (iii) replaced by the engine's own piece pipeline
    DS4_CHUNK_AUTO - no gain either (re-streaming eats the overlap); (ii) prompt window rows
    16 -> 32/64 (halves expert bytes per row in the HBM-bound `win_gu`; costs lane misses and VRAM slots: measure
    both); (iii) the #1300 double-buffer for whatever still streams. Gate (ii) by greedy parity + KL <= 0.005
    (tiling changes the bits), (i) by bit-exactness.

## Phase 4 - TP4 decode, TP2 prefill (expected ~1.6x decode) ----------------------
Diagnosis first (1 h): why `--tp 4` prefill took > 570 s (ring streaming through the x4 riser? the 4-way
all-reduce? the chunk path?). Then the real question: VRAM holds ONE expert layout. TP2 pairs keep whole halves
of their layers' experts; TP4 decode needs quarters of every expert on all four GPUs. Unless the layouts can be
made compatible (a pair's half = two quarters; the other pair's GPUs then need quarters of the first pair's
layers, which displaces their own), this is a mode switch with a reload - likely not viable. Go/no-go after 3a/3b.

## Order and cumulative expectation
P1 (0.5 d) -> P2a (1-2 d) -> P2b (0.5-1 d) -> P3a (0.5 h) -> P3b (2-3 d) -> P4 diagnosis (1 h, go/no-go).
44.5 -> ~50 -> ~57 -> ~60 t/s; prefill 880 -> 1,300-1,600. Each step re-profiled; any step that fails its gates
is dropped on its branch and the ledger below says why.

## Decode anatomy v2 (decode.sqlite, the leads' compute streams, 6.4 s = ~60 rounds; 2026-11-27)
Group 0's lead (dev0/stream 16, 79k kernels): span 6415 ms = xfer_get 2381 ms (37.1%, the relay: waiting for group 1)
+ win_wait 1383 ms (21.6%) + wait_seq 559 ms (8.7%) = lane waits 30.3% (the window GEMM waits on resps[slot].seq, the
lane's answer - `wa.wait_ptr` in layer()) + real compute 1359 ms (21%: dense GEMV 545, MoE 395, small 265, AR 106,
route 48) + gaps 733 ms (11.4%).  Group 1's lead (dev2): xfer_get 46.0%, win_wait 12.2%, wait_seq 4.9%.
The gaps are NOT launch overhead: median gap 0.7 us (PDL), gaps of 5-20 us total 19 ms, launch threads ~12k launches/s
(a few % of a core).  The 650 ms of gaps > 20 us (1,365) are host dependencies: hc_post->finish 133 ms (90 x 1.5 ms,
the head's prep at a round's end), hc_post->engram_dequant 97 ms (147 x 0.66 ms, Engram row waits), confidence->embed
67 ms (90 x 0.75 ms, draft->verify prep), three one-off gaps of 131/31/23 ms (request boundaries), sampler->embed 25 ms,
cache table updates 26 ms, misc ~70 ms.
=> P2a (CUDA graphs of the dense segment) ceiling ~1-2%: DROPPED.  The earlier "14% launch gaps" label was wrong.
=> Re-ranked by size: (1) the relay, 37-46% of each lead's span = the two layer groups waiting for each other: TP4
   decode (P4) was the only way to change it and measured SLOWER (see the ledger) -> structural; (2) the lane, 30% of group 0's span: P1d (deferred
   contribution, quality gate) up to ~+25%; (3) host stalls ~6%: P2b (head prep, Engram overlap, draft prep);
   (4) compute 21%.

## P1d sizing (from GLM's MAYA_GLM_DEFER_CPU, glm_fast_path.cu:7476, glm_fast.cu:4623)
Mechanism to port: layer L's MoE GEMM runs on the VRAM experts alone (wa.cpu_part / wait_ptr / cpu_picks = null: the
GEMM already has that mode for non-lead members), AR + hc_post go out without the lane's part; layer L+1's attention
runs on that residual (LOSSY, one attention); right before L+1's hc_pre_norm (ds4_model.cu:22763, the FFN-side read) a
kernel waits for resps[slot_L].seq == sq_L, takes the part rows, and adds them with L's f_post / f_comb (copied to a
pending buffer at L, they are overwritten by L+1's mixes).  DS4 extra: a TP member holds only its FF band of the lane
part -> the deferred part needs its own small AR (ar2, ~30 us) before its hc_post.  Never deferred: a group's last
layer, the trunk's last layer, prompts (T > 8), the drafter's layers.  Env MAYA_DS4_DEFER_LANE, default off.
Expected: hides most of win_wait (22% of g0's / 12% of g1's span) = ~+15-18% decode, minus ~2% for the extra AR +
hc_post a layer.  Gate = quality (KL <= 0.01 on 2K teacher-forced tokens, probe within 0.5 pp, uncensor probe, needle
40K) + C-K-C.  Effort: ~250 lines + the KL tooling (full-row logits dump per build).

## Ledger
| 1d ACCEPTED 2026-11-27 | `MAYA_DS4_DEFER_LANE=1`, branch `perf/defer-lane` 6301b4a4 (src 92e83e30e6849d38, `build/maya-ds4.d1` + `MAYA-BUILD.d1.json`) | decode C-K-C: 45.53 / 45.27 | 49.80 / 49.77 | 43.37 / 42.67 -> +9.7% over the leading pair, +15.7% over the trailing; every decode prompt up; prefill 8.5K off/on of the same binary 939 / 962 | quality: KL 0.00025 mean / 0.0048 p99 after warm-up (floor 0.00028 / 0.0047); probe 82.0 vs 82.2% (paired flips 6 vs 7); refusals 0/6 both; needle 82K HIT both | NOW SERVED: the config carries the flag, the binary is the branch build. Pre-P1d rollback = `build/maya-ds4.rel1181` + `MAYA-BUILD.rel1181.json` + worktree at 4a0ce6e8 + flag removed from the config. The controls drifted 45.4 -> 43.0 within 35 min: compare only inside a C-K-C block. |
Pack facts (pack-info): EXL3 3-bit routed experts, 13.32 MB an expert, 79.9 MB a token's 6 picks, 384 experts x 40
layers, dim 5120, ff 2304, vocab 129280; 3 DSpark blocks. The expert profile learns from every answer (saved to
`<pack>/expert-profile.bin`), so 1c only matters for a fresh pack.

| step | change | decode t/s (3 prompts) | prefill | gates | verdict |
|---|---|---|---|---|---|
| 1a-live | SPLIT_COLS=1, live bench | 45.7 / 42.7 / 49.3 (45.9) vs FINAL 44.1 | 928 | parity: upstream test | promising, confirm A-B-A |
| 1a-A-B-A | standalone, DS4_BENCH_REPEAT=3 a load (`~/ds4-profile/lane_ab.sh`) | off 49.4 / 42.8 / 45.3 (45.8); on 52.6 / 48.6 (50.6), +10%; cold repeats and a 3000-token repetitive-text outlier (80.5) excluded | - | - | on wins every pair |
| 1a-live C-K-C | long context (8.5K prompt), campaign12 | control 43.53, split 43.9, control 44.8 | 899 / 901 / 874 | - | noise |
| 3a | prefill trace (prefill.sqlite) | - | one window in flight, leads idle 45-60% in xfer_get | - | structure only (traced prefill 181 tok/s is sampling-inflated) |
| 3b-i | MAYA_DS4_WIN_PIPE, branch perf/win-pipe e6ed5cff (uncommitted -> committed, not merged), builds 2-12 | - | 27 tok: 777 vs 758 ms (noise); 240 tok: pipe 3235 ms (lane 2703); 480 tok: lockstep 4022/4037/4031 ms vs pipe 5627 (b11, cache frozen) / 4159 ms (b12, per-window ticks) | logits short on-vs-off max 3.2e-3 / mean 5.3e-4 (lockstep's own spread 2.0-4.3 / 0.34-0.55); 8K untouched (chunk path) | NO-GO: the windows path is bound by the serial CPU-lane thread (2.7-2.8 s of 4.0 s at 480 tok), the relay has nothing to overlap; revisit only after P1b/P1d |
| 3b-iii | chunk path piece pipeline, config only: DS4_CHUNK_AUTO=1 PER_GROUP=1 MIN=1024 (2 balanced pieces) | - | 8K: 8862 ms vs 8749/8819 baseline; PCIe rx 119 GB vs 74 GB (dmon) | - | NO-GO: the overlap's gain is eaten by re-streaming the experts (PER_GROUP=2, 4 pieces: -25% earlier); VRAM (23.5 GB/GPU) cannot hold a layer's set across pieces |
| 3b-ii | kWin 16 -> 32 (+ kMaRows), branch perf/win32 dede0462, build 62e9f0cfa81ef613 | - | first run fails at once: `exl3 mv: job 0 unsupported (k 5120 n 1280 K 6 cb 2, 32 activations)` | - | BLOCKED, not a constant change: the windows path's dense layers use the vendored EXL3 GEMV API (max 16 activations); 32-row windows need them on the GEMM path first. Expected gain is also small by arithmetic (distinct experts a row 5.0 -> ~4.7; the lane is per-request latency, ~2.2 ms a window-layer of which ~0.45 is compute) |
| P1 premise | the lane's cost in prompt windows, 480 tokens, `--cpu-threads` 16 / 8 / 4 | - | lane 2686 / 4802 / 8757 ms (prompt 4027 / 6044 / 9979) | - | the lane is COMPUTE-bound at 16 rows (16 rows x 35M MACs an expert on AVX2, ~1.4 ms an expert with all threads; near-linear in threads), not request overhead: P1d (deferred contribution) hides latency in decode, it cannot hide 2.7 s of CPU work behind 1.3 s of GPU work in a prompt; `DS4_STREAM_WIN=1 DS4_LAND=1 DS4_STREAM_ZC=1` = 3971 ms, lane 2646 (the one-GPU stream path does not take with layer groups) |
| P4 | `--tp 4` (campaign 8's boot, journal 03:22-03:33): all 4 GPUs on every layer, one TP group | short prompts 29.8 / 35.3 / 35.8 tok/s (expert cache 83-88% hit) vs 44.5 | 8.5K prompt: no progress for 420+ s (killed) | - | NO-GO: TP4 decode is SLOWER here (4-way sync per layer and quarter-sized GEMVs at T=1-3 beat the relay it removes); the 37-46% relay idle is structural to the TP2 x 2-group layout in this engine |
| 1a-live C-K-C | short prompts (50-75 tok), `shortbench.py`, 5 a boot | control1 43.48, split 43.96, control2 44.46 | - | - | noise -> REJECTED (kept off); the standalone gain did not replicate |
| P2b | host stalls off the critical path: re-measured on the P1d build (decode2.sqlite, 2.5 s = 47 rounds, `anat.py` / `gapcov.py` / `synctx.py` / `ctx.py`) | - | - | - | CLOSED, ceiling ~1%: the lead stream's 12.5% of gaps are 91% covered by kernels on the OTHER devices (the other layer group, the drafter on dev1); machine-wide (4 GPUs) idle 67 ms of 2.5 s = 2.7%, of which the recurring piece is the drafter->verify prep (confidence_kernel -> xfer_get, 0.6-1.5 ms a round). The "head prep 1.4 ms" was the drafter's work, not the host's: the launcher queues ~110 launches and blocks in cudaStreamSynchronize. Not worth a code change + gates. |
| P1b | the lane's kernel, upstream micro-bench with DS4's expert shape (`~/ds4-profile/exl3bench/`, bit-exact kernels so the bench is decisive): `DS4_CPU_W16` (16-bit lanes, 1-3 tokens), `MAYA_EXL3_AVX2_SHUF`, and the cost model | - | - | - | CLOSED as a knob: W16 12-15% SLOWER on Zen 3 (6.5 vs 7.5 G weights/s a thread at 1 token), SHUF noise (-0.5..-1.9%); SPLIT_COLS was noise (1a). The kernel is compute-bound in the trellis decode: 0.65 cycles a weight at 1 token (7.5 G weights/s a thread = 27% of the AVX2 FMA peak, 23 G/s = 83% at 8 tokens), DRAM reads overlap (COLD = 73-78% of the L2 rate, prefetch is already 16 tiles ahead). On the 16-thread pool an expert costs 0.41 / 0.48 / 0.52 / 0.62 ms at 1 / 2 / 3 / 4 tokens; the engine measures 0.33 ms an expert-window. Per round: lane work ~34 ms (engine: 17 ms a token x ~2 tokens), exposed at the join kernels ~21 ms of a 53 ms round. The decode is lane-throughput-bound now: P2b's gaps overlap lane work, so removing them moves the wait into the join. |
| P1c CANCELLED (was PROPOSED) | pre-decoded int8 copies of the hottest NON-resident experts for the lane (per-32-input block scales folded; a q8 job kernel in exl3_experts' steps 0 and 2, steps 1/3 unchanged; flag + GB budget) | expected +10-15% | prompts faster too | quality gate (not bit-exact: ~0.3% extra noise on the covered experts' lane part, ~9% of MoE outputs) + C-K-C + RAM headroom (page cache for the Engram) | sizing from `expert-profile.bin` (43 x 384 uint32): misses are diffuse - the top 9% of non-resident experts cover 30%, 16% cover ~45%, 19% cover 50%, 31% cover 70%; int8 36 MB an expert -> ~1,800 experts = 65 GB for 45% (the box shows 92 GB available, 75 of it page cache). With 45% of misses at ~2.5x, lane work -27%, exposed wait -6..-8 ms a round. CANCELLED 2026-11-27 before building: the box reads DRAM at ~71 GB/s aggregate (16 or 32 threads, 18.8 GB/s one thread; `~/ds4-profile/exl3bench/rdbw.cpp`), so an int8 copy (36.5 MB an expert) costs 0.51 ms just to read - the trellis decode it replaces costs 0.41-0.52 ms for 13.3 MB. No pre-decoded copy can win here at a width that reads >= 1 byte a weight (int4: 0.26 ms floor, +4-7% at best, with a quality risk); the lossless 4-bit idea is out too (the trellis codebook is a hash: thousands of distinct FP16 values). SMT on the lane pool is noise (0.412 vs 0.436 ms an expert). |
| 1d-depth ACCEPTED 2026-11-27 | `MAYA_DS4_DEFER_LANE=2` (the flag's value = the join depth; 1 = P1d as before), branch `perf/defer-depth` 9bbcf062 (src 53a7767ba0fad12b, `build/maya-ds4.dd` + `MAYA-BUILD.dd.json`); a device's pendings a ring of 2 with their own post-weight buffers | SAME binary, flag only, C-K-C x2: depth 1 = 47.80 / 47.73 / 48.13 (mean 47.89), depth 2 = 54.60 / 51.80 / 52.90 (mean **53.10**) -> **+10.9%**; every candidate boot above every control; each prompt faster in all 3 pairs; drafts 72-76% -> 75-79% | 916.5 (depth 1) vs 898.5 (depth 2), -2% = noise; the prompt paths do not defer | KL after warm-up 0.00026 / 0.00037 vs the floor 0.00028 (the first 256 positions, the cold prompt-window regime: 0.21 vs depth 1's 0.145, floor 0.086); probe 83.2% vs 82.0 / 82.2 (paired 6 right / 2 wrong); refusals 0/6; needle 82K HIT; 3 boots, 0 boot fails | NOW SERVED (config flag = 2, the `dd` binary + stamp, worktree on the branch). Rollback to P1d = flag 1 on the same binary (identical path: one entry, buffer 0), or the `d1` binary + stamp + `perf/defer-lane`. Why it works: the join still waited ~0.29 ms a layer at depth 1 (one attention ~0.45 ms covers a 0.75-1.1 ms request); two layers cover 0.9-1.3 ms. Next: depth 3 needs a ring of 3 and exposes two FFNs without the part. |
| 1d-depth3 REJECTED 2026-11-27 | `MAYA_DS4_DEFER_LANE=3`, branch `perf/defer-depth3` f4e06a4d (src eba85fdfa07d7c45, `build/maya-ds4.dd3` + `MAYA-BUILD.dd3.json`), a device's pendings a ring of 3 (two FFNs without the part) | SAME binary, flag only, C-K-C x2 (campaign 15): depth 2 = 52.9 / 51.2 / 52.7 (mean 52.27), depth 3 = 53.47 / 51.3 / 52.0 (mean 52.26) -> **+0.0% = noise**; no prompt faster consistently | 885-928 in all six boots, noise | KL after warm-up 0.00024 / 0.00038 vs the floor 0.00028 (no probe / needle: not accepted) | REJECTED, as anatomy v4 predicted: what is left at the join (11% of the lead stream) is a tail of lane requests slower than two layers' cover, and a third layer does not hide it either. The deferral lever is exhausted at depth 2; the served build is the `dd` binary + stamp + `perf/defer-depth` again. |
| D1-drafter REJECTED 2026-11-27 | the D1 DSpark drafter overlay (`ursuciprian/DeepSeek-V4.1-Flash-1017-DSpark-D1`: 477 MB, 165 `mtp.*` tensors refit by self-distillation on the stock target at half strength; sha256 per its README; shapes identical to ours, trellis indices ~100% different, scales 0.3%, the confidence head 23%) installed as `0-d1-overlay.safetensors` + index edit + `pack.py` (`~/ds4-profile/overlay.py`; strace proved the engine opens it; no shard touched, no engine change) | SAME binary + config, the overlay the only difference, C-K-C x2 (campaign 16): base = 52.93 / 51.53 / 51.50 (mean 51.99), D1 = 51.27 / 50.73 / 50.27 (mean 50.76) -> **-2.4%**; every D1 boot below every base boot; drafts kept 76.5-77.8% -> 74.6-75.9% | 882-916 both, noise | none needed (the engine verifies every draft; the overlay is off again) | REJECTED: a drafter refit for the STOCK target drafts worse on this uncensored one (the 54 trunk matrices differ) at conf 0.35 / CUM 0.5. The author's +6.6-11.6% prose was on a rig whose base acceptance was lower; ours is already 76-78%. A drafter refit on THIS target's own outputs (the 1-2 day item D) is the only version left, and the ceiling is the few % between 78% and ~85% kept. |
| K5-dense NOT ACCEPTED 2026-11-27 | the 54 BF16 matrices (`layers.10..36.attn.wo_b` 5120x8192, `ffn.shared_experts.w2` 5120x2304; 2.90 GB) as EXL3 K5 from the neko-legends 4xSpark pack: range-fetched (`~/ds4-profile/k5fetch.py`, 216 tensors, 881 MB, 4.67 bits a weight) into `0-k5-overlay.safetensors` + index + the 54 BF16 lines dropped from `tensors.txt` (`overlay.py set k5=1`; no shard or engine change). Boot: group 1 dense 2.05 -> 1.30 GB a GPU, experts 2506 -> 2622 in VRAM (+4.6%); group 0 2.36 -> 2.10 GB, 1978 -> 2016 | SAME binary + config, the overlay the only difference, C-K-C x2 (campaign 17): base = 53.87 / 51.50 / 49.97 (mean 51.78), K5 = 53.17 / 53.33 / 53.20 (mean **53.23**, all three within 0.2) -> +2.8% on the mean, **+1.0% against the higher control pair (52.68)**: below the 3% bar | 875-932 both, noise | none run (not accepted); K5 carries its own quantization noise on those 54 matrices | NOT ACCEPTED, overlay off. The VRAM -> experts step is real (+116 experts a GPU on group 1) but the lane misses it removes (~1.5% of group 1's experts) and the lighter dense GEMV add up to ~1-2%. Worth revisiting only stacked with other VRAM wins (E), and then with the probe gate. |
| B conf re-tune: NO CHANGE 2026-11-27 | `--dspark-conf` 0.30 / 0.40 against the served 0.35 at the depth-2 round (config only) | campaign 18 (C-K-K x2): 0.35 = 50.77 / 50.60 (mean 50.69); 0.30 = 50.17 / 50.40 (50.29, -0.8%); 0.40 = 50.57 / 49.60 (50.09, -1.2%); drafts kept 74.2-74.5% at 0.30, 76.6-77.4% at 0.40, 77.9-78.2% at 0.35 | 844-901, noise | - | FLAT: 0.35 stays; the faster round did not move the optimum. |
| E VRAM reserve: NO-GO 2026-11-27 | `--reserve-mib 500` (asked for) against the default 600 (not asked for) | campaign 19 (C-K-C x2): 600 = 50.6 / 50.67 / 49.83 (mean 50.37); 500 = 51.5 / 50.87 / 50.3 (mean 50.89) = +1.0%, noise - and the 500 boots hold FEWER experts (CUDA2 2469 vs 2507 in VRAM; 632 vs 418 MiB free at the end) | 865-919 | - | NO-GO, mechanism understood (`src/core/vram_late.hpp`): the engine measures what the start and the requests allocate AFTER the plan and keeps that free beside the reserve on the next start. With the reserve not asked for (the default 600) that figure is absorbed inside the 600 (~300-420 MiB free at the end); a reserve the USER asks for keeps the measured late room BESIDE it ("so the reserve itself stays free"), so 500 asked leaves more VRAM empty than 600 default. The default is already the most aggressive setting. |

## The context-tier era (2026-11-28): what is left, in order
Served base: FINAL + 6 x 500K pool + 0.5 GB RAM tier + 10 prefixes (`~/ds4-profile/final6.sh`): bench.py 50.6 / prefill 915, C6 aggregate 81.4 tok/s. Scripts: `phaseA.sh` (A1, A2), `phaseB1.sh` (branch, build, parity, campaign), `egcampaign.sh`, `egparity.sh`, `conc.py`.
| step | change | method | accept rule | status |
|---|---|---|---|---|
| A1 NOT ACCEPTED 2026-11-28 | K5 dense overlay again at the 6 x 500K layout (1,624 / 2,292 experts a GPU) | `overlay.py set k5=0/0/1/1/0/0` per round (C-C-K-K-C-C, campaign.sh, the served spec only) | control 49.53 / 49.43 / 47.6 / 48.7 (mean 48.82); K5 49.5 / 49.6 (mean 49.55): +1.5% on the mean, **+0.1% against the higher control pair**; prefill 896 vs 892 | below the 3% bar, second time (campaign 17: +1.0% vs the higher pair) -> CLOSED; overlay off, index == orig |
| A2 NO CHANGE 2026-11-28 | `MAYA_DS4_DRAFT_COST=1` (verify windows sized by measured cost) | campaign C-C-K-K-C-C single-stream; `conc.py 6 story` + C1, C-K-C | single-stream C 45.97 / 48.7 / 46.53 / 48.1 (mean 47.33) vs DC 47.33 / 46.3 (46.82) = -1.1%; C6 aggregate ctl 67.3 / 71.2 / 67.9 / 77.5 (mean 70.98) vs DC 68.8 / 73.8 (71.3) = +0.5%; C1 48.6 vs 45.7 each | inside noise both ways -> CLOSED, flag off |
| A3 | a warm-up request at boot (`~/ds4-profile/warmup.sh` as ExecStartPost: bench.py unmeasured, ~60 s; off while `warmup.off` exists) | first request cold vs warm on one boot (journal: 32-36 tok/s cold, ~50 warm) | first request within 3% of warm | queued |
| B1a NO GAIN 2026-11-28 | Engram issue-ahead, token 0: branch `perf/eg-ahead` de30bebb (stamp 37fe79d3fbec20bb), flag `MAYA_DS4_EG_AHEAD=1`: at the verdict, `Model::eg_ahead(next)` reads the next window's first token's rows of both Engram layers into a scratch, `eg_ahead1_end()` waits for them into the row cache before the window's `eg_issue` | ids flag 0 vs 1: differ at token 5 - inside the engine's own spread (dd vs dd on two runs: 10; dd vs eg-off: 6; the drafter samples, the windows differ); the window's rows 39.6% from the cache with the flag on (0.9% off) = the ids it computes find the rows read ahead, the reads 1.95 -> 1.10 ms a token; C-C-K-K-C-C (`egcampaign.sh`): dd 48.2 / 47.13 / 45.9 / 47.33 (mean 47.14), eg 48.33 / 47.0 (47.67) = +1.1% on the mean, **+0.0% against the higher control pair**; prefill 876 vs 876 | below the bar -> NOT ACCEPTED, rolled back to dd + SPEC6 (verified: worktree 9bbcf062, binary 631ae6fd, 0 BOOT FAIL) |
| B1b CANCELLED 2026-11-28 | Engram issue-ahead per draft | read `draft_` (ds4_model.cu 17470-17743): the DSpark drafter is a BLOCK drafter - the T rows through the blocks in one pass, `sample_draft` per row, ONE sync at the end; every draft becomes known when the loop ends, i.e. when the window starts | - | nothing to read ahead of a window but its first token (B1a), and that is worth 0 |
| B2 ACCEPTED + SERVED 2026-11-28 03:47 | harness prefix boot replay: branch `perf/prefix-files` 708de1b2 (stamp b99de45fce727100, binary 404868c06307a252) - `prefix_write` (the slots' `.bin`/`.meta` form, `meta_write` with the model identity, named by the tokens' FNV hash) as a start is kept, `prefix_unlink` when it gives way or fails to load, and at boot the newest PREFIX_KEEP of them within PREFIX_GB read into RAM (no GPU work); folder `<pack>/prefixes` = `maya-ds4/prefixes/` (`MAYA_DS4_PREFIX_DIR`); `prefix_files_patch.py`, `phaseB2.sh`, `pftest.py` | boot 1: a 12K-prefix request 15.43 s cold -> "kept a 11234-token shared start (0.02 GB in RAM)" + `prefix-0c19bb8b6e501be6.bin` 16.2 MB + `.meta` 47 KB; restart -> "1 shared start(s) kept from earlier runs (0.02 GB)"; the same prefix, new conversation: 21 tokens read, 11,234 reused, 0.74 s (first request of the boot; 0.2 s warm), "took back ... (0.01 s)", answer HIT; bench 48.7 / 890 (band 46-49); needle 82,181 HIT; censor probe answering; 2 boots + the gates clean, 0 BOOT FAIL | SERVED with SPEC6 (the third boot = the next restart) |
| L1 SERVED 2026-11-28 08:25 | the user's layout: 1M x 1 (`--max-context 1048576 --parallel 1`) + `SLOT_RAM_GB=3.5` (3.76 GB = ~3.9M parked tokens) + 10 prefixes; experts in VRAM 1,878 / 2,451 (6 x 500K: 1,624 / 2,292) | bench 51.6 / 932 and 50.3 / 902; matrix (4 samples) prose 48.4 / 51.6, code 50.1 / 63.1, JSON 69.6 / 94.9, table 84.3 / 101.3 (6 x 500K: 48.4 / 51.6, 44.0 / 55.9, 52.8 / 72.3, 72.3 / 91.3); needle 286K HIT; harness 14.9 s -> 0.24 s; 58K back from RAM 0.38 s | `final1m.sh` |
| L2 REJECTED 2026-11-28 09:21 | expert profile from content corpora (`--profile-run`, 4 corpora, mixed 0.4/0.25/0.25/0.1) | slower on everything (-2 to -8%, C-K SAMPLES=4): the lane share is structural (a request touches ~200 experts a layer, VRAM holds 94-123), the accumulated profile ranks the tail better | the pack's profile kept |
| L3 NOT ACCEPTED 2026-11-28 09:45 | `DS4_RECENT=48` (2 boots vs 2) | first-contact lane share code 27 -> 21%, JSON 24 -> 16-17%, table 13.5 -> 8.5%; speed a wash on normal (+0 to +4%), greedy tables -8.5% | default 32 kept |
| L4 CLOSED 2026-11-28 10:40 (hardware ceiling) | DRAM verified at 3200 MT/s (controller ratio register, 8/8 channels); the read ceiling is the 2-CCD fabric: ~40 GB/s a CCD (GMI), 75.5 both; `~/ds4-profile/dram/{bw,lat,smnread.py}` | the CPU lane's ~70 GB/s is the chip's limit, not a setting: no BIOS fix (FCLK OC ~+12%, not worth it) | - |
| L5 REJECTED 2026-11-28 10:05 | `MAYA_DS4_EXL3_LEND=1` (the prompt path borrows the recent slots; +14% / +11% experts in VRAM) | decode +3-8% structured (bench 52.5, code 54.5 / 65.8, table 91.3) but prefill 907-931 -> 728 at 8.5K (-20%), 1,326 -> 1,249 warm at 64K; chunk 16384: 596 | `DS4_CHECK_LEND` passed (1120 parts, 0 not as before); off |

Lesson of B1a (goes to the skill): a host wait is not the critical path. `eg_wait_ns` counts the lead thread's time in `eg_finish`; with `MAYA_DS4_DEFER_LANE=2` the host runs ahead of the GPU, so most of that wait is covered by queued GPU work. The Engram "third cost 5-9%" was the host's accounting, not the round's time: 40% fewer reads and 0.85 ms less waiting a token moved the round by 0.
