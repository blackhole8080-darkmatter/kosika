"""Live apps: the examples pass in both engines, and a saved page runs alone."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from kosika import play
from kosika.engines import EngineError, native_binary

ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = sorted((ROOT / "examples" / "live").glob("*.kos"))

# Starts the page's engine as the page does, without a browser.
ALONE = """
const fs = require("fs"), zlib = require("zlib");
const page = fs.readFileSync(process.argv[2], "utf8");
const part = (id) => page.split(`id="${id}">`)[1].split("</script>")[0];
(0, eval)(page.split("<script>")[1].split("</script>")[0]);
globalThis.document = {};
globalThis.kosikaApp = part("app");
const go = new Go();
globalThis.kosikaReady = () => {
  const seen = [kosikaOpen(), kosikaEvent(JSON.stringify({ name: "play" }))];
  for (let i = 0; i < 9; i++) seen.push(kosikaEvent(JSON.stringify({ name: "tick", seconds: 0.1, held: ["left"] })));
  fs.writeFileSync(process.argv[3], JSON.stringify(seen.map(JSON.parse)));
  process.exit(0);
};
WebAssembly.instantiate(zlib.gunzipSync(Buffer.from(part("engine"), "base64")), go.importObject)
  .then(({ instance }) => go.run(instance));
"""


class LiveAppTests(unittest.TestCase):
    def test_the_examples_pass_in_both_engines(self) -> None:
        self.assertGreaterEqual(len(EXAMPLES), 2)
        engines = [[sys.executable, "-m", "kosika.cli"]]
        go = native_binary()
        if go is not None:
            engines.append([str(go)])
        for file in EXAMPLES:
            for engine in engines:
                with self.subTest(file=file.name, engine=engine[-1]):
                    done = subprocess.run([*engine, "test", str(file)], cwd=ROOT, capture_output=True, text=True, check=False)
                    self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_without_go_saving_says_what_is_missing(self) -> None:
        with (
            patch.object(play, "native_build_path", return_value=ROOT / "no-such-folder" / "kosika-native"),
            patch.object(play.shutil, "which", return_value=None),
            self.assertRaisesRegex(EngineError, "needs Go"),
        ):
            play.browser_engine()

    def test_a_plain_install_says_the_source_is_missing_not_go(self) -> None:
        with patch.object(play, "NATIVE_SOURCE", ROOT / "nowhere"), patch.object(
            play, "get", lambda _: Mock(**{"command.return_value": None})
        ):
            for save in (None, Path("page.html")):
                with self.assertRaisesRegex(EngineError, "source did not come with this install"):
                    play.play(EXAMPLES[0], 8620, save)

    @unittest.skipIf(os.name == "nt", "the page is the same on every system, and is built once")
    @unittest.skipUnless(shutil.which("go") and shutil.which("node"), "needs Go and Node")
    def test_a_saved_page_runs_the_game_by_itself(self) -> None:
        import tempfile

        with tempfile.TemporaryDirectory() as folder:
            page, seen = Path(folder) / "game.html", Path(folder) / "seen.json"
            self.assertEqual(play.play(ROOT / "examples" / "live" / "lanterns.kos", 0, page), 0)
            text = page.read_text(encoding="utf-8")
            self.assertIsNone(re.search(r"""(src|href)=["']?http""", text))
            script = Path(folder) / "alone.js"
            script.write_text(ALONE, encoding="utf-8")
            subprocess.run(["node", str(script), str(page), str(seen)], check=True, timeout=120)
            answers = json.loads(seen.read_text(encoding="utf-8"))
        self.assertEqual({answer["problem"] for answer in answers}, {""})
        self.assertEqual(answers[0]["view"]["ticks"], 0)
        self.assertEqual(answers[1]["view"]["ticks"], 60)

        def boat(answer: dict) -> float:
            return answer["view"]["items"][2]["drawn"][-2]["x"]

        self.assertEqual(boat(answers[1]), 270)
        self.assertEqual(boat(answers[-1]), 0)


if __name__ == "__main__":
    unittest.main()
