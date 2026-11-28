#!/bin/bash
# phaseB1b.sh — the sharp parity gate of the Engram issue-ahead build (the drafter argmaxes: run-to-run deterministic),
# with the server stopped; then dd back in place and the server up.
set -u
T=/home/aisever/maya-ds4-v1181
S=/home/aisever/ds4-profile
cd "$T" || exit 1
sudo systemctl stop maya-ds4
cp build/maya-ds4.eg build/maya-ds4 && cp build/MAYA-BUILD.eg.json build/MAYA-BUILD.json && git checkout -q perf/eg-ahead
echo "=== det parity start $(date +%H:%M:%S) binary $(sha256sum build/maya-ds4 | cut -c1-16) worktree $(git rev-parse --abbrev-ref HEAD)"
sudo systemd-run --unit=ds4-parity2 -p MemoryMax=220G --wait --collect --setenv=HOME=/home/aisever --working-directory="$T" /bin/bash "$S/egparitydet.sh"
sudo journalctl -u ds4-parity2 --no-pager --since "-15 min" 2>/dev/null | grep -a "run [0-9]\|identical\|DIFFER\|first diff\|Engram per token" | cut -c1-160
sudo chown -R aisever:aisever "$S"
echo "--- dd back in place, server up"
cp build/maya-ds4.dd build/maya-ds4 && cp build/MAYA-BUILD.dd.json build/MAYA-BUILD.json && git checkout -q perf/defer-depth
sudo systemctl start maya-ds4
for i in $(seq 1 60); do curl -sf -m 3 http://127.0.0.1:8080/v1/models >/dev/null 2>&1 && break; sleep 3; done
echo "=== det parity done $(date +%H:%M:%S) server $(systemctl is-active maya-ds4) worktree $(git rev-parse --abbrev-ref HEAD) binary $(sha256sum build/maya-ds4 | cut -c1-16)"
