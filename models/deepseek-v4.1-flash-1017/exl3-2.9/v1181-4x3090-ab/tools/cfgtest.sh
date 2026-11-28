#!/bin/bash
# cfgtest.sh <label> [+TERM...] : the SPEC1M config plus extra mkconfig terms, the server up, bench + decode matrix
# (SAMPLES=4) + the per-request lane share from the engine log.  Server may be up (restart).
set -u
LABEL=${1:?label}; shift
EXTRA="$*"
AB=/home/aisever/maya-s24-turbo/models/deepseek-v4.1-flash-1017/exl3-2.9/v1181-4x3090-ab
CFG=/home/aisever/maya-ds4-v1181/dsv41-uncens-4x3090.json
ELOG=/home/aisever/maya-ds4-v1181/dsv41-uncens-4x3090.log
PY=/home/aisever/project-maya/.venv/bin/python
SPEC="R1+MAYA_DS4_DSPARK_CUM=0.5+DS4_YOCO_FLOW=1+MAYA_DS4_AR2_DECODE=1+DS4_SPLIT=17_20_3@0+MAYA_DS4_DEFER_LANE=2+arg:--max-context=1048576+arg:--parallel=1+MAYA_DS4_SLOT_CAP=32+MAYA_DS4_SLOT_RAM_GB=3.5+MAYA_DS4_SLOT_GB=64+MAYA_DS4_PREFIX_KEEP=10+MAYA_DS4_PREFIX_GB=4${EXTRA:+$EXTRA}"
cd $AB || exit 1
python3 mkconfig.py "$SPEC" $CFG || exit 1
python3 -c "import json; c=json.load(open('$CFG')); a=c['args']; print('config:', a[a.index('--max-context')+1], 'parallel', a[a.index('--parallel')+1], {k:v for k,v in c.get('env',{}).items() if 'RECENT' in k or 'SETTLE' in k or 'CACHE_THREADS' in k or 'FIT' in k or 'SPARE' in k})"
N0=$(wc -l < "$ELOG")
date; sudo systemctl restart maya-ds4
for i in $(seq 1 90); do curl -s -m 3 http://127.0.0.1:8080/v1/models 2>/dev/null | grep -q '"id"' && break; sleep 4; done
if ! curl -s -m 3 http://127.0.0.1:8080/v1/models | grep -q '"id"'; then
  echo "BOOT FAILED"; tail -n +$N0 "$ELOG" | grep -a -i "error\|cannot\|not enough\|fail" | tail -8 | cut -c1-240; exit 1
fi
echo "up after ~$((i*4)) s: $(date +%H:%M:%S); BOOT FAIL lines in this boot: $(tail -n +$N0 "$ELOG" | grep -a -c 'BOOT FAIL')"
tail -n +$N0 "$ELOG" | grep -a "weights .* experts .* caches\|RAM conversation budget\|shared start(s) kept" | cut -c1-200
echo "--- bench.py"
"$PY" bench.py "$LABEL" 2>&1 | tail -1
echo "--- decode matrix (SAMPLES=4)"
SAMPLES=4 "$PY" /home/aisever/ds4-profile/decode_matrix.py 2>&1 | grep -a "normal\|greedy" | cut -c1-120
echo "--- per-request lane share (400-token requests since the matrix began): tok/s lane%"
grep -a "maya ds4 serve: prompt" "$ELOG" | tail -n 34 | python3 -c "
import sys,re
out=[]
for l in sys.stdin:
    m=re.search(r'400 generated in [0-9]+ ms \(([\d.]+) tok/s\); CPU lane ([\d.]+)%', l)
    if m: out.append(f'{float(m.group(1)):5.1f}/{m.group(2)}%')
lab=['B n','B g','pr n1','pr n2','pr n3','pr n4','pr g1','pr g2','pr g3','pr g4','co n1','co n2','co n3','co n4','co g1','co g2','co g3','co g4','js n1','js n2','js n3','js n4','js g1','js g2','js g3','js g4','tb n1','tb n2','tb n3','tb n4','tb g1','tb g2','tb g3','tb g4']
print(' '.join(f'{a}={b}' for a,b in zip(lab,out[-34:])))
"
echo "=== $LABEL done $(date +%H:%M:%S)"
