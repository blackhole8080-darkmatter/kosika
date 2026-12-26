"""Exercise the built Tejas pages with Chromium offline (optional: websocket-client)."""
from __future__ import annotations

import argparse
import base64
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
from urllib.request import urlopen

import websocket


def until(fn, label: str, seconds: float = 45):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        result = fn()
        if result:
            return result
        time.sleep(0.05)
    raise AssertionError(f"Timed out: {label}")


def verify(output: Path, evidence: Path, executable: str) -> None:
    with tempfile.TemporaryDirectory(prefix="tejas-browser-", ignore_cleanup_errors=True) as profile:
        launch = [executable, "--headless", "--disable-background-networking", "--no-first-run",
                  "--remote-debugging-port=0", "--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", f"--user-data-dir={profile}", "about:blank"]
        if os.environ.get("TEJAS_TEST_NO_SANDBOX") == "1":
            launch.insert(1, "--no-sandbox")
        with tempfile.TemporaryFile() as chrome_log:
            chrome = subprocess.Popen(launch, stdout=chrome_log, stderr=chrome_log)
            try:
                port_file = Path(profile) / "DevToolsActivePort"
                until(lambda: port_file.exists() or chrome.poll() is not None, "Chromium startup")
                if chrome.poll() is not None:
                    chrome_log.seek(0)
                    raise RuntimeError(chrome_log.read().decode(errors="replace"))
                port = port_file.read_text().splitlines()[0]
                with urlopen(f"http://127.0.0.1:{port}/json/list", timeout=5) as listing:
                    tab = json.load(listing)[0]
                ws = websocket.create_connection(tab["webSocketDebuggerUrl"], timeout=30, suppress_origin=True)
                try:
                    exercise(ws, output, evidence)
                finally:
                    ws.close()
            finally:
                chrome.terminate()
                try:
                    chrome.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    chrome.kill()
                    chrome.wait()


