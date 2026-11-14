# GLM-5.3-Flash 4x3090 - blocker capture (2026-11-14)

Rig: 4x3090, GPU3 = FE card on PCIe x4 slot (copies 5.8 GB/s vs 21-22.7 GB/s on GPU0-2,
expert fetch 1.469 ms vs 0.364 ms, no P2P to GPU2 = PHB hop). TR 3955WX 16c/32t, 247G RAM.
Engine: maya v1.1.56, exl3-ck0-m15m.json (EXL3 3.05bpw, 45L, DFlash2 spec=8, DEFER_CPU=2,
CKPT_EVERY=0, KV_INT8, KV_RESIDENT=262144, 1.5M pool, slots in /dev/shm).

## Measured state
- bench (plain greedy): mean 83.3 (code 83.7 / prose 77.9 / HTML 88.5), prefill 406 @2k / 563 @8k
- API prose spec'd: 60-66 t/s (acceptance 35-38%); code 77.4 (58%)
- same-day same-config 3-GPU: 49.7 t/s (cpu lane 7.8 ms/tok = 39% of wall) -> 4th card pays for the 1.5M pool

## Decode blockers (16.3-16.5 ms/tok spec'd, 900-tok run: 60.6 t/s, hit 99.4%, cpu lane 0.84 ms/tok)
1. SM util mean 41-50% (max 100%), mem-bw counter 21-26%, power 185-191W of 225W cap
   -> GPUs alternate active/idle per round: launch overhead + pipelined-window gaps, not
   compute/bandwidth saturated. Graph/launch-reduction work is a real lever.
2. DFlash pipelined window: cost = parts + alpha*slowest; CUDA3 slowest part (12.5 vs 10.6 ms
   predicted) due to x4 link. Spec acceptance 35-38% prose = window pays ~4x its keep only on code.
3. cpu lane 0.8-4.3 ms/tok (warm-cache dependent); boundary host hops 64KB x 3/token.

## Prefill blockers (8k chunk: wall 14.2 s, 578 t/s aggregate)
- Copy lane dominates: 2552-3420 ms of 3258-3749 ms per-GPU wall (72-91%).
- CUDA3 sets the pace: copies only 4.59 GB at 5.8 GB/s + 757 experts on CPU lane (1640 ms!)
  + hop-in 83 ms + slowest layer lane 177.9 ms (vs 115.5 on CUDA0).
- Ring waits 577-850 per GPU: pipeline gaps in the chunk ring.
- All GPUs' pcie traffic is RAM (5-10 GB/chunk), disk 0.00 -> RAM-resident working as intended.

## Rejected this session
- Manual layer_split 13/12/12/8: 59.2 vs 62.1 prose (auto pricer balances slots/layer; manual
  starved CUDA0/1 tiers). Reverted. Syntax: cumulative boundary string "13,25,37", not counts.
- ComfyUI evicted off GPU3 (idle, queue empty). GPUs ~540 MiB free each with vision loaded.

## Open campaign (research in flight)
- Upstream mw00/project-maya commits since v1.1.56, speed-report issues (#349 4x3090 S24+MTP
  100.8 = the 4-GPU reference to beat), TensorFold / 0xSero / Strata multi-3090 tricks.
- DSpine trees (exl3_pipeline + Dspine-senorita): verify/tail CUDA-graphs, staged draft upload,
  K8V8 KV, 3-tier KV, boot prefix warm, CUTLASS-class FMHA for sm86 -> portability vs maya tree.
