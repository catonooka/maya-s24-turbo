#!/usr/bin/env python3
"""Overlay switch for the DSV41 pack: the D1 drafter (mtp.*) and / or the K5 dense matrices, each one safetensors file
beside the shards that the index points at.  No shard is touched; the rollback is the index backup.

    overlay.py status
    overlay.py set d1=<0|1> k5=<0|1>      -> rewrites the index from its backup, renames the overlays in / out,
                                            runs pack.py (2 s), prints the state; an overlay not named keeps its state

st.py reads the index's files in sorted order and keeps a name's FIRST copy, so the overlay files are named to sort
before 'model-' ('0-d1-overlay.safetensors', '0-k5-overlay.safetensors'): their mtp.* win over the shards' copies.
A file the index does not list is still scanned for names the index lacks, so an overlay that is OFF is renamed
'.safetensors.off' (the K5 names exist nowhere else and would otherwise be added anyway).
The K5 tensors are different NAMES (`.trellis` / `.suh` / `.svh` / `.mul1` beside the BF16 `.weight`): the engine's
loader takes a dense `.weight` first, so with K5 on the 54 BF16 lines are dropped from the pack's tensors.txt
(re-running pack.py restores them).  DS4_DIR overrides the model dir (tests; pack.py is skipped then)."""
import json
import os
import shutil
import struct
import subprocess
import sys

D = os.environ.get('DS4_DIR', '/home/aisever/models/DeepSeek-V4.1-Flash-1017-EXL3-2.9bpw-UNCENSORED')
IX = f'{D}/model.safetensors.index.json'
BAK = f'{D}/model.safetensors.index.json.orig'
SRC = {'d1': '/home/aisever/ds4-profile/overlays/d1/ov0-overlay-000.safetensors',
       'k5': '/home/aisever/ds4-profile/overlays/k5/k5-overlay.safetensors'}
DST = {'d1': '0-d1-overlay.safetensors', 'k5': '0-k5-overlay.safetensors'}
K5BASES = [f'layers.{n}.{m}' for n in range(10, 37) for m in ('attn.wo_b', 'ffn.shared_experts.w2')]


def names(path):
    with open(path, 'rb') as f:
        n = struct.unpack('<Q', f.read(8))[0]
        return {k: v for k, v in json.loads(f.read(n)).items() if k != '__metadata__'}


def state():
    ix = json.load(open(IX))['weight_map']
    st = {}
    for k, fn in DST.items():
        st[k] = 'on' if (os.path.exists(f'{D}/{fn}') and fn in set(ix.values())) else 'off'
    return st


if not os.path.exists(BAK):
    shutil.copy2(IX, BAK)
    print(f'index backup written: {BAK}')
args = dict(a.split('=') for a in sys.argv[2:]) if len(sys.argv) > 2 else {}
cur = state()
print('before:', cur)
ix = json.load(open(BAK))['weight_map']   # always from the original: OFF is exact
for k, src in SRC.items():
    want = args.get(k, cur[k])
    if want not in ('on', 'off', '0', '1', 'yes', 'no'):
        sys.exit(f'{k}={want}: use 0 / 1')
    if want in ('on', '1', 'yes'):
        if not os.path.exists(f'{D}/{DST[k]}'):
            if not os.path.exists(f'{D}/{DST[k]}.off'):
                shutil.copy2(src, f'{D}/{DST[k]}')
            else:
                os.replace(f'{D}/{DST[k]}.off', f'{D}/{DST[k]}')
        nm = names(f'{D}/{DST[k]}')
        for n in nm:
            ix[n] = DST[k]
        print(f'{k}: ON, {len(nm)} names -> {DST[k]}')
    else:
        if os.path.exists(f'{D}/{DST[k]}'):
            os.replace(f'{D}/{DST[k]}', f'{D}/{DST[k]}.off')
        print(f'{k}: OFF (file renamed .off)')
tmp = IX + '.tmp'
with open(tmp, 'w') as f:
    json.dump({'metadata': json.load(open(BAK)).get('metadata'), 'weight_map': ix}, f)
os.replace(tmp, IX)
after = state()
print('after:', after, f'({len(ix)} names in the index)')
missing = [fn for fn in set(ix.values()) if not os.path.exists(f'{D}/{fn}')]
print('index files missing on disk:', missing or 'none')
if os.environ.get('DS4_DIR'):
    sys.exit(0)
# the pack: pack.py (2 s) lists every tensor of the index's files; with K5 on, the 54 BF16 `.weight` copies of the
# EXL3 matrices are dropped from tensors.txt so the engine's loader (dense `.weight` first) takes the EXL3 form
r = subprocess.run(['/home/aisever/exl3-env/bin/python', 'tools/ds4/pack.py', '--model', D], cwd='/home/aisever/maya-ds4-v1181',
                   capture_output=True, text=True)
print('pack.py rc', r.returncode, (r.stdout.strip().splitlines() or [''])[-1][-120:])
if r.returncode != 0:
    sys.exit(r.stderr[-600:])
tt = f'{D}/maya-ds4/tensors.txt'
lines = open(tt).read().splitlines()
k5bf = set()
for l in lines:
    p = l.split()
    if l.startswith('t ') and len(p) > 1 and any(p[1] == b + '.weight' for b in K5BASES):
        k5bf.add(l)
if after['k5'] == 'on':
    keep = [l for l in lines if l not in k5bf]
    with open(tt + '.tmp', 'w') as f:
        f.write('\n'.join(keep) + '\n')
    os.replace(tt + '.tmp', tt)
    print(f'K5: dropped {len(lines) - len(keep)} BF16 .weight lines from tensors.txt')
else:
    print(f'K5 off: {len(k5bf)} BF16 .weight lines in tensors.txt (kept)')
print('overlay files in the pack:', [l for l in open(tt).read().splitlines() if l.startswith('file ') and 'overlay' in l])
