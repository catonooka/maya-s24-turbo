#!/bin/bash
# final1m.sh — serve 1M x 1 in VRAM (one conversation, --max-context 1048576) + 3.5 GB DRAM parked tier (~3.8M tokens)
# + 10 harness prefixes (now on disk too); verify: layout, bench, decode matrix, needle 300K + prefix + park/take-back.
set -u
AB=/home/aisever/maya-s24-turbo/models/deepseek-v4.1-flash-1017/exl3-2.9/v1181-4x3090-ab
CFG=/home/aisever/maya-ds4-v1181/dsv41-uncens-4x3090.json
ELOG=/home/aisever/maya-ds4-v1181/dsv41-uncens-4x3090.log
PY=/home/aisever/vllm-env/bin/python
SPEC="R1+MAYA_DS4_DSPARK_CUM=0.5+DS4_YOCO_FLOW=1+MAYA_DS4_AR2_DECODE=1+DS4_SPLIT=17_20_3@0+MAYA_DS4_DEFER_LANE=2+arg:--max-context=1048576+arg:--parallel=1+MAYA_DS4_SLOT_CAP=32+MAYA_DS4_SLOT_RAM_GB=3.5+MAYA_DS4_SLOT_GB=64+MAYA_DS4_PREFIX_KEEP=10+MAYA_DS4_PREFIX_GB=4"
cd "$AB" || exit 1
python3 mkconfig.py "$SPEC" "$CFG" > /dev/null
python3 -c "import json; c=json.load(open('$CFG')); a=c['args']; print('config:', a[a.index('--max-context')+1], 'parallel', a[a.index('--parallel')+1], {k:v for k,v in c.get('env',{}).items() if 'SLOT' in k or 'PREFIX' in k})"
N0=$(wc -l < "$ELOG")
date; sudo systemctl restart maya-ds4
for i in $(seq 1 90); do curl -s -m 3 http://127.0.0.1:8080/v1/models 2>/dev/null | grep -q '"id"' && break; sleep 4; done
if ! curl -s -m 3 http://127.0.0.1:8080/v1/models | grep -q '"id"'; then
  echo "BOOT FAILED"; tail -n +$N0 "$ELOG" | grep -a -i "error\\|cannot\\|not enough\\|fail" | tail -8 | cut -c1-240; exit 1
fi
echo "up after ~$((i*4)) s: $(date +%H:%M:%S); BOOT FAIL lines in this boot: $(tail -n +$N0 "$ELOG" | grep -a -c 'BOOT FAIL')"
tail -n +$N0 "$ELOG" | grep -a "ready: \|weights .* experts .* caches\|--parallel [0-9]: \|RAM conversation budget\|shared start(s) kept\|conversation(s) kept" | cut -c1-230
echo "--- bench.py (standard decode / prefill)"
"$PY" bench.py final1m 2>&1 | tail -1
echo "--- decode matrix (prose / code / json / table, normal vs greedy)"
"$PY" /home/aisever/ds4-profile/decode_matrix.py 2>&1 | tail -8
echo "--- concurrency at parallel 1 (two requests: queued or together?)"
"$PY" /home/aisever/ds4-profile/conc.py 2 story F1M 2>&1 | tail -1 | cut -c1-240
echo "--- context / prefix / park verification"
"$PY" /home/aisever/ds4-profile/ctx1m_test.py 2>&1 | grep -v "advertised\\|CUDA"
echo "=== final1m done $(date +%H:%M:%S)"
