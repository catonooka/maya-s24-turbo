#!/usr/bin/env python3
"""mkconfig.py ROUND CFG_PATH [--describe]
Writes the serving config for a round from the fork's base config (paths, sampling, installer) with the
upstream v1.1.81 engine. Round = base (R0..R6) followed by optional +KEY=VAL / -KEY (env) and +arg:--flag=val.
--describe prints the knobs of the round (no write)."""
import json, sys, copy

BASE = "/home/aisever/maya-glm3/dsv41-uncens-4x3090.json"
TREE = "/home/aisever/maya-ds4-v1181"

ROUNDS = {
    "R0": {"env": {}, "args": {}, "desc": "v1.1.81 stock, same knobs as the fork (CUM 0.15, conf 0.05)"},
    "R1": {"env": {"MAYA_DS4_DSPARK_CUM": "0.35", "DS4_DSPARK_SAMPLE": "1"},
           "args": {"--dspark-conf": "0.35"}, "desc": "R0 + DSpark tuned for T=1: CUM 0.35 + DSPARK_SAMPLE + dspark-conf 0.35"},
    "R2": {"env": {"MAYA_DS4_AR2_DECODE": "2"}, "args": {}, "desc": "R1 + AR2_DECODE=2 (FP16 wire decode all-reduce)"},
    "R3": {"env": {"DS4_SPLIT": "17,20,3@0"}, "args": {}, "desc": "R2 + DS4_SPLIT 17,20,3@0"},
    "R4": {"env": {"DS4_CHUNK_AUTO": "1", "DS4_YOCO_FLOW": "1"}, "args": {}, "desc": "R3 + CHUNK_AUTO + YOCO_FLOW"},
    "R5": {"env": {"DS4_SPLIT": "14,20,6@0"}, "args": {}, "desc": "R4 with split 14,20,6@0"},
    "R6": {"env": {"DS4_SPLIT": None}, "args": {}, "desc": "R4 minus DS4_SPLIT (auto split)"},
}

def build(spec):
    rounds, mods = spec.split("+", 1) if "+" in spec else (spec, "")
    parts = rounds.split("+")
    env, args, desc = {}, {}, []
    for p in parts:  # R1..R4 chain: each base includes the previous
        pass
    # chain: every Rn includes R(n-1)'s knobs (R5/R6 are R4 variants)
    order = ["R0", "R1", "R2", "R3", "R4"]
    name = parts[0]
    chain = order[: order.index(name) + 1] if name in order else (order if name in ("R5", "R6") else [])
    for r in chain:
        for k, v in ROUNDS[r]["env"].items():
            if v is None: env.pop(k, None)
            else: env[k] = v
        args.update(ROUNDS[r]["args"])
    if name in ("R5", "R6"):
        for k, v in ROUNDS[name]["env"].items():
            if v is None: env.pop(k, None)
            else: env[k] = v
        args.update(ROUNDS[name]["args"])
    desc.append(ROUNDS[name]["desc"])
    for m in (mods.split("+") if mods else []):
        if m.startswith("arg:"):
            f, _, v = m[4:].partition("="); args[f] = v; desc.append(f"{f}={v}")
        elif "=" in m:
            k, _, v = m.partition("=")
            if k == "DS4_SPLIT": v = v.replace("_", ",")  # the campaign's round separator is the comma
            env[k] = v; desc.append(f"{k}={v}")
        else:
            env.pop(m, None); desc.append(f"-{m}")
    cfg = json.load(open(BASE))
    cfg["exe"] = f"{TREE}/build/maya-ds4"
    cfg["cwd"] = TREE
    env_all = dict(cfg.get("env") or {}); env_all.update(env)
    cfg["env"] = env_all
    a = cfg["args"]
    for f, v in args.items():
        if f in a: a[a.index(f) + 1] = v
        else: a += [f, v]
    return cfg, "; ".join(desc)

if __name__ == "__main__":
    spec = sys.argv[1]
    cfg, desc = build(spec)
    if "--describe" in sys.argv:
        print(desc); sys.exit(0)
    json.dump(cfg, open(sys.argv[2], "w"), indent=1, ensure_ascii=False)
    print("config:", sys.argv[2], "| env:", {k: v for k, v in cfg["env"].items() if k not in json.load(open(BASE))["env"]},
          "| dspark-conf:", cfg["args"][cfg["args"].index("--dspark-conf") + 1])