def exercise(ws, output: Path, evidence: Path) -> None:
    sequence = 0

    def cmd(method, **params):
        nonlocal sequence
        sequence += 1
        ws.send(json.dumps(dict(id=sequence, method=method, params=params)))
        while True:
            result = json.loads(ws.recv())
            if result.get("id") == sequence:
                if "error" in result:
                    raise RuntimeError(result["error"])
                return result["result"]

    def js(expression):
        result = cmd("Runtime.evaluate", expression=expression, returnByValue=True)
        if "exceptionDetails" in result:
            raise AssertionError((expression, result["exceptionDetails"]))
        return result["result"].get("value")

    def nav(page):
        cmd("Page.navigate", url=(output / page).as_uri())

    def width(w, h):
        cmd("Emulation.setDeviceMetricsOverride", width=w, height=h, deviceScaleFactor=1, mobile=False)

    def shot(name):
        image = cmd("Page.captureScreenshot", format="png")["data"]
        (evidence / f"{name}.png").write_bytes(base64.b64decode(image))

    cmd("Page.enable")
    cmd("Network.enable")
    cmd("Network.emulateNetworkConditions", offline=True, latency=0, downloadThroughput=0, uploadThroughput=0)
    width(1260, 790)
    nav("Kosika-Maya-Transparent-Roster.html")

    def roster_ready():
        check = js("window.labCheck?.()")
        if check and check["stage"] == "error":
            raise AssertionError(check)
        return check and check["stage"] == "projected"

    until(roster_ready, "roster projects")
    assert js("labCheck().theme==='glass' && tejasBytes.length===83552")
    assert js("getComputedStyle(document.documentElement).getPropertyValue('--nexus-tone').trim()==='#73e9ff'")
    js("document.getElementById('roster').click()")
    assert js("getComputedStyle(lineup).backdropFilter.startsWith('blur(2px)')")
    shot("tejas-roster")
    for role in ("kosi", "nexus", "medic"):
        js(f'document.querySelector("[data-pick={role}]").click()')
        assert js("lineup.dataset.focus") == role
        if role == "nexus":
            assert js("rosterTitle.textContent==='ORION Tejas' && orbDetail.textContent.includes('Orchestrated Reasoning')")
            shot("tejas-orion")
        js("returnRoster.click()")
    js("previewOverlap.click()")
    until(lambda: js("agentLight.dataset.overlap==='true' && Number(getComputedStyle(agentLight).opacity)>.95"), "edge overlap")
    assert js("presenceStatus.textContent==='Preview · Kosi + ORION'")
    js("document.getElementById('stop').click()")
    until(lambda: js("agentLight.dataset.overlap==='false' && getComputedStyle(agentLight).opacity==='0'"), "edge off")
    for item in ("petal", "shell", "figure"):
        print(f"Testing roster entry {item}", flush=True)
        js(f'document.querySelector("[data-id={item}]").click()')
        until(roster_ready, item)
    for w in (390, 320):
        width(w, 844)
        assert js(f"openBasin.getBoundingClientRect().right<={w}")
    width(1260, 790)
    js("document.getElementById('roster').click();document.querySelector('[data-pick=kosi]').click();openMorph.click()")
    until(lambda: js("window.morphDemo?.state()"), "morph page from roster link")
    assert js("morphDemo.state().count===2400 && morphDemo.state().dustPhases===12 && morphDemo.state().phases===5")
    for i, form in enumerate(("dust", "liquid", "knot", "crystal")):
        js(f"document.querySelectorAll('[data-form]')[{i}].click()")
        assert js("morphDemo.state().form") == i
        shot(f"tejas-morph-{form}")
    for w in (390, 320):
        width(w, 844)
        assert js(f"controls.getBoundingClientRect().right<={w}")
    cmd("Emulation.setEmulatedMedia", features=[{"name": "prefers-reduced-motion", "value": "reduce"}])
    cmd("Page.reload")
    until(lambda: js("window.morphDemo?.state()"), "reduced motion reload")
    assert js("!morphDemo.state().run")
    print("PASS roster: Frosted Light, ORION, all catalog items, overlap/Stop, mobile bounds and morph link")
    print("PASS morph: 2,400 IDs, all four forms, mobile bounds, reduced motion")
    width(1320, 830)
    nav("Kosika-Asterion-Tejas-Basin-HD.html")

    def run_ready():
        v = js("window.basinCheck?.()")
        if v and v["status"] == "error":
            raise AssertionError((v, js("window.basinError")))
        return v if v and v["status"] == "ready" else None

    dual = until(run_ready, "Basin dual release", 105)
    assert dual["length"] == 65 and dual["surfaceSplats"] == 2961
    assert dual["metrics"]["maxCfl"] < 1 and dual["metrics"]["drift"] < 1e-8
    js("scrub.value=24;scrub.dispatchEvent(new Event('input'));tracerView.click()")
    assert js("basinCheck().mode==='trails' && basinCheck().frame===24 && scales.hidden")
    shot("tejas-basin-trails")
    js("mesh.click()")
    assert js("basinCheck().mode==='mesh' && basinCheck().frame===24 && basinCheck().job===1")
    js("particles.click();receipt.open=true")
    shot("tejas-basin-receipt")
    js("receipt.open=false;document.querySelector('[data-case=single]').click()")
    single = until(run_ready, "Basin single release", 105)
    assert single["caseId"] == "single" and single["trail"] != dual["trail"]
    assert single["metrics"]["maxCfl"] < 1 and single["metrics"]["drift"] < 1e-8
    for w in (390, 320):
        width(w, 844)
        assert js(f"scrub.getBoundingClientRect().right<={w} && document.getElementById('reset').getBoundingClientRect().right<={w}")
    shot("tejas-basin-mobile")
    js("document.querySelector('[data-case=dual]').click();document.getElementById('stop').click()")
    assert js("basinCheck().status==='stopped'&&basinCheck().length===0")
    print("PASS Basin: two offline releases, view switching, traces differ, responsive bounds and Stop")
    for run in (dual, single):
        print(run["caseId"], run["metrics"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output_dir", type=Path)
    parser.add_argument("--evidence-dir", required=True, type=Path)
    parser.add_argument("--chrome", default=shutil.which("google-chrome") or shutil.which("chromium"))
    args = parser.parse_args()
    if not args.chrome:
        parser.error("Pass the path to a Chromium executable with --chrome.")
    args.evidence_dir.mkdir(parents=True, exist_ok=True)
    verify(args.output_dir.resolve(), args.evidence_dir, args.chrome)


if __name__ == "__main__":
    main()
