"""The scorecard runs a suite against a model server and keeps the numbers."""

from __future__ import annotations

import http.server
import importlib.util
import json
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _scorecard():
    spec = importlib.util.spec_from_file_location(
        "scorecard", ROOT / "benchmarks" / "scorecard.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class _Ollama(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        read = sum(len(m.get("content") or "") for m in body["messages"]) // 4
        reply = {
            "model": body["model"],
            "message": {"role": "assistant", "content": "```kosika\nworkflow main() -> Text {\n    return \"hi\"\n}\n```"},
            "done": True,
            "prompt_eval_count": read,
            "eval_count": 20,
        }
        data = json.dumps(reply).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def test_builder_suite_keeps_passes_time_and_tokens_read():
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Ollama)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        url = f"http://127.0.0.1:{server.server_address[1]}"
        result = _scorecard().builder("fake:1b", url, quick=True)
    finally:
        server.shutdown()
    assert result["ran"] is True
    assert result["tasks"] == 5
    assert result["passed"] == 0
    assert result["attempts"] == 10
    # every attempt resends the language guide: thousands of tokens read
    assert result["read_per_attempt"] > 1000
    assert result["written_tokens"] == 200


def test_a_suite_that_cannot_run_is_not_scored_as_zero():
    card = _scorecard()
    text = card.line("fresh", {"ran": False, "why": ["missing trial-agents.md"]})
    assert "not run" in text and "0/" not in text
