#!/usr/bin/env python
"""conc.py <clients> <story|agent> [tag] — N simultaneous chat requests; per-request and aggregate throughput.
  story: ~40-token prompt, 300-token answer (decode under concurrency)
  agent: ~4K-token document prompt (distinct text a client), 80-token answer (prompt reading under concurrency)
Appends one line to ~/ds4-profile/conc.log"""
import json, random, sys, threading, time, urllib.request

BASE = 'http://127.0.0.1:8080'
WIKI = open('/home/aisever/.hermes/cache/scratch/corpus/wiki.txt').read()
N, mode = int(sys.argv[1]), sys.argv[2]
tag = sys.argv[3] if len(sys.argv) > 3 else ''
TOPICS = ['a lighthouse keeper who hears radio signals from the past', 'a chef who cooks for a dragon',
          'a city where everyone shares dreams once a week', 'a gardener who grows clocks from seeds',
          'a courier on a flooded future Earth', 'a librarian whose books rewrite themselves at night',
          'a mountain village that trades in memories', 'a pilot who flies a paper airplane across an ocean',
          'a detective who solves crimes by tasting the rain', 'a blacksmith who forges doors to other places']


def chat(messages, max_tokens):
    body = {"model": "deepseek-v4.1-flash", "messages": messages, "max_tokens": max_tokens,
            "reasoning_effort": "none"}
    req = urllib.request.Request(BASE + '/v1/chat/completions', data=json.dumps(body).encode(),
                                 headers={'Content-Type': 'application/json'})
    t0 = time.time()
    r = json.load(urllib.request.urlopen(req, timeout=3600))
    tt = r.get('timings', {})
    tt = tt.get('timings', tt)
    return tt, time.time() - t0


nonce = random.randrange(10**9)
res = [None] * N


def one(i):
    if mode == 'story':
        msgs = [{"role": "system", "content": "You are a storyteller. Answer with the story only."},
                {"role": "user", "content": f"Batch {nonce}. Write a vivid story of about 600 words about {TOPICS[i % len(TOPICS)]}."}]
        mt = 300
    else:
        s = random.randrange(0, len(WIKI) - 30000) + i * 17000
        doc = WIKI[s:s + 17000]
        msgs = [{"role": "system", "content": "You are a careful assistant."},
                {"role": "user", "content": f"Ticket {nonce}-{i}. Read the document and answer in one sentence: what is it about?\n\n{doc}"}]
        mt = 80
    try:
        res[i] = chat(msgs, mt)
    except Exception as e:  # noqa
        res[i] = e


ths = [threading.Thread(target=one, args=(i,)) for i in range(N)]
t0 = time.time()
for t in ths:
    t.start()
for t in ths:
    t.join()
wall = time.time() - t0
ok = [r for r in res if not isinstance(r, Exception)]
errs = [r for r in res if isinstance(r, Exception)]
tps = sorted(tt.get('predicted_per_second', 0) for tt, _ in ok)
toks = sum(tt.get('predicted_n', 0) for tt, _ in ok)
ptoks = sum(tt.get('prompt_n', 0) for tt, _ in ok)
pms = sorted(tt.get('prompt_ms', 0) for tt, _ in ok)
walls = sorted(w for _, w in ok)
line = (f'{tag} {mode} C{N}: ok {len(ok)}/{N} (errs {len(errs)}) | decode tok/s each: min {tps[0]:.1f} med {tps[len(tps)//2]:.1f} max {tps[-1]:.1f} '
        f'| aggregate {toks / wall:.1f} tok/s ({toks} tok in {wall:.1f} s) | prompt {ptoks} tok read, per-request read ms: '
        f'min {pms[0]:.0f} med {pms[len(pms)//2]:.0f} max {pms[-1]:.0f} | wall each: min {walls[0]:.1f} med {walls[len(walls)//2]:.1f} max {walls[-1]:.1f} s')
print(line, flush=True)
if errs:
    print('  errors:', [str(e)[:120] for e in errs[:3]])
open('/home/aisever/ds4-profile/conc.log', 'a').write(line + '\n')
