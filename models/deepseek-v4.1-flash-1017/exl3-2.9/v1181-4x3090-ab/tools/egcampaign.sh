#!/bin/bash
# egcampaign.sh — C-C-K-K-C-C: the Engram issue-ahead build (perf/eg-ahead, MAYA_DS4_EG_AHEAD=1) against the served dd
# build (perf/defer-depth), both at the served 6x500K spec.  Each round: stop -> binary + stamp + worktree -> campaign.sh.
set -u
AB=/home/aisever/maya-s24-turbo/models/deepseek-v4.1-flash-1017/exl3-2.9/v1181-4x3090-ab
T=/home/aisever/maya-ds4-v1181
SPEC6="R1+MAYA_DS4_DSPARK_CUM=0.5+DS4_YOCO_FLOW=1+MAYA_DS4_AR2_DECODE=1+DS4_SPLIT=17_20_3@0+MAYA_DS4_DEFER_LANE=2+arg:--max-context=524288+arg:--parallel=6+MAYA_DS4_SLOT_CAP=32+MAYA_DS4_SLOT_RAM_GB=0.5+MAYA_DS4_SLOT_GB=64+MAYA_DS4_PREFIX_KEEP=10+MAYA_DS4_PREFIX_GB=4"
K="$SPEC6+MAYA_DS4_EG_AHEAD=1"
swap() {  # dd | eg
  sudo systemctl stop maya-ds4
  cd "$T" || exit 1
  if [ "$1" = dd ]; then
    cp build/maya-ds4.dd build/maya-ds4 && cp build/MAYA-BUILD.dd.json build/MAYA-BUILD.json && git checkout -q perf/defer-depth
  else
    cp build/maya-ds4.eg build/maya-ds4 && cp build/MAYA-BUILD.eg.json build/MAYA-BUILD.json && git checkout -q perf/eg-ahead
  fi || { echo "SWAP $1 FAILED"; exit 1; }
  echo "swap $1: binary $(sha256sum build/maya-ds4 | cut -c1-16) stamp-src $(python3 -c "import json;print(json.load(open('build/MAYA-BUILD.json'))['src'])") worktree $(git rev-parse --abbrev-ref HEAD) $(git rev-parse --short HEAD)"
}
echo "=== egcampaign start $(date +%H:%M:%S)"
for R in dd dd eg eg dd dd; do
  echo "=== EG ROUND $R $(date +%H:%M:%S)"
  swap $R
  if [ "$R" = eg ]; then bash "$AB/campaign.sh" "$K"; else bash "$AB/campaign.sh" "$SPEC6"; fi
done
echo "=== egcampaign done $(date +%H:%M:%S)"
