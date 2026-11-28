#!/usr/bin/env python3
"""Content corpora -> token-id files for `maya-ds4 --profile-run` (a line = BOS + text ids).

  mkcorpus.py OUTDIR          writes prose.ids code.ids json.ids table.ids (+ the raw .txt)
Token ids come from the pack's tokenizer (tokenizers lib, vllm-env).  Each file has a few
lines of a few thousand tokens so a profile-run resets between them (fresh state a line).
"""
import json
import os
import random
import sys

from tokenizers import Tokenizer

PACK = '/home/aisever/models/DeepSeek-V4.1-Flash-1017-EXL3-2.9bpw-UNCENSORED'
REPO = '/home/aisever/maya-ds4-v1181'
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser('~/.hermes/cache/scratch/corpus')
os.makedirs(OUT, exist_ok=True)
tk = Tokenizer.from_file(os.path.join(PACK, 'token' + 'izer.json'))
BOS = 0  # the engine's --ppl ids start with BOS (id 0 = <|begin▁of▁sentence|>)


def ids(text):
    return [BOS] + tk.encode(text, add_special_tokens=False).ids


def write(name, chunks):
    with open(os.path.join(OUT, name + '.ids'), 'w') as f:
        n = 0
        for c in chunks:
            v = ids(c)
            f.write(','.join(map(str, v)) + '\n')
            n += len(v)
    with open(os.path.join(OUT, name + '.txt'), 'w') as f:
        f.write('\n\n'.join(chunks))
    print(f'{name:6} {len(chunks):3} lines {n:7} ids')


def take(path, chars):
    with open(path, errors='replace') as f:
        return f.read(chars)


# ---- prose: wikipedia (the bench's filler source)
wiki = take(os.path.join(OUT, 'wiki.txt'), 1_200_000)
paras = [p for p in wiki.split('\n') if len(p) > 200]
prose, cur = [], ''
for p in paras:
    cur += p + '\n'
    if len(cur) > 60_000:
        prose.append(cur)
        cur = ''
if cur:
    prose.append(cur)
prose = prose[:4]
write('prose', prose)

# ---- code: python + C++ + CUDA from the engine's own tree (real code, comments, strings)
code = [
    take(REPO + '/serve/server.py', 150_000),
    take(REPO + '/src/ds4/ds4_main.cpp', 200_000),
    take(REPO + '/src/ds4/ds4_model.cu', 200_000),
    take(REPO + '/tools/ds4/profile.py', 30_000) + '\n' + take(REPO + '/tools/ds4/k5.py', 40_000) if os.path.exists(REPO + '/tools/ds4/k5.py') else take(REPO + '/serve/server.py', 40_000),
]
write('code', code)

# ---- json: records, tool calls (harness-like), config
random.seed(7)
names = ['Ada', 'Alan', 'Grace', 'Linus', 'Guido', 'Barbara', 'Donald', 'Margaret', 'Dennis', 'Ken', 'Bjarne', 'Anders',
         'Brendan', 'Rasmus', 'Yukihiro', 'Rich', 'John', 'Rob', 'Graydon', 'Lars']
depts = ['engineering', 'design', 'sales', 'support', 'finance', 'people', 'legal', 'research', 'ops', 'marketing']
recs = []
for i in range(700):
    recs.append(json.dumps({'id': i, 'name': random.choice(names), 'department': random.choice(depts),
                            'salary': random.randrange(48, 310) * 1000, 'active': random.random() < 0.8,
                            'hired': f'20{random.randrange(8, 26)}-{random.randrange(1, 13):02d}',
                            'tags': random.sample(depts, 2), 'manager': random.choice(names)}, separators=(',', ':')))
