#!/bin/bash
# Greedy parity gate: the engine's generated token ids for a fixed prompt (greedy), to compare between builds.
# (the deterministic variant: DS4_DSPARK_SAMPLE=0, the drafter argmaxes) usage: parity_det.sh [short|8k|40k]   (needs the GPUs: stop maya-ds4 first; run as a transient unit, the engine takes 147G RAM)
set -u
W=${1:-short}
IDS=/home/aisever/ds4-profile/ids-decode.txt
[ "$W" = "8k" ] && IDS=/home/aisever/ds4-profile/ids-prefill.txt
[ "$W" = "40k" ] && IDS=/home/aisever/ds4-profile/ids-parity-40k.txt
export LD_LIBRARY_PATH=/usr/local/cuda-13.4/lib64:/usr/local/cuda-13.4/targets/x86_64-linux/lib
export MAYA_DS4_DSPARK_CUM=0.5 DS4_CACHE_THREADS=4 MAYA_DS4_Q8_BATCH=1 MAYA_DS4_SLOT_KEEP=1 DS4_ENGRAM_CACHE_MB=16384
export DS4_REQUIRE_ALL_RAM=1 DS4_DSPARK_SAMPLE=0 DS4_YOCO_FLOW=1 DS4_SPLIT=17,20,3@0 MAYA_DS4_AR2_DECODE=1
PACK=/home/aisever/models/DeepSeek-V4.1-Flash-1017-EXL3-2.9bpw-UNCENSORED/maya-ds4
ARGS="--pack $PACK --max-context 262144 --tp 2 --dspark on --dspark-conf 0.35 --prefill-chunk 8192 --threads on --mmap-experts off --layer-split auto --gpus 0,1,2,3"
ENGINE=${ENGINE:-/home/aisever/maya-ds4-v1181/build/maya-ds4}
OUT=${OUT:-/home/aisever/ds4-profile/parity-det-$W-$(basename "$ENGINE").log}
cd "$(dirname "$ENGINE")/.." || exit 1
"$ENGINE" $ARGS --ids @$IDS --n 96 --temperature 0 --verbose > "$OUT" 2>&1
echo "exit $? log $OUT"
grep -a -E "^[0-9][0-9,]*" "$OUT" | tail -1 | grep -o -E "^[0-9][0-9,]*" | sed 's/,$//' > "$OUT.ids"   # (the ids' run at the start of the line; flat pattern: a nested one misses long lines)
echo >> "$OUT.ids"
echo "ids sha256: $(sha256sum < "$OUT.ids" | cut -c1-16)  n=$(tr ',' '\n' < "$OUT.ids" | grep -c .)  prompt: $(grep -a -m1 '^prompt:' "$OUT" | cut -c1-90)"
head -c 200 "$OUT.ids"; echo
