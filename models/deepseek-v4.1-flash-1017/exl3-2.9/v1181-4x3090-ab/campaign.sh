#!/usr/bin/env bash
# A/B campaign: upstream maya v1.1.81 maya-ds4 on 4x3090, dealignai EXL3 2.9bpw UNCENSORED.
# Each round: write config -> restart unit -> wait for :8080 -> bench -> append results.jsonl
set -u
AB=/home/aisever/maya-s24-turbo/models/deepseek-v4.1-flash-1017/exl3-2.9/v1181-4x3090-ab
TREE=/home/aisever/maya-ds4-v1181
CFG=$TREE/dsv41-uncens-4x3090.json
LOG=$TREE/dsv41-uncens-4x3090.log
UNIT_SRC=$AB/maya-ds4.service.v1181
ROUNDS="${1:-R0,R1,R2,R3,R4,R5,R6}"
echo "=== $(date) campaign start: rounds $ROUNDS ==="

# 0. wait for the build to finish (max 40 min)
for i in $(seq 1 160); do
  if ! systemctl is-active --quiet maya-ds4-build-1181 && [ -x $TREE/build/maya-ds4 ]; then break; fi
  sleep 15
done
if [ ! -x $TREE/build/maya-ds4 ]; then echo "BUILD MISSING - abort"; tail -5 ~/ds4-v1181-build.log; exit 1; fi
echo "engine: $(ls -la $TREE/build/maya-ds4 | awk '{print $5, $6, $7, $8}')"; cat $TREE/build/MAYA-BUILD.json | tr -d '\n' | cut -c1-300; echo

# 1. install the v1.1.81 unit once (backup of the fork unit = ~/maya-glm3/maya-ds4.service.staging)
cmp -s $UNIT_SRC /etc/systemd/system/maya-ds4.service || { sudo cp $UNIT_SRC /etc/systemd/system/maya-ds4.service && sudo systemctl daemon-reload && echo "unit installed"; }

wait_ready() {  # up to 15 min for the engine to load 147G into RAM and bind :8080
  for i in $(seq 1 180); do
    if curl -s -m 3 http://127.0.0.1:8080/v1/models >/dev/null 2>&1; then return 0; fi
    sleep 5
  done
  return 1
}

for R in ${ROUNDS//,/ }; do
  echo "=== $(date) round $R ==="
  python3 $AB/mkconfig.py "$R" "$CFG" || { echo "config write failed"; exit 1; }
  sudo systemctl restart maya-ds4
  if wait_ready; then
    sleep 5
    PORT=8080 ENGINE_LOG=$LOG python3 $AB/bench.py "$R" "$(python3 $AB/mkconfig.py "$R" --describe)"
  else
    echo "[$R] BOOT FAIL"; tail -15 $LOG | cut -c1-200
    echo "{\"round\":\"$R\",\"boot_fail\":true}" >> $AB/results.jsonl
  fi
done
echo "=== $(date) campaign done ==="
