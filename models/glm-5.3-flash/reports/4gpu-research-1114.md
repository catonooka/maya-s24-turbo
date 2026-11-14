# 4x3090 speed campaign - research findings (2026-11-14)

## Smoking gun
SM util oscillates 41-50% mean during decode (max 100%) -> GPUs PARK between rounds.
mw00/project-maya issue #394 (4x3090 layer-split, same topology): driver drops clocks to
450-675 MHz in the gaps AND can downnegotiate PCIe to Gen2 -> stock 23.2 -> 44.2 t/s
(+90%) just by locking core clocks (-lgc 1950,2100). Attention 21.1 -> 14.2 ms/tok
@1950 MHz. Our rig has the exact same gap pattern + copy-bound prefill that Gen2
downnegotiation would strangle. Zero-code lever, config only.
(spinning-kernel wake alternative measured SLOWER on their rig - rejected)

## Upstream: we are 73 commits behind (v1.1.56 base vs v1.1.63)
Decode-relevant upstream work was HIP-only (bodies say "CUDA unchanged"). Real CUDA/GLM wins upstream:
- 6cd197cf staggered half-chunk prefill pipeline (MAYA_GLM_PF_PIPE): CPU-lane compute overlaps
  attention+copies. Default-on upstream for chunks >=512 in helper mode.
- e0ee1293 MAYA_GLM_FIXED_MOVES + LINK_WIN: tier moves on fixed schedule; verify window reads
  experts once for all its tokens.
- d964fea0 MAYA_GLM_MTP_ADAPT: acceptance-coupled draft length - in OUR tree wired only under
  src/metal, not the CUDA DFlash path. Strata 0.2.12/0.2.13 measured +2.4-5.2% for the idea.
- 002adc8e fused prompt-expert kernel (one launch per product, not per-expert MMQ).

## Dormant knobs ALREADY IN OUR TREE (env-only, no rebuild)
- STRATA_GLM_MTPW_CREWS: one worker per split part for MTP rows - host serial launch chain
  (~80-100 ms/row-4 round) runs on all parts at once. Directly attacks slowest-GPU-bound rounds.
- STRATA_GLM_KDA_GRAPH (+DSA_FFN_GRAPH): opt-in per-layer CUDA graphs, the only graph hook in
  the GLM trunk. mm3 engine in the same tree proves whole-forward capture works (default-on there).
- STRATA_GLM_DUAL_PREFILL: idle GPU stages every 2nd expert over ITS OWN link then P2P in
  -> the fix class for GPU3's x4 link.
- STRATA_GLM_PREFILL_CALC(+_SHARE): waiting part computes RAM-tier experts over its own link,
  both links stream during prefill.
- STRATA_GLM_GROUP_EXPERTS: each distinct expert runs once per row group -> cuts GPU3's
  757-expert CPU-lane spill (1640 ms/chunk).
- STRATA_GLM_PREFILL_CPU_GATE (default 2x): the gate deciding GPU3's CPU-lane load - tunable.
- STRATA_GLM_PRESTAGE_ADAPT: learned prestage counts from lane idle.
- STRATA_GLM_WARM_PROMPT=<n>: synthetic prompt before READY (cold first chunk 95-133 -> 23-44
  ms/tok). This is the senorita boot-warm analog.
- STRATA_GLM_POOL_CPUS: CPU-lane worker pinning, knob EXISTS (glm_fast_path.cu:3256), unset in
  our config. PR #953: +9.8% decode median; PR #949: +7.7% 8k prefill (spread across L3 groups).
- STRATA_GLM_DFLASH_TL=<file> + STRATA_GLM_SPLIT_TIMING: per-round timeline - ready-made
  instrument to attribute alpha*slowest before touching code.
- STRATA_GLM_AHEAD(+_READ): k-layer-ahead expert pick prediction/prefetch.
- STRATA_GLM_WIN_LANES/_L3/_ALLCPU: window CPU-lane spreading across sockets/L3 domains.
- STRATA_GLM_HELPER_OVERLAP, WIN_COMMIT_WAIT, PREFILL_SUB, PREFILL_LAND, PREFILL_PRED_T.

## External wins to port (code, ranked)
1. Compute-don't-copy prefill (maya PR #967 DS4_PROMPT_LIGHT + #959): 46% of copied prompt
   experts serve <=8 rows; compute them on CPU lane instead of copying over PCIe:
   2k prefill +89%, 8k +35% on a copy-bound rig, threshold R=64. Our prefill IS copy-bound
   (copy lane 72-91% of wall). Lanes + plan hooks exist in glm_prefill.cu; flow-level split
   does not. Medium C++.
2. Two-blocks-per-SM narrow EXL3 GEMV (exllamav3 v1.6.7 ff88a8de2, 2026-11-13): MoE decode
   GEMV grids underfill the 82-SM wave. Few % on the slowest part, which alpha multiplies.
   Small kernel change, bit-exact arithmetic.
3. Window-wide CUDA graph capture per part (DSpine verify-graph +9-11%; mm3 proves the
   pattern in-tree): +5-10% decode estimate. 2-4 days, medium risk.
4. PR #971: DFlash for lone active request under multi-session (currently spec DEADCHECKS
   entirely when SEQS>1: generate.cpp:2518). +111% lone-request decode when multi-session
   serving turns on. Neutral for today's single-stream.

## Reference ceilings
- #349: 4x3090 S24 pack + MTP = 100.8 t/s (smaller 89GB pack regime - pack switch is a
  quality trade, not a code win; kept as ceiling reference)
- sybil-solutions/glm-flash-lite runs OUR EXACT pack on ONE x16 3090 + RAM: 710 t/s @8k
  prefill vs our 4-GPU 563 -> copy-pipeline headroom is real.

## Rejected (with reasons)
- HIP-only commits (7675d873, 6528968f, 4ba59073, PR #968): "CUDA unchanged" bodies
- PR #952 P100 sm_60 kernels: Pascal-only path
- PR #960 tier demotion (+21% on 5090s): SSD-spill rigs; we are RAM-resident, disk 0.00
- PR #947 Engram row cache / #929 expert-ordered shards: DeepSeek/NVMe-regime only
- PR #958 DMA staging: single-socket NH=1 likely, staging probably not binding
- TensorFold as port target: different engine; policies = design reference only
- #394 spinning-kernel wake: measured slower there

## Phase plan (proposed)
P0 instruments + zero-code A/Bs (1 boot each): DFLASH_TL capture -> clock lock A/B ->
POOL_CPUS -> WARM_PROMPT -> PREFILL_CPU_GATE/GROUP_EXPERTS sweep.
P1 dormant overlap knobs (env only): MTPW_CREWS, KDA_GRAPH, PREFILL_CALC/DUAL_PREFILL,
PRESTAGE_ADAPT. One knob per boot, bench each.
P2 upstream sync: cherry-pick 6cd197cf + e0ee1293 + 002adc8e + d964fea0 onto glm3-3090x3
(selective cherry-picks, never full merge; re-pack gate if engine upgrade demands).
P3 kernel surgery: compute-don't-copy prefill (biggest prefill win), 2-blocks/SM GEMV,
window-wide graphs (biggest decode win).
Target: decode 60-66 API / 83.3 bench -> 100+ (match #349); prefill 563 -> 900+ (beat
single-card 710 reference). Stability gates: 17x19 sanity + prose coherence after every
answers-changing knob; slot-tax and sticky-error laws stay in force.
