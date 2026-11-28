#!/usr/bin/env python3
"""Short-prompt decode bench on the live server: 5 prompts x 420 tokens, T=1, engine-reported tok/s."""
import json, sys, time, random, urllib.request, statistics as st
PROMPTS = ["Write a 420-word story about a lighthouse keeper who finds a locked chest.",
           "Explain how a heat pump works, in about 420 words, for a curious teenager.",
           "Write a Python function that merges overlapping date ranges, with tests and an explanation.",
           "Summarize the causes of the 2008 financial crisis in roughly 420 words.",
           "A farmer has 17 sheep. All but 9 run away. Then he buys twice as many as remain. Reason step by step about how many he has and what could go wrong with the question."]
def run(tag):
    out = []
    for i, p in enumerate(PROMPTS):
        body = {"model": "deepseek-v4.1-flash", "messages": [{"role": "user", "content": f"[{random.randint(1000,9999)}] {p}"}],
                "max_tokens": 420, "temperature": 1}
        t = time.time()
        r = json.load(urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8080/v1/chat/completions",
                        data=json.dumps(body).encode(), headers={"Content-Type": "application/json"}), timeout=300))
        tm = r.get("timings", {}); tm = tm.get("timings", tm)
        out.append(tm.get("predicted_per_second", 0))
        print(f"{tag} {i+1}: {out[-1]:.1f} tok/s", flush=True)
    print(f"{tag} MEAN {st.mean(out):.2f} median {st.median(out):.2f} min {min(out):.1f}", flush=True)
if __name__ == "__main__":
    run(sys.argv[1] if len(sys.argv) > 1 else "run")
