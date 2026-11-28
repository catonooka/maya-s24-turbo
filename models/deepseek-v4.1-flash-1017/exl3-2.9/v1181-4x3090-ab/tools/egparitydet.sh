#!/bin/bash
# egparitydet.sh — the sharp parity gate for the Engram issue-ahead: the drafter argmaxes (DS4_DSPARK_SAMPLE=0), so
# the generation is the same run to run; the eg build's greedy ids with MAYA_DS4_EG_AHEAD 0, 0, 1, 1: all four equal.
set -u
S=/home/aisever/ds4-profile
export LD_LIBRARY_PATH=/usr/local/cuda-13.4/lib64:/usr/local/cuda-13.4/targets/x86_64-linux/lib
cd /home/aisever/maya-ds4-v1181 || exit 1
n=${n:-0}
for F in 0 0 1 1; do
  n=$((n + 1))
  OUT=$S/parity-det-eg-$n.log MAYA_DS4_EG_AHEAD=$F MAYA_DS4_DEFER_LANE=2 bash $S/parity_det.sh short
done
echo "=== the four ids lines (flag 0, 0, 1, 1)"
for i in 1 2 3 4; do echo "run $i: $(sha256sum < $S/parity-det-eg-$i.log.ids | cut -c1-16) $(cut -c1-40 $S/parity-det-eg-$i.log.ids)"; done
cmp -s $S/parity-det-eg-1.log.ids $S/parity-det-eg-2.log.ids && echo "OFF vs OFF: identical" || echo "OFF vs OFF: DIFFER (not deterministic even with argmax drafts)"
cmp -s $S/parity-det-eg-1.log.ids $S/parity-det-eg-3.log.ids && echo "OFF vs ON: identical" || { echo "OFF vs ON: DIFFER"; paste -d' ' <(tr ',' '\n' < $S/parity-det-eg-1.log.ids) <(tr ',' '\n' < $S/parity-det-eg-3.log.ids) | awk '$1!=$2{print "first diff at token", NR, $1, $2; exit}'; }
cmp -s $S/parity-det-eg-3.log.ids $S/parity-det-eg-4.log.ids && echo "ON vs ON: identical" || echo "ON vs ON: DIFFER"
grep -a -h "Engram per token" $S/parity-det-eg-1.log $S/parity-det-eg-3.log | cut -c1-150
