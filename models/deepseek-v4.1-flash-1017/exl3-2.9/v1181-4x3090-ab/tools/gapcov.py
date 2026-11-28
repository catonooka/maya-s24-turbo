#!/usr/bin/env python3
"""gapcov.py <sqlite> <device> <stream> <seconds>
Lead-stream gaps > 20 us by (before -> after) pair: total gap time, and how much of it is covered by
kernels running meanwhile on the SAME device's other streams and on OTHER devices.  A gap covered
elsewhere is work happening in series (ordering), not an idle machine; only the uncovered part is
a true stall (host, lane, reads)."""
import sqlite3, sys, collections, bisect

db = sqlite3.connect(sys.argv[1])
dev, stm, secs = int(sys.argv[2]), int(sys.argv[3]), float(sys.argv[4])
minms = float(sys.argv[5]) if len(sys.argv) > 5 else 2.0
names = dict(db.execute("select id, value from StringIds"))
ks = db.execute("select start, end, shortName from CUPTI_ACTIVITY_KIND_KERNEL where deviceId=? and streamId=? order by start",
                (dev, stm)).fetchall()
t_last = ks[-1][1]
ks = [k for k in ks if k[0] >= t_last - secs * 1e9]
# other activity: kernels + memcpys of every (device, stream) but the lead's
other = collections.defaultdict(list)
for d, s, a, b in db.execute("select deviceId, streamId, start, end from CUPTI_ACTIVITY_KIND_KERNEL "
                             "where start>=? and end<=?", (ks[0][0], t_last)):
    if (d, s) != (dev, stm):
        other[(d, s)].append((a, b))
for d, s, a, b in db.execute("select deviceId, streamId, start, end from CUPTI_ACTIVITY_KIND_MEMCPY "
                             "where start>=? and end<=?", (ks[0][0], t_last)):
    if d is None:
        continue
    other[(d, s)].append((a, b))
for v in other.values():
    v.sort()


def covered(intervals, a, b):
    """time inside [a, b] covered by the union of sorted intervals"""
    tot, cur = 0, a
    i = bisect.bisect_left(intervals, (a, a))
    if i > 0 and intervals[i - 1][1] > a:
        i -= 1
    for s, e in intervals[i:]:
        if s >= b:
            break
        if e > cur:
            tot += min(e, b) - max(s, cur)
            cur = e
    return max(tot, 0)


same = [(k, v) for k, v in other.items() if k[0] == dev]
far = [(k, v) for k, v in other.items() if k[0] != dev]
agg = collections.defaultdict(lambda: [0, 0, 0, 0, 0])   # count, gap, same-dev, other-dev, other-both
for i in range(1, len(ks)):
    a, b = ks[i - 1][1], ks[i][0]
    g = b - a
    if g <= 20000:
        continue
    key = f"{names.get(ks[i - 1][2], '?')[:34]} -> {names.get(ks[i][2], '?')[:34]}"
    s_c = max((covered(v, a, b) for k, v in same), default=0)
    f_c = max((covered(v, a, b) for k, v in far), default=0)
    x = agg[key]
    x[0] += 1
    x[1] += g
    x[2] += s_c
    x[3] += f_c
    x[4] += max(s_c, f_c)
tot = [0, 0, 0, 0, 0]
print(f"lead dev{dev}/stream{stm}, last {secs} s; pairs with >= {minms} ms of gaps")
print(f"{'pair':<72} {'n':>4} {'gap ms':>8} {'%span':>6} {'same-dev':>9} {'other-dev':>10} {'either':>8} {'IDLE':>8}")
for key, x in sorted(agg.items(), key=lambda kv: -kv[1][1]):
    for j in range(5):
        tot[j] += x[j]
    if x[1] / 1e6 >= minms:
        print(f"{key:<72} {x[0]:>4} {x[1]/1e6:>8.1f} {x[1]/(secs*1e7):>5.1f}% {x[2]/1e6:>8.1f} {x[3]/1e6:>9.1f} "
              f"{x[4]/1e6:>7.1f} {(x[1]-x[4])/1e6:>7.1f}")
print(f"{'ALL gaps > 20 us':<72} {tot[0]:>4} {tot[1]/1e6:>8.1f} {tot[1]/(secs*1e10):>5.1%} {tot[2]/1e6:>8.1f} "
      f"{tot[3]/1e6:>9.1f} {tot[4]/1e6:>7.1f} {(tot[1]-tot[4])/1e6:>7.1f}")
