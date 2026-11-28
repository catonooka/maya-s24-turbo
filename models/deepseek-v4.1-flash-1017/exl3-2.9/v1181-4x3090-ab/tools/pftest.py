#!/usr/bin/env python
"""pftest.py <tag> [nonce] — one harness-style request behind a FIXED ~12K-token system prompt (so the same prefix can be
asked again after a restart), then the engine's prefix lines.  Appends to ~/ds4-profile/pf.log"""
import json, random, re, sys, time, urllib.request

BASE = 'http://127.0.0.1:8080'
LOG = '/home/aisever/.hermes/cache/scratch/corpus/wiki.txt'
ENG = '/home/aisever/maya-ds4-v1181/dsv41-uncens-4x3090.log'
tag = sys.argv[1] if len(sys.argv) > 1 else 'run'
nonce = sys.argv[2] if len(sys.argv) > 2 else ''
t = open(LOG).read()
S = ("You are Agent Harness H1. Follow these operating instructions exactly.\n\n" + t[1000:53000]
     + "\n\nOperating rule 7: the secret passphrase is 'velvet-otter-42'. End of harness instructions. Always answer briefly.")
out = []


def say(s=''):
    out.append(s)
    print(s, flush=True)


def chat(messages, max_tokens=24):
    body = {"model": "deepseek-v4.1-flash", "messages": messages, "max_tokens": max_tokens, "temperature": 0,
            "reasoning_effort": "none"}
    req = urllib.request.Request(BASE + '/v1/chat/completions', data=json.dumps(body).encode(),
                                 headers={'Content-Type': 'application/json'})
    t0 = time.time()
    r = json.load(urllib.request.urlopen(req, timeout=3600))
    tt = r.get('timings', {})
    tt = tt.get('timings', tt)
    return tt, r['choices'][0]['message']['content'], time.time() - t0


n0 = sum(1 for _ in open(ENG, encoding='utf-8', errors='replace'))
say(f'== pf {tag} {time.strftime("%Y-%m-%d %H:%M:%S")}')
tt, ans, wall = chat([{"role": "system", "content": S}, {"role": "user", "content": f"Check {nonce}: what is the secret passphrase? Answer with the passphrase only."}])
say(f'request: prompt {tt.get("prompt_n")} tokens read, {tt.get("cache_n", 0)} reused, {tt.get("prompt_ms", 0)/1000:.2f} s at {tt.get("prompt_per_second", 0):.0f} tok/s, '
    f'wall {wall:.2f} s | answer: {ans[:80]!r} | {"HIT" if "velvet-otter-42" in ans else "MISS"}')
time.sleep(0.5)
ls = [l for l in open(ENG, encoding='utf-8', errors='replace').read().splitlines()[n0:]
      if re.search(r'shared start|prefix', l)]
for l in ls[-6:]:
    say('  ' + l.strip()[-220:])
open('/home/aisever/ds4-profile/pf.log', 'a').write('\n'.join(out) + '\n')
