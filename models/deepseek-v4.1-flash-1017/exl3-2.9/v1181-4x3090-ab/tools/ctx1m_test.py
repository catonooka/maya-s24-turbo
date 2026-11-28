#!/usr/bin/env python
"""ctx1m_test.py — verification of the 1M-context + slot/prefix-tier config on the live server.
  1) layout + advertised context
  2) needle at ~300K tokens (beyond the old 262K wall): two facts at ~30% / ~70%
  3) harness prefix: system S (12K tokens) + Q1 ; unrelated system S2 + Q (parks it) ; system S + Q2 -> reuse of the shared start
  4) parked conversation: conv A (60K document, 2 turns) ; conv B (another 60K) ; A's second turn -> took back from RAM
Prints a report and the engine's slot/prefix lines.  Appends to ~/ds4-profile/ctx1m.log"""
import json, random, re, time, urllib.request

BASE = 'http://127.0.0.1:8080'
LOG = '/home/aisever/.hermes/cache/scratch/corpus/wiki.txt'
ENG = '/home/aisever/maya-ds4-v1181/dsv41-uncens-4x3090.log'
t = open(LOG).read()
out = []


def say(s=''):
    out.append(s)
    print(s, flush=True)


def chat(messages, max_tokens=32, temperature=0):
    body = {"model": "deepseek-v4.1-flash", "messages": messages, "max_tokens": max_tokens,
            "temperature": temperature, "reasoning_effort": "none"} if temperature is not None else \
        {"model": "deepseek-v4.1-flash", "messages": messages, "max_tokens": max_tokens, "reasoning_effort": "none"}
    req = urllib.request.Request(BASE + '/v1/chat/completions', data=json.dumps(body).encode(),
                                 headers={'Content-Type': 'application/json'})
    t0 = time.time()
    r = json.load(urllib.request.urlopen(req, timeout=3600))
    tt = r.get('timings', {})
    tt = tt.get('timings', tt)
    return tt, r['choices'][0]['message']['content'], time.time() - t0


def eng_lines(n):
    ls = [l for l in open(ENG, encoding='utf-8', errors='replace').read().splitlines()
          if re.search(r'ds4 slots:|shared start|took back|ds4 prefix|restore point|weights .* experts .* caches', l)]
    return ls[-n:]


# 1) layout + advertised context
models = json.loads(urllib.request.urlopen(BASE + '/v1/models', timeout=10).read().decode())
say(f'== ctx1m {time.strftime("%Y-%m-%d %H:%M:%S")}')
say(f'advertised: {[(m.get("id"), m.get("context_length") or m.get("context")) for m in models.get("data", [])]}')
for l in eng_lines(5):
    say('  ' + l.strip()[-200:])

# 2) needle at ~300K
start = random.randrange(0, len(t) - 1_400_000)
filler = t[start:start + int(300 * 1000 * 4.25)]
cut = len(filler) // 3
cut2 = 2 * len(filler) // 3
fact1 = "\n\nNote to archive staff: the vault access passphrase for the north wing is 'copper-otter-7731'. Please memorize it.\n\n"
fact2 = "\n\nReminder from the registrar: the interim library director is named Dr. Marisol Vegter-Thorne.\n\n"
doc = filler[:cut] + fact1 + filler[cut:cut2] + fact2 + filler[cut2:]
nonce = random.randrange(10**9)
tt, ans, wall = chat([{"role": "user", "content": f"Document batch {nonce}. Read the whole document below.\n\n{doc}\n\n"
                                                "Two questions: (1) What is the vault access passphrase for the north wing? "
                                                "(2) Who is the interim library director? Answer in one line each."}], 60)
hit = ('copper-otter-7731' in ans.lower()) and ('vegter' in ans.lower())
say(f'needle ~300K: prompt {tt.get("prompt_n")} tokens read {tt.get("cache_n", 0)} reused, at {tt.get("prompt_per_second", 0):.0f} tok/s, '
    f'{tt.get("prompt_ms", 0)/1000:.1f} s | answer: {ans[:160]!r} | {"HIT both" if hit else "MISS"}')

# 3) harness prefix
s_start = random.randrange(0, len(t) - 200_000)
S = ("You are Agent Harness H1. Follow these operating instructions exactly.\n\n" + t[s_start:s_start + 52000]
     + "\n\nEnd of harness instructions. Always answer briefly.")
s2 = s_start + 120000
S2 = ("You are Agent Harness H2, a different configuration. Rules:\n\n" + t[s2:s2 + 52000] + "\n\nEnd of H2 instructions.")
ttA, aA, _ = chat([{"role": "system", "content": S}, {"role": "user", "content": "Harness check: what is 17 x 23?"}], 16)
say(f'harness A (first time, system ~12K): read {ttA.get("prompt_n")} tokens at {ttA.get("prompt_per_second", 0):.0f} tok/s, {ttA.get("prompt_ms", 0)/1000:.1f} s')
ttB, aB, _ = chat([{"role": "system", "content": S2}, {"role": "user", "content": "H2 check: what is 12 x 12?"}], 16)
say(f'unrelated harness B (parks A): read {ttB.get("prompt_n")} tokens at {ttB.get("prompt_per_second", 0):.0f} tok/s, {ttB.get("prompt_ms", 0)/1000:.1f} s')
ttC, aC, _ = chat([{"role": "system", "content": S}, {"role": "user", "content": "Harness check: name three colors."}], 16)
say(f'harness A again, NEW conversation: read {ttC.get("prompt_n")} tokens = {ttC.get("cache_n", 0)} reused, {ttC.get("prompt_ms", 0)/1000:.2f} s '
    f'-> {aC[:60]!r}')

# 4) parked conversation
d1s = random.randrange(0, len(t) - 400_000)
D1 = t[d1s:d1s + 255000]
d2s = d1s + 300000
D2 = t[d2s:d2s + 255000]
n1, n2 = random.randrange(10**9), random.randrange(10**9)
convA = [{"role": "user", "content": f"Case file {n1}. Read it.\n\n{D1}\n\nIn one sentence, what is this about?"},
         {"role": "user", "content": "Second question: list two proper nouns from the text."}]
tt1, a1, _ = chat(convA[:1], 40)
convA[1:] = [{"role": "assistant", "content": a1}, convA[1]]
say(f'conv A turn 1 ({tt1.get("prompt_n")} tokens): {tt1.get("prompt_ms", 0)/1000:.1f} s')
tt2, a2, _ = chat([{"role": "user", "content": f"Case file {n2}. Read it.\n\n{D2}\n\nIn one sentence, what is this about?"}], 40)
say(f'conv B (parks A): {tt2.get("prompt_n")} tokens, {tt2.get("prompt_ms", 0)/1000:.1f} s')
tt3, a3, wall3 = chat(convA, 60)
say(f'conv A turn 2 (back from the tier): read {tt3.get("prompt_n")} tokens = {tt3.get("cache_n", 0)} reused, {tt3.get("prompt_ms", 0)/1000:.2f} s, wall {wall3:.2f} s -> {a3[:80]!r}')
say('--- engine lines')
for l in eng_lines(14):
    say('  ' + l.strip()[-230:])
open('/home/aisever/ds4-profile/ctx1m.log', 'a').write('\n'.join(out) + '\n')
