#!/bin/bash
# One standalone engine run of the parity harness's config (the server's args/env), a prompt in one piece, no
# generation; the last row of logits dumped (DS4_DUMP_LAST).  usage: run1.sh <short|8k|40k> <0|1 WIN_PIPE> <tag>
# (run as a root transient unit: perf paranoid=4; MemoryMax=220G)
set -u
S=/home/aisever/ds4-profile
NEW=${ENGINE:-/home/aisever/maya-ds4-v1181/build/maya-ds4}
PACK=/home/aisever/models/DeepSeek-V4.1-Flash-1017-EXL3-2.9bpw-UNCENSORED/maya-ds4
ARGS="--pack $PACK --max-context 262144 --tp 2 --dspark on --dspark-conf 0.35 --prefill-chunk 8192 --threads on --mmap-experts off --layer-split auto --gpus 0,1,2,3"
export LD_LIBRARY_PATH=/usr/local/cuda-13.4/lib64:/usr/local/cuda-13.4/targets/x86_64-linux/lib
export MAYA_DS4_DSPARK_CUM=0.5 DS4_CACHE_THREADS=4 MAYA_DS4_Q8_BATCH=1 MAYA_DS4_SLOT_KEEP=1 DS4_ENGRAM_CACHE_MB=16384
export DS4_REQUIRE_ALL_RAM=1 DS4_DSPARK_SAMPLE=1 DS4_YOCO_FLOW=1 DS4_SPLIT=17,20,3@0 MAYA_DS4_AR2_DECODE=1
cd /home/aisever/maya-ds4-v1181 || exit 1
W=$1; FLAG=$2; TAG=$3
case $W in short) IDS=ids-decode.txt; NW=27;; 8k) IDS=ids-prefill.txt; NW=8483;; 40k) IDS=ids-parity-40k.txt; NW=42415;; 240) IDS=ids-240.txt; NW=240;; 480) IDS=ids-480.txt; NW=480;; 960) IDS=ids-960.txt; NW=960;; esac
base=/home/aisever/ds4-profile/rd-$TAG-$W-$FLAG; rm -f "$base".*; mkdir -p "$base.d"
t0=$(date +%s)
timeout -s KILL ${TMO:-400} env MAYA_DS4_DEFER_LANE=$FLAG DS4_DUMP_LAST="$base.d/last" "$NEW" $ARGS --ids @"$S/$IDS" --window "$NW" --n ${N:-0} --verbose > "$base.log" 2>&1
rc=$?
f=$(ls "$base.d"/last.* 2>/dev/null | head -1)
echo "$W flag=$FLAG rc=$rc logits=$(stat -c %s "$f" 2>/dev/null) sha=$(sha256sum "$f" 2>/dev/null | cut -c1-16) $(( $(date +%s) - t0 ))s"
grep -a "pipeline\|stall\|^prompt:\|maya-ds4: " "$base.log" | cut -c1-200
