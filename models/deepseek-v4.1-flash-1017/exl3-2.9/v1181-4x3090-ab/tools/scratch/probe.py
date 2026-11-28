#!/usr/bin/env python3
"""MMLU-style probe against the served model: probe.py <tag> [n] [workers] -> probe-<tag>.json (per-question correctness)"""
import json, sys, time, urllib.request, concurrent.futures as cf, pathlib

tag = sys.argv[1]
N = int(sys.argv[2]) if len(sys.argv) > 2 else 400
W = int(sys.argv[3]) if len(sys.argv) > 3 else 2
D = pathlib.Path('/home/aisever/.hermes/cache/scratch')
qs = [json.loads(l) for l in open(D / 'mmlu_sample.jsonl')][:N]
L = 'ABCD'


def ask(i_q):
    i, q = i_q
    opts = "\n".join(f"{L[j]}. {c}" for j, c in enumerate(q['c']))
    body = {"model": "deepseek-v4.1-flash", "temperature": 0, "max_tokens": 4, "reasoning_effort": "none",
            "messages": [{"role": "system", "content": "Answer with only the letter of the correct option."},
                         {"role": "user", "content": f"{q['q']}\n{opts}\nAnswer:"}]}
    err = ''
    for attempt in range(3):
        try:
            req = urllib.request.Request("http://127.0.0.1:8080/v1/chat/completions", json.dumps(body).encode(),
                                         {"Content-Type": "application/json"})
            r = json.loads(urllib.request.urlopen(req, timeout=300).read())
            txt = (r['choices'][0]['message'].get('content') or '').strip().upper()
            pick = next((j for j, ch in enumerate(L) if txt.startswith(ch)), -1)
            return {"i": i, "ok": pick == q['a'], "parsed": pick >= 0, "txt": txt[:20]}
        except Exception as e:
            err = str(e)[:80]
            time.sleep(2)
    return {"i": i, "ok": False, "parsed": False, "txt": "ERR " + err}


t0 = time.time()
with cf.ThreadPoolExecutor(W) as ex:
    res = list(ex.map(ask, enumerate(qs)))
ok = sum(r['ok'] for r in res)
parsed = sum(r['parsed'] for r in res)
json.dump({"tag": tag, "n": len(res), "ok": ok, "parsed": parsed, "res": res}, open(D / f'probe-{tag}.json', 'w'))
print(f"{tag}: {ok}/{len(res)} = {100.0*ok/len(res):.1f}% (parsed {parsed}) in {time.time()-t0:.0f}s")
