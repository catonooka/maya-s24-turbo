#!/usr/bin/env python3
"""Decode anatomy of the group-0 lead stream (dev0 / stream 16) over the last W seconds: anatomy.py DB W [label].
Rounds = finish_kernel count.  Classes by kernel-name substring.  Also: machine-wide idle (union of all 4 GPUs' kernels)."""
import sqlite3
import sys

DB, W = sys.argv[1], float(sys.argv[2])
LABEL = sys.argv[3] if len(sys.argv) > 3 else DB.split('/')[-1]


def cls(n):
    if 'xfer_get' in n: return 'relay xfer_get'
    if 'defer_join' in n: return 'lane defer_join'
    if 'win_wait' in n: return 'lane win_wait'
    if 'wait_seq' in n: return 'lane wait_seq'
    if 'ar2' in n: return 'AR2'
    if 'win_gu' in n or 'win_down' in n or 'moe' in n: return 'moe GEMM'
    if 'mv' in n and 'win_' not in n: return 'dense GEMV'
    if 'finish' in n or 'sampler' in n or 'confidence' in n or 'embed' in n: return 'head/finish'
    if n.startswith('hc_'): return 'hc'
    return 'other'


db = sqlite3.connect(DB)
s1 = db.execute('select max(end) from CUPTI_ACTIVITY_KIND_KERNEL').fetchone()[0]
w0 = s1 - int(W * 1e9)
rows = db.execute('select k.start, k.end, s.value from CUPTI_ACTIVITY_KIND_KERNEL k join StringIds s on k.shortName = s.id '
                  'where k.deviceId = 0 and k.streamId = 16 and k.start > ? order by k.start', (w0,)).fetchall()
span = (rows[-1][1] - rows[0][0]) / 1e6
tot = {}
for s, e, n in rows:
    tot[cls(n)] = tot.get(cls(n), 0) + (e - s)
busy = sum(tot.values()) / 1e6
rounds = sum(1 for _, _, n in rows if n == 'finish_kernel')   # one a round on the lead (other names contain 'finish' too)
print(f'=== {LABEL}: dev0/16 last {W} s: span {span:.0f} ms, {len(rows)} kernels, busy {busy:.0f} ms ({100*busy/span:.1f}%)')   # no per-round column: finish_kernel / embed_kernel are not once a round
for k, v in sorted(tot.items(), key=lambda kv: -kv[1]):
    print(f'   {k:18s} {v/1e6:7.1f} ms {100*v/1e6/span:5.1f}%')
print(f'   {"gaps":18s} {span-busy:7.1f} ms {100*(span-busy)/span:5.1f}%')
dj = sorted((e - s) / 1e6 for s, e, n in rows if 'defer_join' in n)
if dj:
    print(f'   defer_join: n {len(dj)}, median {dj[len(dj)//2]:.3f} ms, p90 {dj[9*len(dj)//10]:.3f}, max {dj[-1]:.2f}; '
          f'>1 ms: {sum(1 for x in dj if x > 1)}; >0.3 ms: {sum(1 for x in dj if x > 0.3)}')
# machine-wide idle: union of every kernel on every device
allk = db.execute('select k.start, k.end from CUPTI_ACTIVITY_KIND_KERNEL k where k.start > ? order by k.start', (w0,)).fetchall()
cov, cur_s, cur_e = 0, None, None
for s, e in allk:
    if cur_s is None:
        cur_s, cur_e = s, e
    elif s <= cur_e:
        cur_e = max(cur_e, e)
    else:
        cov += cur_e - cur_s
        cur_s, cur_e = s, e
if cur_s is not None: cov += cur_e - cur_s
print(f'   machine-wide (4 GPUs, union): idle {100*(1-cov/(span*1e6)):.1f}% of the window')
