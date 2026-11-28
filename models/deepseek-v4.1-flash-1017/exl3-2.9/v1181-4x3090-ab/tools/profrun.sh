#!/bin/bash
# profrun.sh: per-content expert profiles from the corpora with `--profile-run` (the engine standalone, the
# server must be STOPPED), then the mixed profile.  Inner script of the root transient unit ds4-prof:
#   sudo systemd-run --unit=ds4-prof -p MemoryMax=220G --wait --collect --setenv=HOME=/home/aisever /bin/bash ~/ds4-profile/profrun.sh
# Writes ~/ds4-profile/prof/<name>.bin (+ .log), mixed.bin.  The pack's own profile is never written back.
set -u
S=/home/aisever/ds4-profile
W=/home/aisever/maya-ds4-v1181
PACK=/home/aisever/models/DeepSeek-V4.1-Flash-1017-EXL3-2.9bpw-UNCENSORED/maya-ds4
C=/home/aisever/.hermes/cache/scratch/corpus
OUT=$S/prof
mkdir -p $OUT
export LD_LIBRARY_PATH=/usr/local/cuda-13.4/lib64:/usr/local/cuda-13.4/targets/x86_64-linux/lib
export MAYA_DS4_DSPARK_CUM=0.5 DS4_CACHE_THREADS=4 MAYA_DS4_Q8_BATCH=1 DS4_SLOT_KEEP=1 DS4_ENGRAM_CACHE_MB=16384
export DS4_REQUIRE_ALL_RAM=1 DS4_DSPARK_SAMPLE=1 DS4_YOCO_FLOW=1 DS4_SPLIT=17,20,3@0 MAYA_DS4_AR2_DECODE=1 MAYA_DS4_DEFER_LANE=2
ARGS="--pack $PACK --tp 2 --dspark on --dspark-conf 0.35 --prefill-chunk 8192 --threads on --mmap-experts off --layer-split auto --gpus 0,1,2,3"
cd $W || exit 1
for name in ${NAMES:-prose code json table}; do
  t0=$(date +%s)
  $W/build/maya-ds4 $ARGS --max-context 131072 --parallel 1 --profile-readonly \
    --profile-run $C/$name.ids --profile-out $OUT/$name.bin > $OUT/$name.log 2>&1
  rc=$?
  echo "[$name] rc=$rc $(( $(date +%s) - t0 )) s: $(grep -a '^profile-run:' $OUT/$name.log | cut -c1-150)"
  grep -a -i "maya-ds4: \|error" $OUT/$name.log | grep -v "^ds4: build" | head -3 | cut -c1-160
done
ls -la $OUT/*.bin | awk '{print $5, $9}'
chown -R aisever:aisever $OUT
