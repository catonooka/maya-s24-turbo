# Build maya-ds4 from the upstream v1.1.81 worktree using maya.py's own compile_engine.
import sys, os
from pathlib import Path
ROOT = Path("/home/aisever/maya-ds4-v1181")
os.chdir(ROOT); sys.path.insert(0, str(ROOT))
import maya
src = maya.S.source_hash(maya.S.ENGINE_SOURCES)
llama = ROOT / "third_party" / "llama.cpp"
print("src hash:", src, flush=True)
r = maya.compile_engine([86], [0, 1, 2, 3], "/usr/local/cuda/bin/nvcc", None, llama, src, target="maya-ds4")
print("compile_engine ->", r, flush=True)
sys.exit(0 if r is not None else 1)
