#!/usr/bin/env python3
"""mixprof.py: per-content expert profiles -> a mixed profile + the coverage numbers.

  mixprof.py DIR [--weights prose=0.4,code=0.25,json=0.25,table=0.1] [--tokens 2048] [--top 64] [--out mixed.bin]

DIR holds <name>.bin files (uint32 [layer][expert], 40 x 384).  A layer of the mixed profile = the weighted sum of the
inputs' per-layer normalised counts, scaled to tokens x k, any expert used at all keeps >= 1 (profile.py make's form).
Prints: pairwise top-k agreement; per content, the traffic its own top-N / the mixed top-N cover per layer group
(group 0 = layers 0..16, group 1 = 17..36; N = the experts a GPU holds there, from the boot line).
"""
import argparse
import os
import struct
from pathlib import Path

NL, NE, K = 40, 384, 6
GROUP0, GROUP1 = 17, 20


def n_layers(path):
    """The file's layers: the trunk's 40 and the drafter's 3 after them (a profile written with fewer is read
    short by the engine - the drafter's layers then place without a profile)."""
    n = Path(path).stat().st_size // 4
    if n % NE:
        raise SystemExit(f'{path}: {n} counts, not a whole number of {NE}-expert layers')
    return n // NE


def read(path):
    nl = n_layers(path)
    blob = Path(path).read_bytes()
    v = struct.unpack(f'<{nl * NE}I', blob[:nl * NE * 4])
    return [list(v[i * NE:(i + 1) * NE]) for i in range(nl)]


def top(row, n):
    return set(sorted(range(len(row)), key=lambda e: (-row[e], e))[:n])


def cover(row, n):
    """The share of the layer's traffic its n most-routed experts take."""
    t = sum(row)
    return sum(sorted(row, reverse=True)[:n]) / t if t else 0.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('dir')
    ap.add_argument('--weights', default='prose=0.4,code=0.25,json=0.25,table=0.1')
    ap.add_argument('--tokens', type=int, default=2048)
    ap.add_argument('--top', type=int, default=64)
    ap.add_argument('--n0', type=int, default=94, help='experts a group-0 GPU holds a layer')
    ap.add_argument('--n1', type=int, default=123, help='experts a group-1 GPU holds a layer')
    ap.add_argument('--out', default='mixed.bin')
    ap.add_argument('--drafter-from', default=None, help='a profile whose layers past the trunk (all zero in --profile-run files: the drafter does not run on a prompt) are taken in place of the inputs\'')
    a = ap.parse_args()
    w = {kv.split('=')[0]: float(kv.split('=')[1]) for kv in a.weights.split(',')}
    profs = {n: read(Path(a.dir) / f'{n}.bin') for n in w}
    names = list(w)
    print('pairwise top-%d agreement (mean over layers):' % a.top)
    for i, x in enumerate(names):
        for y in names[i + 1:]:
            s = [len(top(rx, a.top) & top(ry, a.top)) / a.top for rx, ry in zip(profs[x], profs[y])]
            print(f'  {x:6} vs {y:6}: {sum(s) / NL:.3f}  (min {min(s):.2f} layer {s.index(min(s))})')

    nl_all = {n_layers(Path(a.dir) / f'{n}.bin') for n in names}
    assert len(nl_all) == 1, f'the inputs differ in layers: {nl_all}'
    NLF = nl_all.pop()
    mixed = []
    drafter_rows = {}
    for il in range(NLF):
        acc = [0.0] * NE
        for n in names:
            tot = sum(profs[n][il])
            if tot:
                acc = [x + w[n] * c / tot for x, c in zip(acc, profs[n][il])]
        s = sum(acc)
        if s == 0 and a.drafter_from is not None:
            row = read(Path(a.drafter_from))[il] if il not in drafter_rows else drafter_rows[il]
            tot = sum(row)
            row = [max(1, round(x / tot * a.tokens * K)) if x > 0 else 0 for x in row] if tot else row
            drafter_rows[il] = row
            mixed.append(row)
            continue
        mixed.append([max(1, round(x / s * a.tokens * K)) if x > 0 else 0 for x in acc])
    out = Path(a.dir) / a.out
    out.write_bytes(struct.pack(f'<{len(mixed) * NE}I', *[v for r in mixed for v in r]))
    print(f'{"layers from " + a.drafter_from + " where the inputs are empty: " + str(sorted(drafter_rows)) if drafter_rows else "no empty layer"}')
    print(f'{out}: {len(mixed)} layers x {NE} experts ({out.stat().st_size} bytes), {a.tokens} tokens\' worth a layer, weights {w}')

    print('coverage: the traffic the resident set (own top-N / mixed top-N) covers, mean per group')
    print(f'  {"content":8} {"own g0":>7} {"mixed g0":>8} {"own g1":>7} {"mixed g1":>8}   (N0={a.n0} N1={a.n1})')
    for n in names:
        own0 = sum(cover(profs[n][il], a.n0) for il in range(0, GROUP0)) / GROUP0
        mix0 = sum(cover_mixed(profs[n][il], mixed[il], a.n0) for il in range(0, GROUP0)) / GROUP0
        own1 = sum(cover(profs[n][il], a.n1) for il in range(GROUP0, GROUP0 + GROUP1)) / GROUP1
        mix1 = sum(cover_mixed(profs[n][il], mixed[il], a.n1) for il in range(GROUP0, GROUP0 + GROUP1)) / GROUP1
        print(f'  {n:8} {own0:7.1%} {mix0:8.1%} {own1:7.1%} {mix1:8.1%}')


def cover_mixed(row, mixed_row, n):
    """The share of `row`'s traffic covered by the mixed profile's top-n of that layer."""
    t = sum(row)
    return sum(row[e] for e in top(mixed_row, n)) / t if t else 0.0


if __name__ == '__main__':
    main()
