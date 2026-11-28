#!/bin/bash
# ctx1m.sh — boot the 1M-context + tier config, measure decode/prefill, run the context/prefix/park verification.
set -u
AB=/home/aisever/maya-s24-turbo/models/deepseek-v4.1-flash-1017/exl3-2.9/v1181-4x3090-ab
CFG=/home/aisever/maya-ds4-v1181/dsv41-uncens-4x3090.json
ELOG=/home/aisever/maya-ds4-v1181/dsv41-uncens-4x3090.log
PY=/home/aisever/vllm-env/bin/python
SPEC="R1+MAYA_DS4_DSPARK_CUM=0.5+DS4_YOCO_FLOW=1+MAYA_DS4_AR2_DECODE=1+DS4_SPLIT=17_20_3@0+MAYA_DS4_DEFER_LANE=2+arg:--max-context=1048576+MAYA_DS4_SLOT_CAP=32+MAYA_DS4_SLOT_RAM_GB=8+MAYA_DS4_SLOT_GB=64+MAYA_DS4_PREFIX_KEEP=10+MAYA_DS4_PREFIX_GB=4"
cd "$AB" || exit 1
python3 mkconfig.py "$SPEC" "$CFG" | cut -c1-400
python3 -c "import json; a=json.load(open('$CFG'))['args']; i=a.index('--max-context'); print('config max-context', a[i+1])"
N0=$(wc -l < "$ELOG")
date; sudo systemctl restart maya-ds4
for i in $(seq 1 90); do curl -s -m 3 http://127.0.0.1:8080/v1/models 2>/dev/null | grep -q '"id"' && break; sleep 4; done
if ! curl -s -m 3 http://127.0.0.1:8080/v1/models | grep -q '"id"'; then
  echo "BOOT FAILED after $((i*4)) s"; tail -n +$N0 "$ELOG" | grep -a -i "error\|cannot\|not enough\|reserve\|fail" | tail -8 | cut -c1-240; exit 1
fi
echo "server up after ~$((i*4)) s: $(date +%H:%M:%S)"
tail -n +$N0 "$ELOG" | grep -a "ready: \|weights .* experts .* caches\|free with everything\|ds4 slots\|shared start\|prefix" | cut -c1-230
echo "--- shortbench (decode)"
"$PY" shortbench.py ctx1m 2>&1 | tail -6
echo "--- bench.py prefill"
"$PY" bench.py ctx1m 2>&1 | tail -2
echo "--- context / prefix / park verification"
"$PY" /home/aisever/ds4-profile/ctx1m_test.py 2>&1
echo "=== ctx1m done $(date +%H:%M:%S)"
