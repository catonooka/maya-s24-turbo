#!/bin/bash
# profinstall.sh <profile.bin> <label>: an expert profile into the pack, the server up, bench + decode matrix
# (SAMPLES=4) + the per-request expert-cache hit lines of the matrix from the engine log.  Server may be up (restart).
set -u
P=${1:?profile.bin}; LABEL=${2:-profmix}
S=/home/aisever/ds4-profile
AB=/home/aisever/maya-s24-turbo/models/deepseek-v4.1-flash-1017/exl3-2.9/v1181-4x3090-ab
PACK=/home/aisever/models/DeepSeek-V4.1-Flash-1017-EXL3-2.9bpw-UNCENSORED/maya-ds4
ELOG=/home/aisever/maya-ds4-v1181/dsv41-uncens-4x3090.log
PY=/home/aisever/project-maya/.venv/bin/python
cd $AB || exit 1
sudo systemctl stop maya-ds4; sleep 2
cp -p $PACK/expert-profile.bin $S/prof/served-before-$LABEL.bin
cp $P $PACK/expert-profile.bin && echo "profile: $(basename $P) -> pack ($(stat -c %s $PACK/expert-profile.bin) bytes)"
N0=$(wc -l < "$ELOG")
date; sudo systemctl start maya-ds4
for i in $(seq 1 90); do curl -s -m 3 http://127.0.0.1:8080/v1/models 2>/dev/null | grep -q '"id"' && break; sleep 4; done
if ! curl -s -m 3 http://127.0.0.1:8080/v1/models | grep -q '"id"'; then
  echo "BOOT FAILED"; tail -n +$N0 "$ELOG" | grep -a -i "error\|cannot\|not enough\|fail" | tail -8 | cut -c1-240; exit 1
fi
echo "up after ~$((i*4)) s: $(date +%H:%M:%S); BOOT FAIL lines in this boot: $(tail -n +$N0 "$ELOG" | grep -a -c 'BOOT FAIL')"
tail -n +$N0 "$ELOG" | grep -a "weights .* experts .* caches\|RAM conversation budget\|shared start(s) kept\|conversation(s) kept" | cut -c1-230
echo "--- bench.py"
"$PY" bench.py "$LABEL" 2>&1 | tail -1
echo "--- decode matrix (SAMPLES=4)"
N1=$(wc -l < "$ELOG"); T1=$(date +%H:%M:%S)
SAMPLES=4 "$PY" $S/decode_matrix.py 2>&1 | grep -a "normal\|greedy" | cut -c1-120
echo "--- per-request expert cache hit (journal, since the matrix began): time tok/s hit% n"
sudo journalctl -u maya-ds4 --since "$T1" --no-pager 2>/dev/null | grep -a "expert cache" | sed -E 's/^[A-Za-z]+ [0-9]+ ([0-9:]+) [0-9]+ \[maya\] (done|answering): ([0-9]+) tokens in [0-9]+ s \(([0-9.]+) tok\/s\).*expert cache ([0-9.]+)% hit.*/\1 \3 \5% n=\2/' | awk '$4!="n=16"' | paste - - - | cut -c1-120
echo "=== $LABEL done $(date +%H:%M:%S)"
