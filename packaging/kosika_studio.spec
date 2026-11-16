# Kosika Studio as a program a person can double-click.
#
#     python -m PyInstaller packaging/kosika_studio.spec --noconfirm
#
# It builds a folder, dist/Kosika Studio, whose "Kosika Studio.exe" opens the
# app: no console, its own window, its own icon. Everything the app reads at
# run time has to be here, because a frozen program has no project folder
# around it:
#
#   kosika/app_assets   the page, its fonts and its mascots
#   kosika/std          the standard library, for agents that import it
#   examples/virtual_models
#                       the virtual model router the app starts in-process,
#                       with its router.json and the daily coder's smarter.py
#
# The router is loaded by path rather than imported at build time, so its
# modules are shipped as data: a program frozen with them inside can still
# read them from the folder beside it.

from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

ROOT = Path(SPECPATH).parent  # SPECPATH is packaging/, where this file is

#: The router's own files: the program the app loads by path, the two modules
#: it imports from beside itself, its config, and the Kosika program it runs to
#: order models for Kosika's own asks. Nothing else in examples/ is needed.
ROUTER_FILES = (
    "learning_router.py",
    "router.py",
    "smarter.py",
    "router.json",
    "choose.kos",
    "kosika-specialist.json",
)

datas = [
    (str(ROOT / "kosika" / "app_assets"), "kosika/app_assets"),
    (str(ROOT / "kosika" / "std"), "kosika/std"),
    *[
        (str(ROOT / "examples" / "virtual_models" / name), "examples/virtual_models")
        for name in ROUTER_FILES
        if (ROOT / "examples" / "virtual_models" / name).is_file()
    ],
]

hiddenimports = [
    *collect_submodules("webview"),
    "clr",
    "pythonnet",
    "clr_loader",
    "bottle",
    "proxy_tools",
]

a = Analysis(
    [str(ROOT / "packaging" / "studio.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    # The Studio window reads the page, runs the router and talks HTTP with
    # the standard library. The books-and-charts stack below is reachable from
    # the command line's lazier corners and would add most of a gigabyte to an
    # app that never touches it: excluded, and the log says at once if one of
    # them turns out to be needed.
    excludes=[
        "tkinter.test",
        "pytest",
        "_pytest",
        "pandas",
        "matplotlib",
        "openpyxl",
        "xlsxwriter",
        "duckdb",
        "uvicorn",
        "fastapi",
        "starlette",
        "langchain",
        "langchain_core",
        "langchain_community",
        "langgraph",
        "transformers",
        "torch",
        "sklearn",
        "scipy",
        "IPython",
        "jupyter",
        "notebook",
    ],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Kosika Studio",
    debug=False,
    strip=False,
    upx=False,
    console=False,
    icon=str(ROOT / "packaging" / "kosika.ico"),
)

collection = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="Kosika Studio",
)
