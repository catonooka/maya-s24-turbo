#!/usr/bin/env python3
"""membw.py [GB] [threads...]: DRAM read bandwidth (numpy sum over disjoint blocks), GB per thread, total.
The CPU lane of the DeepSeek engine reads 147 GB of experts from RAM at 16 threads: this is the ceiling."""
import sys
import threading
import time

import numpy as np

gb = float(sys.argv[1]) if len(sys.argv) > 1 else 8
threads = [int(x) for x in sys.argv[2:]] or [1, 4, 8, 16]
n = int(gb * 1e9 // 8)
buf = np.ones(n, dtype=np.float64)  # touched: resident
block = n // max(threads)


def run(tid, nthreads):
    lo = tid * (n // nthreads)
    hi = n if tid == nthreads - 1 else lo + (n // nthreads)
    acc = np.add.reduce(buf[lo:hi])
    return acc


for nt in threads:
    t0 = time.perf_counter()
    res = [None] * nt
    th = [threading.Thread(target=lambda i=i: res.__setitem__(i, run(i, nt))) for i in range(nt)]
    [t.start() for t in th]
    [t.join() for t in th]
    dt = time.perf_counter() - t0
    print(f'{gb:.0f} GB, {nt:2} threads: {gb / dt:6.1f} GB/s')