tools = [
    {'type': 'function', 'function': {'name': 'read_file', 'description': 'Read a text file with line numbers',
     'parameters': {'type': 'object', 'properties': {'path': {'type': 'string'}, 'offset': {'type': 'integer'}, 'limit': {'type': 'integer'}}, 'required': ['path']}}},
    {'type': 'function', 'function': {'name': 'terminal', 'description': 'Run a shell command',
     'parameters': {'type': 'object', 'properties': {'command': {'type': 'string'}, 'timeout': {'type': 'integer'}, 'workdir': {'type': 'string'}}, 'required': ['command']}}},
    {'type': 'function', 'function': {'name': 'write_file', 'description': 'Write a file',
     'parameters': {'type': 'object', 'properties': {'path': {'type': 'string'}, 'content': {'type': 'string'}}, 'required': ['path', 'content']}}},
    {'type': 'function', 'function': {'name': 'search_files', 'description': 'Search file contents by regex',
     'parameters': {'type': 'object', 'properties': {'pattern': {'type': 'string'}, 'path': {'type': 'string'}, 'glob': {'type': 'string'}}, 'required': ['pattern']}}},
]
calls = []
for i in range(160):
    t = random.choice(tools)['function']
    args = {'read_file': {'path': '/home/aisever/project/src/main.py', 'offset': 120, 'limit': 80},
            'terminal': {'command': 'python3 bench.py --tokens 400 --runs 2 2>&1 | tail -5', 'timeout': 300},
            'write_file': {'path': '/home/aisever/notes/plan.md', 'content': '# Plan\n\n- step 1: profile the lane\n- step 2: rebuild\n'},
            'search_files': {'pattern': 'DS4_[A-Z_]+', 'path': '/home/aisever/maya-ds4-v1181/src', 'glob': '*.cpp'}}[t['name']]
    calls.append(json.dumps({'role': 'assistant', 'content': None, 'tool_calls': [
        {'id': f'call_{random.randbytes(4).hex()}', 'type': 'function',
         'function': {'name': t['name'], 'arguments': json.dumps(args)}}]}, separators=(',', ':')))
    calls.append(json.dumps({'role': 'tool', 'tool_call_id': f'call_{i:08x}', 'content': 'ok ' + str(random.randrange(10**6))}))
cfgs = []
for i in range(60):
    cfgs.append(json.dumps({'name': f'server-{i}', 'host': '0.0.0.0', 'port': 8080 + i, 'parallel': random.choice([1, 2, 4, 8]),
                            'max_context': random.choice([131072, 262144, 524288, 1048576]), 'tp': 2, 'dspark': True,
                            'flags': {'cache_threads': 4, 'q8_batch': 1, 'require_all_ram': True, 'mmap_experts': False},
                            'notes': None, 'limits': [random.randrange(1, 64) for _ in range(6)]}, indent=1))
json_chunks = ['\n'.join(recs[:240]), '\n'.join(recs[240:]), '\n'.join(tools_json) if False else json.dumps(tools, indent=1) + '\n' + '\n'.join(calls[:110]),
               '\n'.join(calls[110:]) + '\n' + '\n'.join(cfgs[:30]), '\n'.join(cfgs[30:])]
write('json', json_chunks)

# ---- table: markdown + csv
elems = ['Hydrogen', 'Helium', 'Lithium', 'Beryllium', 'Boron', 'Carbon', 'Nitrogen', 'Oxygen', 'Fluorine', 'Neon', 'Sodium',
         'Magnesium', 'Aluminium', 'Silicon', 'Phosphorus', 'Sulfur', 'Chlorine', 'Argon', 'Potassium', 'Calcium']
countries = ['Vietnam', 'Japan', 'Korea', 'Germany', 'France', 'Brazil', 'Canada', 'Australia', 'Egypt', 'Nigeria', 'India',
             'Poland', 'Sweden', 'Mexico', 'Chile', 'Turkey', 'Italy', 'Spain', 'Norway', 'Kenya']
tables = []
for i in range(45):
    rows = ['| # | name | value | share | delta | note |', '|---|---|---:|---:|---:|---|']
    for j in range(24):
        v = random.randrange(100, 90000)
        rows.append(f'| {j + 1} | {random.choice(elems) if i % 2 else random.choice(countries)} | {v:,} | {random.random() * 100:.1f}% | '
                    f'{random.randrange(-500, 500):+d} | {random.choice(["ok", "n/a", "est", "rev", "q"])}. |')
    tables.append('\n'.join(rows))
for i in range(20):
    rows = ['id,region,units,revenue,cost,margin']
    for j in range(30):
        u = random.randrange(10, 5000)
        rev = u * random.randrange(20, 90)
        rows.append(f'{j},{random.choice(depts)},{u},{rev},{int(rev * random.uniform(0.3, 0.8))},{rev - int(rev * random.uniform(0.3, 0.8))}')
    tables.append('\n'.join(rows))
write('table', ['\n\n'.join(tables[:16]), '\n\n'.join(tables[16:32]), '\n\n'.join(tables[32:45]), '\n\n'.join(tables[45:])])
