# Kosika Studio as a Windows app

The app is Kosika Studio in a window of its own, with Kosika's virtual model
router started inside the same process, so opening it lets you talk to an agent
without naming a model.

## Build

```text
python -m pip install pyinstaller
powershell -ExecutionPolicy Bypass -File packaging\build.ps1
```

That writes `dist\Kosika Studio\Kosika Studio.exe` and the folder beside it.

## Check it without touching it

```text
"dist\Kosika Studio\Kosika Studio.exe" --self-test 8
```

The window opens, the page is asked what it drew, the window closes, and the
answer goes to `%LOCALAPPDATA%\kosika\studio.log`. Nothing is left running.

## Install

```text
"dist\Kosika Studio\Kosika Studio.exe" --install
```

It copies itself to `%LOCALAPPDATA%\Programs\Kosika Studio`, puts a shortcut on
the Desktop and in the Start menu, and points them at that copy — a running
program cannot replace itself on Windows, so the installed copy is what the
shortcuts start. The build folder can then be deleted.

To take it away: delete the two shortcuts and
`%LOCALAPPDATA%\Programs\Kosika Studio`. Nothing else is written outside
`%LOCALAPPDATA%\kosika` (icon, log, window storage) and `~/KosikaAgents`
(the starter agents the app makes on first start).

## What a frozen app has to carry

Everything it reads at run time, because there is no project folder around it:

| carried | why |
| --- | --- |
| `kosika/app_assets` | the page, its fonts, the mascots |
| `kosika/std` | the standard library for agents that import it |
| `examples/virtual_models/{learning_router,router,smarter}.py`, `router.json`, `choose.kos` | the router the app starts in-process, loaded by path |

`kosika_studio.spec` lists them; a new file the app reads at run time has to be
added there or it will be missing only in the packaged build.
