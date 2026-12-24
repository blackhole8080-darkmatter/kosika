"""Build and replay a study site for every brief in a folder, and keep the
result of each: does it pass its checks, and does the replay come out the same?

    python benchmarks/study_sites/run.py benchmarks/study_sites/practice --out FOLDER

FOLDER must be new. Each brief gets a run (site, test record, picture) and a
replay made from the record alone. The table is also written to results.json.
"""

from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from kosika import study_site  # noqa: E402


def one(brief: Path, out: Path) -> dict[str, Any]:
    place = out / brief.stem
    try:
        record = study_site.propose(brief.read_text(encoding="utf-8"), place)
    except study_site.StudyError as exc:
        return {"brief": brief.stem, "state": "no plan", "told": str(exc)}
    record = study_site.build(record["run"], place, yes="the benchmark")
    read, last = record["plan"]["read"], record["attempts"][-1]
    row = {"brief": brief.stem, "brief_sha256": record["asked"]["sha256"], "run": record["run"], "state": record["state"], "told": record["told"],
           "checks": len(last["checks"]), "passed": sum(c["passed"] for c in last["checks"]), "mends": [m["does"] for m in last["mend"]],
           "built": [w["kind"] for w in read["wishes"] if w["on"]], "cannot": [c["what"] for c in read["cannot"]], "not_understood": read["unsure"], "for_you_to_judge": read["yours"]}
    if record["state"] in ("passed", "failed"):
        again = study_site.replay(study_site.load(place / record["run"]), place / "replay")
        row["replay_same"], row["replay_told"] = again["same"], again["told"]
    return row


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("briefs", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--only", nargs="*", help="Names of briefs, without .txt")
    args = parser.parse_args()
    args.out.mkdir(parents=True)
    briefs = [b for b in sorted(args.briefs.glob("*.txt")) if not args.only or b.stem in args.only]
    with ThreadPoolExecutor(3) as pool:
        rows = list(pool.map(lambda b: one(b, args.out), briefs))
    (args.out / "results.json").write_text(json.dumps(rows, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    for row in rows:
        print(f"{row['brief']:10} {row['state']:9} {row.get('passed', 0)}/{row.get('checks', 0)} checks, {len(row.get('mends', []))} mend(s), replay {'same' if row.get('replay_same') else 'DIFFERENT' if 'replay_same' in row else 'none'}")
        for name in ("cannot", "not_understood"):
            if row.get(name):
                print(f"{'':10} {name.replace('_', ' ')}: {'; '.join(row[name])}")
        if row["state"] != "passed":
            print(f"{'':10} {row['told']}")
    return 0 if all(r["state"] == "passed" and r.get("replay_same") for r in rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
