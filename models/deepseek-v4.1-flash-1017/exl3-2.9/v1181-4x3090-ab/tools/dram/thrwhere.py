#!/usr/bin/env python3
"""Where do the engine's threads run during a request?  Deltas of utime+stime over a window per thread,
with the cpu each thread last ran on.  usage: python3 thrwhere.py <engine pid> <seconds> [window]"""
import sys, time, os
pid = int(sys.argv[1]); total = float(sys.argv[2]); win = float(sys.argv[3]) if len(sys.argv) > 3 else 2.0
clk = os.sysconf('SC_CLK_TCK')

def snap():
    d = {}
    for t in os.listdir('/proc/%d/task' % pid):
        try:
            s = open('/proc/%d/task/%s/stat' % (pid, t)).read()
            r = s.rsplit(')', 1)[1].split()
            d[t] = (int(r[11]) + int(r[12]), int(r[36]))   # utime+stime ticks, processor
        except Exception:
            pass
    return d

def ccd(c):   # AMD: cpu 0-15 physical cores, 16-31 SMT siblings (core = cpu % 16)
    core = c % 16
    return 'CCD%d/CCX%d/core%d' % (core // 8, (core % 8) // 4, core)

t0 = time.time(); prev = snap(); rows = []
while time.time() - t0 < total:
    time.sleep(win); cur = snap()
    busy = []
    for t, (ticks, cpu) in cur.items():
        d = ticks - prev.get(t, (ticks, cpu))[0]
        if d > 0:
            busy.append('%d%%@%s' % (100.0 * d / clk / win, ccd(cpu)))
    rows.append(' '.join(sorted(busy, key=lambda s: -int(s.split('%')[0]))))
    prev = cur
for i, r in enumerate(rows):
    print('win%d: %s' % (i + 1, r[:400]))
