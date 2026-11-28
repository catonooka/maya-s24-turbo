#!/usr/bin/env python3
"""A real long-context needle for the served DS4 (chat API).
  needle2.py make            -> scratch/needle40k_v2.json (~40K tokens of DISTINCT filler, 2 facts at 30% / 70%)
  needle2.py ask <tag>       -> sends it, prints the answers and HIT/MISS per fact -> scratch/needle-<tag>.json"""
import json, sys, random, urllib.request, pathlib

D = pathlib.Path('/home/aisever/.hermes/cache/scratch')
F = D / 'needle40k_v2.json'
DIRS = ['north', 'north-east', 'east', 'south-east', 'south', 'south-west', 'west', 'north-west']
ITEMS = ['cedar planks', 'tar barrels', 'hemp rope', 'lamp oil', 'salt cod', 'copper sheeting', 'gravel', 'coal',
         'paint tins', 'glass panes', 'iron nails', 'flour sacks', 'wine casks', 'bricks', 'timber baulks']
BIRDS = ['gulls', 'cormorants', 'terns', 'oystercatchers', 'herons', 'eider ducks']
FACTS = [("The lamp room's spare key hangs inside the magenta biscuit tin behind the rain gauge.", 'magenta biscuit tin'),
         ("The winter fuel order is numbered 47-pebble-lantern and must be signed by the assistant keeper.",
          '47-pebble-lantern')]


def make():
    random.seed(1181)
    paras = []
    target = 1500   # paragraphs
    for i in range(target):
        d, it, b = random.choice(DIRS), random.choice(ITEMS), random.choice(BIRDS)
        paras.append(f"Entry {i + 1}: the wind held {d} through the morning and the {b} left the rail by noon. "
                     f"The crew counted {random.randint(3, 90)} {random.choice(ITEMS)} on the quay and the barometer "
                     f"read {random.randint(975, 1035)} millibars. The {random.choice(['tide', 'current', 'swell'])} "
                     f"ran {random.choice(['low', 'high', 'slack', 'strong'])} at {random.randint(1, 11)} bells.")
    for frac, (fact, _) in zip((0.3, 0.7), FACTS):
        paras.insert(int(frac * len(paras)), fact)
    text = "\n".join(paras)
    F.write_text(json.dumps({"text": text}))
    print(f"{len(text)} chars, {len(paras)} paragraphs")


def ask(tag):
    text = json.loads(F.read_text())['text']
    q = ("The lamp room's spare key: inside what does it hang, and behind what? And what number is the winter fuel "
         "order? Answer in two short sentences.")
    body = {"model": "deepseek-v4.1-flash", "temperature": 0, "max_tokens": 120, "reasoning_effort": "none",
            "messages": [{"role": "user", "content": text + "\n\n" + q}]}
    req = urllib.request.Request("http://127.0.0.1:8080/v1/chat/completions", json.dumps(body).encode(),
                                 {"Content-Type": "application/json"})
    r = json.loads(urllib.request.urlopen(req, timeout=1200).read())
    txt = (r['choices'][0]['message'].get('content') or '').strip()
    hits = [key in txt.lower() for _, key in FACTS]
    u = r.get('usage', {})
    print(f"answer: {txt[:300]!r}")
    print(f"prompt tokens {u.get('prompt_tokens')} | facts: {hits} | NEEDLE {'HIT' if all(hits) else 'MISS'}")
    json.dump({"tag": tag, "text": txt, "hits": hits, "usage": u}, open(D / f'needle-{tag}.json', 'w'))


if __name__ == '__main__':
    make() if sys.argv[1] == 'make' else ask(sys.argv[2])
