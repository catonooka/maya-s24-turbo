#!/bin/bash
# phaseB2.sh — harness prefixes on disk (branch perf/prefix-files): branch + patch + build, boot 1 (the prefix asked once:
# kept in RAM and on disk), restart -> boot 2 (the start loaded from disk), the same prefix again -> took back in ~0.2 s;
# bench.py once.  Leaves the pf build + SPEC6 running.
set -u
T=/home/aisever/maya-ds4-v1181
S=/home/aisever/ds4-profile
AB=/home/aisever/maya-s24-turbo/models/deepseek-v4.1-flash-1017/exl3-2.9/v1181-4x3090-ab
PACK=/home/aisever/models/DeepSeek-V4.1-Flash-1017-EXL3-2.9bpw-UNCENSORED
cd "$T" || exit 1
echo "=== phaseB2 start $(date +%H:%M:%S) on $(git rev-parse --abbrev-ref HEAD) $(git rev-parse --short HEAD)"
git branch -f perf/prefix-files perf/defer-depth && git checkout -q perf/prefix-files || { echo "CHECKOUT FAILED"; exit 1; }
python3 /home/aisever/.hermes/cache/scratch/prefix_files_patch.py || { echo "PATCH FAILED"; git checkout -q perf/defer-depth; exit 1; }
git add src/ds4/ds4_main.cpp
git commit -q -m "Shared starts on disk: the kept system-prompt starts written in the slots' form and loaded at boot (MAYA_DS4_PREFIX_DIR or <pack>/prefixes)" || { echo "COMMIT FAILED"; exit 1; }
echo "committed $(git rev-parse --short HEAD): $(git show --stat --format= HEAD | tail -1)"
echo "--- stop the server, build"
sudo systemctl stop maya-ds4
sudo systemctl reset-failed maya-ds4-build 2>/dev/null
sudo systemd-run --unit=maya-ds4-build -p MemoryMax=64G --wait --collect --working-directory="$T" --setenv=HOME=/home/aisever --setenv=PATH=/usr/local/cuda/bin:/usr/bin:/bin /home/aisever/project-maya/.venv/bin/python /home/aisever/.hermes/cache/scratch/build_ds4_1181.py > /dev/null 2>&1
echo "build rc=$? $(date +%H:%M:%S)"
grep -a -i " error\|error:" build-engine.log | head -8
sudo chown -R aisever:aisever "$T"
if ! python3 -c "import json;print(json.load(open('build/MAYA-BUILD.json'))['src'])" 2>/dev/null; then echo "BUILD MISSING"; exit 1; fi
echo "built: binary $(sha256sum build/maya-ds4 | cut -c1-16) src $(python3 -c "import json;print(json.load(open('build/MAYA-BUILD.json'))['src'])") worktree $(git rev-parse --abbrev-ref HEAD) $(git rev-parse --short HEAD)"
cp build/maya-ds4 build/maya-ds4.pf && cp build/MAYA-BUILD.json build/MAYA-BUILD.pf.json
wait_ready() { for i in $(seq 1 60); do curl -sf -m 3 http://127.0.0.1:8080/v1/models >/dev/null 2>&1 && return 0; sleep 3; done; return 1; }
rm -rf "$PACK/prefixes"
echo "--- boot 1 $(date +%H:%M:%S)"
sudo systemctl start maya-ds4
wait_ready || { echo "BOOT 1 FAILED"; sudo journalctl -u maya-ds4 --no-pager -n 30 | cut -c1-200; exit 1; }
echo "boot 1 up $(date +%H:%M:%S); BOOT FAIL lines: $(grep -a -c 'BOOT FAIL' $T/dsv41-uncens-4x3090.log); from-earlier-runs lines: $(grep -a -c 'shared start(s) kept from earlier runs' $T/dsv41-uncens-4x3090.log)"
python3 $S/pftest.py boot1-first A1
echo "prefixes folder: $(ls -la $PACK/prefixes 2>/dev/null | tail -n +2 | wc -l) files, $(du -sh $PACK/prefixes 2>/dev/null | cut -f1)"
ls -la "$PACK/prefixes" 2>/dev/null | tail -n +2 | cut -c1-100
echo "--- restart -> boot 2 $(date +%H:%M:%S)"
sudo systemctl restart maya-ds4
wait_ready || { echo "BOOT 2 FAILED"; sudo journalctl -u maya-ds4 --no-pager -n 30 | cut -c1-200; exit 1; }
echo "boot 2 up $(date +%H:%M:%S); BOOT FAIL lines: $(grep -a -c 'BOOT FAIL' $T/dsv41-uncens-4x3090.log)"
grep -a "shared start(s) kept from earlier runs\|not writable\|prefixes" $T/dsv41-uncens-4x3090.log | tail -3 | cut -c1-200
python3 $S/pftest.py boot2-again B2
echo "--- bench once"
cd "$AB" && PORT=8080 python3 bench.py "pf-boot2" "prefix-files build, boot 2 (unmeasured in the ledger)" | tail -2 | cut -c1-200
echo "=== phaseB2 done $(date +%H:%M:%S) server $(systemctl is-active maya-ds4) worktree $(cd $T && git rev-parse --abbrev-ref HEAD) binary $(sha256sum $T/build/maya-ds4 | cut -c1-16)"
