#!/bin/bash
# phaseB1.sh — the Engram issue-ahead build: branch + patch + commit -> build (server stopped) -> parity (greedy ids,
# flag 0 vs 1) -> C-C-K-K-C-C campaign against the served dd build.  Leaves dd + SPEC6 running at the end.
set -u
T=/home/aisever/maya-ds4-v1181
AB=/home/aisever/maya-s24-turbo/models/deepseek-v4.1-flash-1017/exl3-2.9/v1181-4x3090-ab
cd "$T" || exit 1
echo "=== phaseB1 start $(date +%H:%M:%S) on $(git rev-parse --abbrev-ref HEAD) $(git rev-parse --short HEAD)"
git branch -f perf/eg-ahead perf/defer-depth && git checkout -q perf/eg-ahead || { echo "CHECKOUT FAILED"; exit 1; }
python3 /home/aisever/.hermes/cache/scratch/eg_ahead_patch.py || { echo "PATCH FAILED"; git checkout -q perf/defer-depth; exit 1; }
git add src/ds4/ds4_model.cu src/ds4/ds4_model.hpp src/ds4/ds4_main.cpp
git commit -q -m "Engram issue-ahead: the next window's first token's rows read when the verdict names it (MAYA_DS4_EG_AHEAD, off by default)" || { echo "COMMIT FAILED"; exit 1; }
echo "committed $(git rev-parse --short HEAD): $(git show --stat --format= HEAD | tail -1)"
echo "--- stop the server, build"
sudo systemctl stop maya-ds4
sudo systemctl reset-failed maya-ds4-build 2>/dev/null
sudo systemd-run --unit=maya-ds4-build -p MemoryMax=64G --wait --collect --working-directory="$T" --setenv=HOME=/home/aisever --setenv=PATH=/usr/local/cuda/bin:/usr/bin:/bin /home/aisever/project-maya/.venv/bin/python /home/aisever/.hermes/cache/scratch/build_ds4_1181.py > /dev/null 2>&1
echo "build rc=$? $(date +%H:%M:%S)"
grep -a -i " error\|error:" build-engine.log | head -5
sudo chown -R aisever:aisever "$T"
if [ ! -x build/maya-ds4 ] || ! python3 -c "import json;print(json.load(open('build/MAYA-BUILD.json'))['src'])"; then echo "BUILD MISSING"; exit 1; fi
echo "built: binary $(sha256sum build/maya-ds4 | cut -c1-16) src $(python3 -c "import json;print(json.load(open('build/MAYA-BUILD.json'))['src'])")"
cp build/maya-ds4 build/maya-ds4.eg && cp build/MAYA-BUILD.json build/MAYA-BUILD.eg.json
echo "--- parity: greedy ids, flag 0 vs 1 (server stopped)"
sudo systemd-run --unit=ds4-parity2 -p MemoryMax=220G --wait --collect --setenv=HOME=/home/aisever --working-directory="$T" /bin/bash /home/aisever/ds4-profile/egparity.sh
sudo chown -R aisever:aisever /home/aisever/ds4-profile
echo "--- campaign C-C-K-K-C-C"
bash /home/aisever/ds4-profile/egcampaign.sh
echo "=== phaseB1 done $(date +%H:%M:%S)"
