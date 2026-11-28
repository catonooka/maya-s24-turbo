#!/usr/bin/env python
"""decode_matrix.py — the 2026-11-27 matrix:
  A) 64K prose prefill: cold, warm (same text, new nonce -> rows + experts warm, no prefix reuse), full reuse (same prompt)
  B) decode after the 64K context: normal vs greedy, 400 tokens
  C) decode matrix prose / code / json / table x normal (server default temperature) vs greedy (temperature 0), 2 samples, 400 tokens
Drafts come from the engine log's request lines.  -> prints a report, appends to ~/ds4-profile/matrix.log"""
import json, os, random, re, time, urllib.request

BASE = 'http://127.0.0.1:8080'
LOG = '/home/aisever/maya-ds4-v1181/dsv41-uncens-4x3090.log'
SAMPLES = int(os.environ.get('SAMPLES', '2'))
MAXTOK = int(os.environ.get('MAXTOK', '400'))
t = open('/home/aisever/.hermes/cache/scratch/corpus/wiki.txt').read()


def met():
    return json.loads(urllib.request.urlopen(BASE + '/metrics', timeout=10).read().decode())


def chat(messages, max_tokens, mode):
    body = {"model": "deepseek-v4.1-flash", "messages": messages, "max_tokens": max_tokens, "reasoning_effort": "none"}
    if mode == 'greedy':
        body["temperature"] = 0
    req = urllib.request.Request(BASE + '/v1/chat/completions', data=json.dumps(body).encode(),
                                 headers={'Content-Type': 'application/json'})
    r = json.load(urllib.request.urlopen(req, timeout=1800))
    tt = r.get('timings', {})
    tt = tt.get('timings', tt)
    return tt, r['choices'][0]['message']['content']


for _ in range(120):
    if (met().get('live') or {}).get('state') == 'idle':
        break
    time.sleep(5)

n0 = len(re.findall(r'maya ds4 serve: request', open(LOG, encoding='utf-8', errors='replace').read()))
results = []   # (label, prompt_tokens, prompt_ms, prompt_tok_s, reused, gen, gen_tok_s, drafts)


def record(label, tt, content):
    results.append((label, tt.get('prompt_n'), tt.get('prompt_ms'), tt.get('prompt_per_second'), tt.get('cache_n', 0),
                    tt.get('predicted_n'), tt.get('predicted_per_second'), content))


start = int(os.environ.get('FIXED_START', '0')) or 3333333
body_text = t[start:start + int(64 * 1000 * 4.25)]
# A) 64K prefill: cold / warm / full reuse
nonce = random.randrange(10**9)
p_cold = f"Reading ticket {nonce}. Read the article excerpt below; the question follows it.\n\n{body_text}\n\nIn two sentences, what is this text about?"
tt, c = chat([{"role": "user", "content": p_cold}], 16, 'greedy'); record('A1 64K prefill COLD (new text)', tt, c); time.sleep(2)
nonce = random.randrange(10**9)
p_warm = f"Reading ticket {nonce}. Read the article excerpt below; the question follows it.\n\n{body_text}\n\nIn two sentences, what is this text about?"
tt, c = chat([{"role": "user", "content": p_warm}], 16, 'greedy'); record('A2 64K prefill WARM (same text, new nonce)', tt, c); time.sleep(2)
tt, c = chat([{"role": "user", "content": p_warm}], 16, 'greedy'); record('A3 64K prefill FULL REUSE (same prompt)', tt, c); time.sleep(2)
# B) decode after the 64K context
q64 = p_warm.rsplit('\n\nIn two sentences', 1)[0] + "\n\nList every distinct topic mentioned in the text above, one line each, with a one-sentence description of each."
for mode in ('normal', 'greedy'):
    tt, c = chat([{"role": "user", "content": q64}], MAXTOK, mode); record(f'B decode @64K context, {mode}', tt, c); time.sleep(2)

# C) decode matrix
PROMPTS = {
    'prose': "Tell a long, vivid story about a lighthouse keeper who discovers a city under the sea. Write flowing prose, at least 1200 words.",
    'code': "Write a complete Python module implementing an LRU cache class with type hints, full docstrings, a thread-safe variant, and a pytest test suite. Code only.",
    'json': "Return a JSON array of exactly 60 employee objects, each with fields id (int), name (string), department (string), salary (int), email (string), hired (YYYY-MM-DD). Output valid JSON only, no prose, no code fences.",
    'table': "Output a markdown table of the 60 chemical elements from Hydrogen to Neodymium with columns: number, symbol, name, atomic mass, category, year discovered. Table only.",
}
for kind, p in PROMPTS.items():
    for mode in ('normal', 'greedy'):
        for s in range(SAMPLES):
            tt, c = chat([{"role": "user", "content": p}], MAXTOK, mode)
            record(f'C {kind} decode, {mode} #{s+1}', tt, c)
            time.sleep(1.5)

# drafts from the engine log
lines = [l for l in open(LOG, encoding='utf-8', errors='replace').read().splitlines() if 'maya ds4 serve: request' in l][n0:]
drafts = []
for l in lines:
    m = re.search(r'drafts (\d+) of (\d+) kept', l)
    drafts.append((int(m.group(1)), int(m.group(2))) if m else (0, 0))
out = [f'== decode matrix {time.strftime("%Y-%m-%d %H:%M:%S")} max_tokens {MAXTOK}, reasoning_effort none',
       'label | prompt tok | prefill ms | prefill tok/s | reused | generated | decode tok/s | drafts kept/offered | first 60 chars']
for (label, pn, pms, pps, cn, gn, gps, content), (dk, do) in zip(results, drafts):
    out.append(f'{label} | {pn} | {pms} | {pps} | {cn} | {gn} | {gps} | {dk}/{do} ({100*dk/max(do,1):.0f}%) | {content[:60]!r}')
# summary of C
out.append('')
for kind in PROMPTS:
    for mode in ('normal', 'greedy'):
        v = [r[6] for r in results if r[0].startswith(f'C {kind} decode, {mode}')]
        d = [x for (lbl, *_), x in zip(results, drafts) if lbl.startswith(f'C {kind} decode, {mode}')]
        acc = sum(a for a, b in d) / max(1, sum(b for a, b in d))
        out.append(f'{kind:6s} {mode:6s}: decode {", ".join(f"{x:.1f}" for x in v)} -> mean {sum(v)/len(v):.1f}, max {max(v):.1f} tok/s | drafts kept {100*acc:.0f}%')
s = '\n'.join(out)
open('/home/aisever/ds4-profile/matrix.log', 'a').write(s + '\n')
print(s)
