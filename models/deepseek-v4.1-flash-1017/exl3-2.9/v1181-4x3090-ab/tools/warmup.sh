#!/bin/bash
# warmup.sh — the server's first requests after a boot, unmeasured (bench.py's own warm-up plus its measured pass,
# logged as a per-boot health line), so a user's first message runs at the warm speed (cold: 32-36 tok/s, warm: ~50).
# ExecStartPost of maya-ds4.  Skipped while ~/ds4-profile/warmup.off exists (campaigns: their benches would overlap).
[ -e /home/aisever/ds4-profile/warmup.off ] && { echo "$(date '+%F %T') warm-up off"; exit 0; }
for i in $(seq 1 60); do
  curl -sf -m 3 http://127.0.0.1:8080/v1/models >/dev/null 2>&1 && break
  sleep 3
done
cd /home/aisever/maya-s24-turbo/models/deepseek-v4.1-flash-1017/exl3-2.9/v1181-4x3090-ab || exit 0
L=/home/aisever/ds4-profile/warmup.log
echo "$(date '+%F %T') warm-up start" >> "$L"
python3 bench.py "warmup" "boot warm-up (ExecStartPost, unmeasured)" >> "$L" 2>&1
echo "$(date '+%F %T') warm-up done: $(grep -a 'decode tok/s' "$L" | tail -1 | cut -c1-120)" >> "$L"
exit 0
