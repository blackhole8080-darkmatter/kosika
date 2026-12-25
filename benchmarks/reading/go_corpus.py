"""How many functions of Go's standard library can be read. python go_corpus.py dev|test OUT.json"""

import collections
import hashlib
import json
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from kosika.experts import NotYet
from kosika.reading import prove
from kosika.reading_go import Package, read, run_original

half = sys.argv[1]
root = (
    Path(
        subprocess.run(
            ["go", "env", "GOROOT"], capture_output=True, text=True
        ).stdout.strip()
    )
    / "src"
)
dirs = sorted(
    {
        p.parent
        for p in root.rglob("*.go")
        if not {"testdata", "vendor", "cmd", "runtime"} & set(p.relative_to(root).parts)
    }
)
jobs = []
unread = 0


def pack(d):
    ps = [p for p in sorted(d.glob("*.go")) if not p.name.endswith("_test.go")]
    ps = [p for p in ps if "//go:build" not in p.read_text(errors="replace")[:3000]]
    if not ps:
        return None
    try:
        return d, Package(ps)
    except Exception as e:
        return d, str(e)[:100]


with ThreadPoolExecutor(4) as ex:
    packs = [p for p in ex.map(pack, dirs) if p]
for d, p in packs:
    if isinstance(p, str):
        unread += 1
        continue
    for n, f in p.functions.items():
        key = f"{d.relative_to(root)}.{n}"
        if (int(hashlib.sha256(key.encode()).hexdigest(), 16) % 2 == 0) != (
            half == "dev"
        ):
            continue
        ty = f["Type"]
        fields = [x for x in ty["Params"]["List"]] + (
            ty.get("Results") or {"List": []}
        )["List"]
        if not (ty.get("Results") or {}).get("List") or "TypeParams" in ty:
            continue
        try:
            for x in fields:
                p.type(
                    x["Type"].get("Elt") if x["Type"]["is"] == "Ellipsis" else x["Type"]
                )
        except NotYet:
            continue
        jobs.append((key, p, n))


def one(j):
    key, p, n = j
    try:
        r = prove(read(p, n), run_original, 1)
        return (
            key,
            ("plain" if r.proved and r.plain_only else "ok" if r.proved else "no"),
            r.reason,
        )
    except NotYet as e:
        return key, "no", "not yet: " + str(e)
    except Exception as e:
        return key, "crash", type(e).__name__ + " " + str(e)[:150]


t = time.time()
with ThreadPoolExecutor(4) as ex:
    out = list(ex.map(one, jobs))
json.dump(out, open(sys.argv[2], "w"))
print(
    half,
    "packages",
    len(packs),
    "unreadable",
    unread,
    "functions",
    len(jobs),
    collections.Counter(o[1] for o in out),
    round(time.time() - t),
)
if half == "dev":
    for k, v in collections.Counter(
        o[2][:90] for o in out if o[1] in ("no", "crash")
    ).most_common(60):
        print(v, k)
