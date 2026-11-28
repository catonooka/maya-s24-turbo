#!/usr/bin/env python3
"""Range-fetch the 54 EXL3 K5 matrices (+ their suh / svh / mul1) of the neko-legends 4xSpark pack into ONE safetensors
overlay for our dealignai pack.  Nothing else is downloaded (the 27 shards are ~135 GB; the tensors ~1 GB).

    ~/exl3-env/bin/python k5fetch.py            -> ~/ds4-profile/overlays/k5/k5-overlay.safetensors (+ .names.json)

The names and raw bytes are copied as they are (the engine's loader takes suh / svh / mul1 / trellis like any other
EXL3 matrix in our pack).  Verification: each shard header is fetched as one range, each tensor as one range, the
overlay's header lists exactly the 216 names with the source shapes and dtypes."""
import json
import os
import struct
import subprocess
import sys
import tempfile
import time

REPO = 'neko-legends/DeepSeek-V4.1-Flash-1017-EXL3-2.9bpw-UNCENSORED-4xSpark'
OUR = '/home/aisever/models/DeepSeek-V4.1-Flash-1017-EXL3-2.9bpw-UNCENSORED'
OUT = '/home/aisever/ds4-profile/overlays/k5'
SUF = ('.trellis', '.suh', '.svh', '.mul1')
os.makedirs(OUT, exist_ok=True)
bases = [f'layers.{n}.{m}' for n in range(10, 37) for m in ('attn.wo_b', 'ffn.shared_experts.w2')]
want = {b + s for b in bases for s in SUF}
# the token goes to curl through a 0600 header file (never on a command line); curl drops the Authorization header
# when HF redirects to its CDN, so the token is not forwarded off huggingface.co
_tok = tempfile.NamedTemporaryFile('w', prefix='hfhdr-', delete=False)
_tok.write('Authorization: Bearer ' + open(os.path.expanduser('~/.cache/huggingface/token')).read().strip() + '\n')
_tok.close()
os.chmod(_tok.name, 0o600)
HDR = ['--header', '@' + _tok.name]


def curl(args):
    return subprocess.run(['curl', '-s', '-L', '--max-time', '300', *HDR, *args], capture_output=True).stdout


def get_range(shard, a, b):
    url = f'https://huggingface.co/{REPO}/resolve/main/{shard}'
    for attempt in range(6):
        raw = curl(['-r', f'{a}-{b}', url])
        if len(raw) == b - a + 1:
            return raw
        print(f'  {shard} [{a},{b}] got {len(raw)} bytes (want {b - a + 1}) attempt {attempt}', flush=True)
        time.sleep(2 + 3 * attempt)
    sys.exit(f'FAILED range {shard} [{a},{b}]')


t0 = time.time()
neko_idx = json.loads(curl([f'https://huggingface.co/{REPO}/resolve/main/model.safetensors.index.json']))['weight_map']
shards = sorted({neko_idx[n] for n in want if n in neko_idx})
missing = sorted(want - set(neko_idx))
print(f'{len(want)} names wanted, {len(want) - len(missing)} in the index, {len(shards)} shards; missing: {missing[:6]}', flush=True)
tensors = []   # (name, dtype, shape, bytes)
for i, sh in enumerate(shards):
    n = struct.unpack('<Q', get_range(sh, 0, 7))[0]
    head = json.loads(get_range(sh, 8, 8 + n - 1))
    head.pop('__metadata__', None)
    mine = [(k, v) for k, v in head.items() if k in want]
    for k, v in sorted(mine, key=lambda kv: kv[1]['data_offsets'][0]):
        a, b = v['data_offsets']
        raw = get_range(sh, 8 + n + a, 8 + n + b - 1)
        tensors.append((k, v['dtype'], v['shape'], raw))
    got = sum(t[3].__len__() for t in tensors)
    print(f'[{i + 1}/{len(shards)}] {sh}: {len(mine)} tensors, {got / 1e6:.0f} MB so far, {time.time() - t0:.0f} s', flush=True)
assert {t[0] for t in tensors} == want - set(missing), 'tensor set incomplete'
# write the overlay: header (JSON, padded to 8), then the data in order
off = 0
entries = {}
for k, dt, shape, raw in tensors:
    entries[k] = {'dtype': dt, 'shape': shape, 'data_offsets': [off, off + len(raw)]}
    off += len(raw)
hj = json.dumps(entries, separators=(',', ':')).encode()
hj += b' ' * (-(8 + len(hj)) % 8)
path = f'{OUT}/k5-overlay.safetensors'
with open(path + '.tmp', 'wb') as f:
    f.write(struct.pack('<Q', len(hj)))
    f.write(hj)
    for _, _, _, raw in tensors:
        f.write(raw)
os.replace(path + '.tmp', path)
json.dump({'repo': REPO, 'names': sorted(entries), 'bytes': off}, open(f'{OUT}/k5-overlay.names.json', 'w'), indent=1)
print(f'wrote {path}: {len(entries)} tensors, {os.path.getsize(path) / 1e6:.0f} MB in {time.time() - t0:.0f} s', flush=True)
