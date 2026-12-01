#!/usr/bin/env bash
# Build studio.html from studio.kos. The page is one body and its shelf of
# motions, written by Kosika; this script only carries the text out.
set -euo pipefail
cd "$(dirname "$0")"
ROOT="$(cd ../../.. && pwd)"
cd "$ROOT"
python -m kosika.cli run examples/agents/anime/studio.kos --workflow studio \
  --max-function-calls 1000000 \
  --result-json examples/agents/anime/_studio.json \
  --trace examples/agents/anime/_studio.jsonl
cd examples/agents/anime
python - <<'PY'
import json
from pathlib import Path

raw = json.loads(Path("_studio.json").read_text(encoding="utf-8"))
result = raw.get("result", raw)
html = result.get("html") or ""
if not html:
    ok = result.get("json") or ""
    try:
        html = json.loads(ok).get("html", "")
    except Exception:
        html = ""
if not html:
    raise SystemExit("studio.kos returned no html: " + repr(list(result))[:200])
Path("studio.html").write_text(html, encoding="utf-8")
print("studio.html %d bytes" % len(html))
PY
rm -f _studio.json _studio.jsonl
