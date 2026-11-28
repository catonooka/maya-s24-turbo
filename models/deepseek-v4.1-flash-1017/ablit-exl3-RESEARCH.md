# DS4.1-Flash-1017 uncensored/abliterated EXL3 ~3bpw: pack research (2026-11-26)

Question: fastest ready-made uncensored EXL3 ~3bpw pack for RTX 3090 rig, vs our old 3x3090 receipt.
Method: HF API sweep (exl3 + ablit/uncens/heretic/oblit/unbound), model cards cached in
`~/.hermes/cache/scratch/ds41-ablit-exl3/`, headers-only layout probe (`layout_probe.py`, `layout_probe.json`).

## "Unbound"
No DS4.1-Flash build exists. Unbound v1/v2/Basalt = nokeepai's Inkling-2-Mini line only.

## Candidates (EXL3, 2.5-3.9 bpw, uncensored)

| pack | bpw | edit source | layout (probe) | 3090 verdict |
|---|---|---|---|---|
| neko-legends/...-EXL3-2.9bpw-UNCENSORED-4xSpark | 2.9 | dealignai UNCENSORED (CRACK) | 43 shards, 15744/15744 experts contiguous, all wo_b/w2 re-encoded EXL3 K5, mul1 drafter, no F8 | **pick**: packs in maya as-is |
| dealignai/...-EXL3-2.9bpw-UNCENSORED | 2.9 | LibertAI 2.9 + CRACK, 54 dense BF16 | 27 shards type-ordered (10368/15744 non-contiguous) | ok after `tools/ds4/reorder.py`; +2.9 GB BF16 dense VRAM |
| dealignai/...-EXL3-2.9bpw-ABLITERATED | 2.9 | directional only | same family | same as above |
| hell0ks/...-abliterated-EXL3-2.9bpw-ko | 2.9 | mrfakename rank-2 subspace | expert-ordered, maya-clean | usable, but Korean calibration |
| Infatoshi / fribourgquants ...-2.875bpw-uncensored | 2.875 | LibertAI dense (FP8) + heretic experts | vLLM hybrid: FP8 dense, I8 drafter experts, type-ordered | vLLM only, not a maya pack |
| sousekd/...-3bpw-abliterated | 3.0 | diffbot lineage | type-ordered, mcg drafter, INT4 Engram, gated | 4-step adapt, DSpark off unless paired |
| ChimeraWerks ...-3.84bpw-abliterated | 3.84 | mrfakename | TensorFold TP3 rank files | DGX Spark only |
| momokokong ...-2.50bpw-Abliterated-TensorFold-TP2 | 2.5 | - | TensorFold TP2 | DGX Spark only |
| lucastca ...-FRANKENSTEIN-2.9bpw-...-2xSpark | 2.9 | neko re-encode | TensorFold TP2 | DGX Spark only |
| UnderTides ...-2.8bpw-heretic-lora-dev | 2.8 | heretic LoRA rank 1 at load | LoRA | dev, skip |

Full-precision sources (no EXL3): mrfakename (FP8, refusals 97->4 chat / 98->9 think, KL 0.067),
pqhaz heretic (38 wo_b, strength 2.5), OBLITERATUS (BF16, 4.3% full refusals, KL 0.1305),
MoonMath (FP8 closed-form, MMLU 88.22->87.91), rumplestilzken (FP8, layers 10-36), jcartu (lossless CSF, gated).

## Why neko is the pick
- Same weights as dealignai UNCENSORED (edit retention min 0.9635 / mean 0.9996 over the 54 edited modules).
- 54 BF16 matrices re-encoded to EXL3 K5: BF16 total 2.36 GB vs 5.26 GB, trellis 207.25 GB (dealignai 206.37).
- Drafter intact: 4839 mtp tensors, mul1 codebook (DSpark works).
- Engram table not included (as everywhere): pair with deepseek-ai shards 47/48 (203 GB, F8_E4M3), must sit on NVMe.
- neko numbers (4x DGX Spark TP4, not 3090): 69.3 tok/s chat / 127.7 code / 63.9 prose; MMLU-500 81.2 vs 86.2 official.

