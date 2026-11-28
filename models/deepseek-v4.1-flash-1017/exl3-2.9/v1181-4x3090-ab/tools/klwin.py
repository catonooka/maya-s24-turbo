#!/usr/bin/env python3
"""KL(a||b) per position over the 2K dump, by region.  usage: klwin.py <a> <b> [cut=256]   (files: 2048 x 129280 float32)"""
import sys
import numpy as np
V = 129280
cut = int(sys.argv[3]) if len(sys.argv) > 3 else 256


def load(tag):
    return np.memmap(f'/home/aisever/.hermes/cache/scratch/{tag}', dtype=np.float32, mode='r').reshape(-1, V)


def kl(a, b):
    out = np.empty(a.shape[0], dtype=np.float64)
    for i in range(a.shape[0]):
        x, y = a[i].astype(np.float64), b[i].astype(np.float64)
        lx, ly = x - x.max(), y - y.max()
        sx, sy = np.exp(lx).sum(), np.exp(ly).sum()
        out[i] = (np.exp(lx) * (lx - np.log(sx) - (ly - np.log(sy)))).sum() / sx
    return out


def stats(name, k):
    for lab, seg in (('all', k), (f'<{cut}', k[:cut]), (f'>={cut}', k[cut:])):
        print(f'{name:12s} {lab:>6s} n={seg.size:4d} mean {seg.mean():.5f} p95 {np.percentile(seg, 95):.5f} p99 {np.percentile(seg, 99):.5f} max {seg.max():.4f} | >0.01: {(seg > 0.01).sum():3d} >0.1: {(seg > 0.1).sum():2d} >0.5: {(seg > 0.5).sum()}')


A, B = sys.argv[1], sys.argv[2]
a, b = load(A), load(B)
k = kl(a, b)
stats(f'{A}|{B}', k)
w = k[cut:]
worst = np.argsort(w)[-5:][::-1] + cut
print('worst after the cut:', [(int(i), round(float(k[i]), 4)) for i in worst])
