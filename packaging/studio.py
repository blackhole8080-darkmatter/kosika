"""The packaged app's way in: Kosika Studio, with no console and its own window.

PyInstaller starts this file; `desktop_app.main` then makes the starter agents
if there are none, starts Kosika's virtual model router in this process, opens
the window and ends the app when the window closes. Nothing here grants
anything: agents still cannot read a folder, start a program or reach a site
until it is chosen in Studio's Permissions page.

    packaging/build.ps1            # build the app into dist/Kosika Studio
    "dist/Kosika Studio/Kosika Studio.exe"
    "dist/Kosika Studio/Kosika Studio.exe" --self-test 8   # open, look, close
"""

from __future__ import annotations

import sys

from kosika.desktop_app import main

if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
