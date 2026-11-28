#!/bin/bash
# nsys profiles of maya-ds4 v1.1.81 standalone (same args/env as maya-ds4.service), then the server back.
set -u
cd /home/aisever/maya-ds4-v1181
export LD_LIBRARY_PATH=/usr/local/cuda-13.4/lib64:/usr/local/cuda-13.4/targets/x86_64-linux/lib
export MAYA_DS4_DSPARK_CUM=0.5 DS4_CACHE_THREADS=4 MAYA_DS4_Q8_BATCH=1 MAYA_DS4_SLOT_KEEP=1 DS4_ENGRAM_CACHE_MB=16384
export MAYA_DS4_DEFER_LANE=2
export DS4_REQUIRE_ALL_RAM=1 DS4_DSPARK_SAMPLE=1 DS4_YOCO_FLOW=1 DS4_SPLIT=17,20,3@0 MAYA_DS4_AR2_DECODE=1
PACK=/home/aisever/models/DeepSeek-V4.1-Flash-1017-EXL3-2.9bpw-UNCENSORED/maya-ds4
ARGS="--pack $PACK --max-context 262144 --tp 2 --dspark on --dspark-conf 0.35 --prefill-chunk 8192 --threads on --mmap-experts off --layer-split auto --gpus 0,1,2,3"
OUT=/home/aisever/ds4-profile
NS="nsys profile --force-overwrite true -t cuda,osrt,nvtx --sample=cpu --cpuctxsw=process-tree"

echo "=== $(date) stopping maya-ds4 ==="
systemctl stop maya-ds4
sleep 3
echo "=== $(date) decode profile start (3000 tokens, DSpark, round log) ==="
DS4_ROUND_LOG=$OUT/rounds-decode.tsv $NS --delay 60 --duration 300 -o $OUT/decode3 build/maya-ds4 $ARGS --ids @$OUT/ids-decode.txt --n 3000 --verbose > $OUT/decode3.stdout 2>&1
echo "decode: engine/nsys exit $? at $(date)"
nsys export --type sqlite --force-overwrite true -o $OUT/decode3.sqlite $OUT/decode3.nsys-rep > $OUT/decode3.export.log 2>&1; echo "export rc=$? at $(date)"
chown -R aisever:aisever $OUT
chown -R aisever:aisever $OUT
echo "=== $(date) restarting maya-ds4 ==="
systemctl start maya-ds4
echo "=== $(date) done; reports: $(ls -la $OUT/*.nsys-rep 2>/dev/null | awk '{print $5, $9}' | tr '\n' ' ') ==="