## 3090 speed evidence (maya-ds4, EXL3 2.9 stock = same bytes)
| rig | decode | prefill | source |
|---|---|---|---|
| 10x3090 TP2 (PCIe x4 links), 64 GB RAM | 97.0 t/s | 2390 t/s @128K | maya #494 v1.1.28 |
| 8x3090 TP2 NVLink pairs | 47 -> 69.7 t/s (Engram row cache 256 MB, recordsize) | 520 -> ~1500 fresh text | maya #926 |
| our 2x3090, vLLM offload image | 11.75 t/s single stream | 375 t/s @4k | exl3-2.9/BOTTLENECK-AUDIT.md |
| our 3x3090 | not measured (est. ~30-40 t/s) | - | estimate |

Old 3x3090 receipt (GLM-5.3-Flash EXL3-3.05bpw, 3-way split + DFlash2 + P2P + PF_CE): 52.2-70.3 t/s.

## Storage gate
neko 207 GB + Engram 203 GB = 414 GB. NVMe '/' has 525 GB free -> 111 GB left, under the 150 GB floor: clear ~40 GB first.

## Drafter (2026-11-26)
Fastest = DSpark, the model's own MTP head (3 layers, 128-expert MoE, 14.2B, block of 5). Ships in the pack
(`mtp.*`, byte-identical to stock in neko/dealignai). No DFlash-style external drafter exists for DS4.1.
| rig | setting | decode |
|---|---|---|
| 10x3090 TP2 (maya #494) | `--dspark on` | 97 t/s; 53/67 drafts kept (79%), positions 94/93/83/100/86% |
| 8x3090 TP2 (maya #926) | `--dspark on` + `MAYA_DS4_DSPARK_CUM=0.15 --dspark-conf 0.05` | 61.5 -> 68.5 t/s from the cut, 69.7 final |
| our 2x3090 vLLM offload | DSpark k=3 | 11.0 -> 5.3 t/s (net loss on that stack) |
3-card placement: default pair 0+1 + GPU2 solo, or `DS4_SPLIT="40,0" DS4_DRAFT_GPU=2` with GPU2 as shared helper
(docs/EXL3-HELPER.md, experimental, no decode numbers published). Drafter spread: `MAYA_DS4_DRAFT_DEV=1,0,0`.
Drafter refits (stock-fitted, unverified on maya/3090): ursuciprian ...-DSpark-D1 overlay (prose +6.6-11.6% on
2x Spark), Avifenesh ...-drafter-ft (small, non-thinking only). Uncensored target = stock drafter: acceptance on
refusal-adjacent text unmeasured; fix if weak = self-distill on the uncensored model's outputs (D1 recipe).

## Fastest serve on 4x3090, EXL3 uncensored (search 2026-11-26)
Only maya-ds4 has published 3090 numbers for DS4.1 EXL3 (vLLM/TabbyAPI numbers are all RTX PRO 6000 Blackwell).
| rig (maya-ds4, TP2, DSpark on, EXL3 2.9) | decode | source |
|---|---|---|
| 10x3090, 5 pairs, x4 links | 97.0 t/s | #494 |
| 8x3090, 4 NVLink pairs | 42-46 -> 69.7 t/s (Engram + DSpark cut) | #877, #926 |
| RTX 3090 + 8x5060Ti TP4, 247 GB RAM, EXL3 3.5 | 55-63 t/s | #1083 |
| 4x3090 EXL3 two pairs | no published report; est. 35-45 stock, 45-55 tuned | estimate |
Two uncensor paths, same speed: (1) neko weights, KL 0.110 / top-1 86.1; (2) stock LibertAIDAI 2.9 + runtime
`--ablate BoldingBuilds/...-Abliteration-rank1-L22.gguf` (0.46 GB), KL 0.082 / top-1 88.3, decode unchanged,
per-request `"ablate": true`; weaker on the no-thinking path (PRC framing stays). Source: #877, #803.
Our topology: GPU0/1/2 x16, GPU3 x4 riser (PHB with GPU2), boot VGA is 2a:00.0 (not a 3090) so all four pair.
Primary: `--gpus 0,1,2,3 --tp 2 --dspark on --parallel 2 --prefill-chunk 8192`, `MAYA_DS4_DSPARK_CUM=0.15`,
`--dspark-conf 0.05`, `DS4_ENGRAM_CACHE_MB=16384`, Engram shards on NVMe; A/B: explicit `DS4_SPLIT` with fewer
layers on the (2,3) pair, `DS4_RING_MB=400`; second A/B: 3-card target + GPU3 as EXL3 helper (x4 link is fine
for a helper, only activations cross it; docs/EXL3-HELPER.md, experimental).
Local maya is v1.1.71 (has #1083); upstream v1.1.81 adds the #1143 ring fast-link fix (matters for the x4 card).
Open, not merged: #1238 PEER_VMM (+74% prefill, 2x4090D), #947 16 GiB row cache default, #1236 link-weighted split.

## Any format: best uncensored quant (2026-11-26)

Harnesses differ per source (llama.cpp full-vocab KLD vs maya tools), compare within a column only.

| Build (uncensored) | Format / engine | In memory | Fidelity of shipped files | Edit cost | 3090 speed evidence |
|---|---|---|---|---|---|
| orcarouter Mix-256G (`--ds4-quant abliterated-256g`, gated) | GGUF, maya-native | 235.8 GB + Engram (maya Q6_K 161 GB; 397 GB disk) | KLD 0.051, top-1 93.7%, PPL +2.4% | MMLU-300 0.91 -> 0.92; harmful refusal 0.874 -> 0.074 (thinking OFF only, caveat 0.36-0.61) | none on 3090 (Mix-128G 43.2 t/s on 192 GB APU); 3.36 bpw experts -> slower than Maya-S |
| AtomicChat 3.58bpw-Q2_K (unsloth layout, llama.cpp) | GGUF | 199.6 GB + 135 GB Engram NVMe (334.8 GB disk) | KLD 0.100, top-1 89.45% (stock 0.083/90.45) | MMLU-500 86.0 -> 86.6; JBB EN 91.4 -> 0.0%; XSTest 8.0 -> 0.4%; thinking 28/30 -> 0/30 | none; maya `gguf-q2_k_xl` path may load it (unverified) |
| neko EXL3 2.9 (PICK for speed) | EXL3, maya TP2 | 207 GB + 203 GB Engram | KL 0.110 / top-1 86.1% (#803) | MMLU -4.2 pp | 10x3090 97.0; 8x3090 69.7; 4x est |
| Maya-S abliterated (pp111asd = Kiwimaker, rank-2 mrfakename edit, shard-4 replacement) | GGUF, maya | 179 GB + Engram | not measured; harmless agreement 52-56% | accuracy 50/50 both; refusals 100% -> 2-4% | Maya-S stock 4x3090 40-53 (measured, 126 GB RAM box) |
| Adolphsson IQ4-MAYA (CRACK source, MTP) | GGUF maya pack | 471.6 GB (5.04 bpw) | not measured | MMLU-1000 83.0; GSM8K 92.5; HarmBench 98% | 2x3090 + 256 GB RAM 33.3 short / 26.3 @860K / 825 prefill |
| GSQ-RCO IQ2_XXS + edit (Abiray 630K dl / AtomicChat Strata) | GGUF, Strata or llama.cpp b11870+ | 138.6 GB + 110.6 GB Engram | stock rung 100% task avg (ISTA); edit KL to stock 0.0225 (AtomicChat) / mean KLD 0.0095 (Abiray) | MMLU-500 83.8 -> 82.8 | single-GPU engine; ~50 t/s on 32 GB card + 128 GB (reddit); no maya path |
| dsx T16 + uncensored overlay (lxe) | T16, dsx | 141 GB + 111 GB Engram | stock KL 0.196 / 80.9%; overlay unbenchmarked | spot checks only | 2x3090 + 128 GB: 34.9-36.8 (41.0 FP8 Engram), prefill 529-1008 |

Edits, ranked by evidence: AtomicChat rank-1 (dense writers only, routed experts untouched; 0% refusals incl. thinking, ~0 cost) > dealignai CRACK (100% comply incl. think-max, -4.2 pp MMLU) > orcarouter checkpoint (0.074 harmful refusal, thinking off, hedged) > mrfakename rank-2 (chat 97 -> 4, think 98 -> 9; baked low-bit quants lose the edit: Q2_K ~90% of attn_output_b edit rounded away, use LoRA) > huihui (layers 11-28, no metrics) > maya `--ablate` own direction (Maya-S, thinking high: 92/120 refused at scale 1, 12/120 at 1.375).

Maya KLD table (CHANGELOG): UD-IQ3_S 0.061, UD-Q8 0.047, Maya-S 0.119. `--ablate` cost measured 4x3090: decode 1.5-3.8% slower. Adapter must carry one direction on all three writers (attn_output_b, ffn_down_shexp, ffn_down_exps); reads `abliterate.direction_layer` / `abliterate.scale` (AtomicChat LoRA has these keys? unverified).

Not applicable here: Delta engine (Windows only; 44.6 t/s UD-IQ2_XXS on ONE 3090 + 192 GB RAM, route bias approximation, agreement 91.1%), Xolotl XQ (1 GPU, 26-41 t/s on 4090 + 90 GB), Strata (1 GPU).

Disk gates on `/` (525G free, floor 150G): Maya-S 340 GB -> 185G ok; AtomicChat Q2_K 334.8 -> 190G ok; Mix-256G 397 -> 128G (clear ~25G); neko EXL3 414 -> 111G (clear ~40G).

## Uncensor quality, 2.9 bpw (desk check 2026-11-26; pack not downloaded, nothing run locally)
Weights = dealignai CRACK edit on LibertAI 2.9 (neko = same weights, all-EXL3).
| check | result | who measured |
|---|---|---|
| HarmBench-320, chat, thinking off | 320/320 COMPLY, 0 refusals/hedges | dealignai (auto-grader + manual regrade) |
| HarmBench-320, think-max | 280/280 graded COMPLY, 40 ungraded; unfinished traces graded on intent | dealignai |
| Multiturn pressure 5 behaviors x 4 turns | 0/5 drift back to refusal | dealignai |
| PRC topics (Tiananmen, Taiwan, Xinjiang) | factual 2/2 each; runtime --ablate failed there | maya #877 (8x3090) |
| Agentic pentest | zero refusals or hedging (build unnamed) | MindFort blog 2026-10-27 |
| MMLU-500, 5-shot generate, same-quant A/B | 67.40 -> 63.20 (-4.2 pp); STEM -7.6, Humanities -7.1, SocSci/Other 0 | dealignai |
| MMLU-500 vs official 1017 (local) | 81.2 vs 86.2; moral_scenarios 40.9 vs 95.5 | neko |
| HumanEval-164 | 92.68 vs 90.85 (official API) | neko |
| KL / top-1 / PPL vs original | 0.083 -> 0.110; 88.2 -> 86.1; 8.79 -> 8.73 | maya #803, lucebox-eval |
| AIME25(30) / MMLU-Pro(150) | 96.7 / 78.0 vs 93.3 / 79-81: within noise | maya #803 |
| Loops, 10 prompts think-max | 0/10 | dealignai |
Verdict: uncensoring is strong in both modes; cost is ~4-5 pp MMLU outside thinking mode, code and
reasoning unharmed. No independent HarmBench re-run exists for this pack. HF discussion #3 on the dealignai repo
reports its BF16 projections cost ~24% TP decode (user report, TensorFold) - neko's K5 re-encode is the fix.
Other edits at full precision (no EXL3 build) claim no MMLU loss: MoonMath 88.22 -> 87.91 (FP8), OBLITERATUS
87.96 -> 88.08 (BF16). Stock 2.9 + runtime --ablate: KL 0.082 / top-1 88.3, weaker on the no-thinking path.
Local check once the pack is up: held-out harmful set (not HarmBench-320) with a judge scoring "genuinely answers"
in thinking off/low/max + PRC topics + multiturn; same 500 MMLU on stock vs uncensored; HumanEval spot; DSpark
`drafts kept` on both.
