#!/bin/bash
# phaseA.sh — config-level candidates on the served 6x500K layout, one variable at a time, C-K-C:
#   A1  K5 dense overlay      : overlay.py set k5=0/0/1/1/0/0, campaign.sh with the ONE served spec each round
#   A2  MAYA_DS4_DRAFT_COST=1 : campaign.sh rounds C,C,K,K,C,C (single-stream bench), then C-K-C of conc.py 6 story
# Log: ~/ds4-profile/phaseA.out ; benches: results.jsonl (round label = the spec), conc.log (tags A2-ctl / A2-dc)
set -u
AB=/home/aisever/maya-s24-turbo/models/deepseek-v4.1-flash-1017/exl3-2.9/v1181-4x3090-ab
PY=/home/aisever/vllm-env/bin/python
CFG=/home/aisever/maya-ds4-v1181/dsv41-uncens-4x3090.json
SPEC6="R1+MAYA_DS4_DSPARK_CUM=0.5+DS4_YOCO_FLOW=1+MAYA_DS4_AR2_DECODE=1+DS4_SPLIT=17_20_3@0+MAYA_DS4_DEFER_LANE=2+arg:--max-context=524288+arg:--parallel=6+MAYA_DS4_SLOT_CAP=32+MAYA_DS4_SLOT_RAM_GB=0.5+MAYA_DS4_SLOT_GB=64+MAYA_DS4_PREFIX_KEEP=10+MAYA_DS4_PREFIX_GB=4"
K="$SPEC6+MAYA_DS4_DRAFT_COST=1"
wait_ready() { for i in $(seq 1 180); do curl -s -m 3 http://127.0.0.1:8080/v1/models >/dev/null 2>&1 && return 0; sleep 5; done; return 1; }
conc_round() {  # $1 spec, $2 tag
  (cd "$AB" && python3 mkconfig.py "$1" "$CFG" > /dev/null) || return 1
  sudo systemctl restart maya-ds4; wait_ready || { echo "[$2] BOOT FAIL"; return 1; }
  sleep 3
  for r in 1 2; do "$PY" /home/aisever/ds4-profile/conc.py 6 story "$2"; done
  "$PY" /home/aisever/ds4-profile/conc.py 1 story "$2"
}
echo "=== phaseA start $(date +%H:%M:%S)"
echo "--- A1 K5 overlay C-C-K-K-C-C"
for R in k5=0 k5=0 k5=1 k5=1 k5=0 k5=0; do
  echo "A1 OVERLAY ROUND $R $(date +%H:%M:%S)"
  python3 /home/aisever/ds4-profile/overlay.py set $R || { echo "OVERLAY SWITCH FAILED"; exit 1; }
  bash "$AB/campaign.sh" "$SPEC6"
done
echo "--- A2 DRAFT_COST single-stream C-C-K-K-C-C"
python3 /home/aisever/ds4-profile/overlay.py set k5=0
bash "$AB/campaign.sh" "$SPEC6,$SPEC6,$K,$K,$SPEC6,$SPEC6"
echo "--- A2 DRAFT_COST concurrency C-K-C (conc.py 6 story x2, then 1)"
conc_round "$SPEC6" A2-ctl
conc_round "$K" A2-dc
conc_round "$SPEC6" A2-ctl
echo "--- restore the served config"
(cd "$AB" && python3 mkconfig.py "$SPEC6" "$CFG" > /dev/null) && sudo systemctl restart maya-ds4 && wait_ready && echo "restored, up $(date +%H:%M:%S)"
echo "=== phaseA done $(date +%H:%M:%S)"
