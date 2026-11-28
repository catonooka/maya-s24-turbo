#!/usr/bin/env python3
"""Bench one running maya-ds4 server: warmup, 3 decode prompts (T=1), 1 long-prompt prefill.
Appends one JSON line to results.jsonl; prints a compact table. Stdlib only."""
import json, sys, time, urllib.request, urllib.error, os, re

PORT = int(os.environ.get("PORT", "8080"))
ROUND = sys.argv[1]
TAG = sys.argv[2] if len(sys.argv) > 2 else ""
ENGINE_LOG = os.environ.get("ENGINE_LOG", "/home/aisever/maya-ds4-v1181/dsv41-uncens-4x3090.log")
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results.jsonl")
MODEL = "deepseek-v4.1-flash"

DECODE = [
    ("hashmap", "Explain how a hash map works, with its trade-offs, in about 250 words.", 420),
    ("story", "Write a short story (about 300 words) about a lighthouse keeper who finds a message in a bottle.", 480),
    ("tcpudp", "Explain the difference between TCP and UDP, and when to choose each, in about 250 words.", 420),
]
FILLER = ("The harbour log for the third week of autumn records a steady north-east wind, a tide that ran low at dawn, "
          "and a cargo of cedar planks that arrived on the morning barge. The keeper noted the lamp oil level twice a day, "
          "trimmed the wick at dusk, and wound the clockwork that turned the lens. Gulls gathered on the rail after the storm. ")

def chat(messages, max_tokens, timeout=600, tries=2):
    body = {"model": MODEL, "messages": messages, "max_tokens": max_tokens}
    last = None
    for attempt in range(tries):
        req = urllib.request.Request(f"http://127.0.0.1:{PORT}/v1/chat/completions",
                                     data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
        t = time.time()
        try:
            r = json.load(urllib.request.urlopen(req, timeout=timeout))
        except urllib.error.HTTPError as e:
            r = {"error": f"HTTP {e.code}: {e.read()[:300]!r}"}
        except Exception as e:
            r = {"error": repr(e)[:300]}
        dt = time.time() - t
        tm = (r.get("timings") or {}) if isinstance(r, dict) else {}
        tm = tm.get("timings", tm) if isinstance(tm, dict) else {}
        if isinstance(tm, dict) and "predicted_per_second" in tm and "prompt_per_second" in tm:
            r["_tm"] = tm
            return r, dt
        last = r
        print(f"  (bad timings, attempt {attempt + 1}: {str(last)[:400]}); retrying in 5 s")
        time.sleep(5)
    raise RuntimeError(f"no timings after {tries} tries: {str(last)[:300]}")

def log_tail_stats():
    hit, acc = None, None
    try:
        with open(ENGINE_LOG, "rb") as f:
            f.seek(0, 2); size = f.tell(); f.seek(max(0, size - 400000))
            txt = f.read().decode("utf-8", "replace")
        h = re.findall(r"expert cache ([\d.]+)% hit", txt)
        if h: hit = float(h[-1])
    except Exception:
        pass
    return hit

def main():
    # warmup (not measured): the three decode prompts + one prefill, so the expert cache is warm like a live server
    for name, prompt, mt in DECODE:
        try:
            chat([{"role": "user", "content": prompt}], 200)
        except Exception as e:
            print("warmup failed:", e)
    try:
        chat([{"role": "user", "content": f"Warm-up entry {time.time_ns()}. " + FILLER * 110 + "\n\nOne sentence summary:"}], 24)
    except Exception as e:
        print("prefill warmup failed:", e)
    res = {"round": ROUND, "tag": TAG, "date": time.strftime("%Y-%m-%d %H:%M:%S"), "decode": {}}
    for name, prompt, mt in DECODE:
        r, wall = chat([{"role": "user", "content": prompt}], mt)
        tm = r["_tm"]; u = r.get("usage") or {}
        res["decode"][name] = {"tok_s": tm["predicted_per_second"], "n": u["completion_tokens"],
                               "draft_n": tm.get("draft_n"), "draft_acc": tm.get("draft_n_accepted"),
                               "wall_s": round(wall, 2), "reasoning": len(r["choices"][0]["message"].get("reasoning_content") or "")}
    # prefill: ~8K-token prompt, unique prefix each run so the server's prompt cache cannot reuse it
    nonce = time.time_ns()
    filler = (f"Log entry number {nonce}, filed by the harbour office at dusk on day {nonce % 997}. " + FILLER * 110)
    r, wall = chat([{"role": "user", "content": filler + "\n\nIn one sentence, what does the keeper do at dusk?"}], 48)
    tm = r["_tm"]; u = r.get("usage") or {}
    res["prefill"] = {"tok_s": tm["prompt_per_second"], "n": tm.get("prompt_n"), "reused": tm.get("cache_n"),
                      "ms": tm["prompt_ms"], "wall_s": round(wall, 2)}
    res["cache_hit"] = log_tail_stats()
    dec = [d["tok_s"] for d in res["decode"].values()]
    res["decode_mean"] = round(sum(dec) / len(dec), 2)
    accs = [d["draft_acc"] / d["draft_n"] for d in res["decode"].values() if d.get("draft_n")]
    res["draft_acc_mean"] = round(100 * sum(accs) / len(accs), 1) if accs else None
    with open(OUT, "a") as f:
        f.write(json.dumps(res) + "\n")
    print(f"[{ROUND}] decode tok/s: " + " / ".join(f"{x:.1f}" for x in dec) + f"  mean {res['decode_mean']}  "
          f"draft acc {res['draft_acc_mean']}%  prefill {res['prefill']['tok_s']} tok/s ({res['prefill']['n']} tok)  "
          f"cache hit {res['cache_hit']}%")

if __name__ == "__main__":
    main()
