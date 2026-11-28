#!/bin/bash
# egparity.sh — the eg build's greedy ids (96 tokens from ids-decode.txt) with MAYA_DS4_EG_AHEAD 0 and 1: identical or a bug.
set -u
S=/home/aisever/ds4-profile
export LD_LIBRARY_PATH=/usr/local/cuda-13.4/lib64:/usr/local/cuda-13.4/targets/x86_64-linux/lib
cd /home/aisever/maya-ds4-v1181 || exit 1
for F in 0 1; do
  OUT=$S/parity-eg-$F.log MAYA_DS4_EG_AHEAD=$F MAYA_DS4_DEFER_LANE=2 bash $S/parity.sh short
done
echo "=== the ids of flag 0 against flag 1"
if cmp -s $S/parity-eg-0.log.ids $S/parity-eg-1.log.ids; then echo "IDS IDENTICAL"; else echo "IDS DIFFER"; paste -d' ' <(tr ',' '\n' < $S/parity-eg-0.log.ids) <(tr ',' '\n' < $S/parity-eg-1.log.ids) | awk '$1!=$2{print "first diff at token", NR, $1, $2; exit}'; fi
grep -a -h "Engram per token\|eg_pf\|read ahead" $S/parity-eg-1.log | head -3 | cut -c1-200
