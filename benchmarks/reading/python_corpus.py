"""How many typed Python functions on this machine can be read. python python_corpus.py dev|test OUT.json"""

import ast
import collections
import glob
import hashlib
import json
import sys
import sysconfig
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from kosika.reading_python import Module, read_source

half = sys.argv[1]
files = []
for pat in [
    str(ROOT / "kosika/**/*.py"),
    sysconfig.get_paths()["stdlib"] + "/*.py",
    sysconfig.get_paths()["purelib"] + "/**/*.py",
]:
    files += sorted(glob.glob(pat, recursive=True))


def one(f):
    out = []
    if "/kosika/reading" in f or "/tests/" in f:
        return out
    try:
        src = open(f, encoding="utf-8").read()
        m = Module(src)
    except Exception:
        return out
    for n, node in m.functions.items():
        h = hashlib.sha1((f.split("/")[-1] + n + ast.unparse(node)).encode()).digest()[
            0
        ]
        if ("dev" if h < 128 else "test") != half:
            continue
        a = [*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs]
        if node.args.vararg or node.args.kwarg or node.returns is None:
            continue
        try:
            ks = [m.type(x.annotation) for x in a] + [m.type(node.returns)]
        except Exception:
            continue
        if ks[-1] == "Null" or len(ks) < 2 or any("#" in k for k in ks[:-1]):
            continue
        try:
            r = read_source(src, [n])[0]
            out.append((f, n, r.proved, r.plain_only, r.reason, r.answered))
        except Exception as e:
            import traceback

            out.append(
                (
                    f,
                    n,
                    False,
                    False,
                    "CRASH "
                    + type(e).__name__
                    + " "
                    + str(e)[:80]
                    + traceback.format_exc()[-250:],
                    0,
                )
            )
    return out


if __name__ == "__main__":
    t = time.time()
    with ProcessPoolExecutor(4) as x:
        res = [r for o in x.map(one, files, chunksize=8) for r in o]
    seen = set()
    u = []
    for r in res:
        if (r[1], r[0].split("/")[-1]) in seen:
            continue
        seen.add((r[1], r[0].split("/")[-1]))
        u.append(r)
    json.dump(u, open(sys.argv[2], "w"))
    c = collections.Counter(
        "proved" if r[2] and not r[3] else "plain" if r[2] else r[4].split(":")[0][:28]
        for r in u
    )
    print(len(u), c, round(time.time() - t))
    for k, v in collections.Counter(
        r[4][:95] for r in u if not r[2] and r[4].startswith("not yet")
    ).most_common(45):
        print(v, k)
    for r in u:
        if not r[2] and not r[4].startswith("not yet") and "too few" not in r[4]:
            print("*", r[1], r[4][:330])
