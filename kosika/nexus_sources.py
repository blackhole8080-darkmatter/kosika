"""What Nexus reads on the internet, and what it takes from it.

It reads only the addresses made here (READS), one GET each, with no sign-in
and nothing sent. A page is written by a stranger, so it is only ever read as
data: Python files are parsed, never run or imported, and nothing on a page
can choose an address, an action or a file.

Two things are taken:

  finds   small functions other languages' libraries have, each with worked
          examples its own authors published. The examples are the exam a
          Kosika version must pass, so no model marks its own work.
  ideas   new research papers, news from the makers and new versions of software Nexus uses. These
          are too big to build alone: they are told, never acted on.
"""

from __future__ import annotations

import ast
import doctest
import json
import re
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path
from typing import Any, Callable

RAW = "https://raw.githubusercontent.com/"
ALGORITHMS = "TheAlgorithms/Python/master/"
#: The only addresses read: (site, path must start with one of these).
READS = {
    "raw.githubusercontent.com": ("/TheAlgorithms/Python/master/", "/more-itertools/more-itertools/master/",
                                  "/mahmoud/boltons/master/", "/jpvanhal/inflection/master/", "/pytoolz/toolz/master/"),
    "export.arxiv.org": ("/api/query",),
    "pypi.org": ("/pypi/",),
}
MOST_BYTES = 2_000_000
#: Single library files, with the licence they are published under.
LIBRARIES = (
    ("more-itertools/more-itertools/master/more_itertools/more.py", "MIT"),
    ("more-itertools/more-itertools/master/more_itertools/recipes.py", "MIT"),
    ("mahmoud/boltons/master/boltons/strutils.py", "BSD-3-Clause"),
    ("mahmoud/boltons/master/boltons/iterutils.py", "BSD-3-Clause"),
    ("mahmoud/boltons/master/boltons/mathutils.py", "BSD-3-Clause"),
    ("jpvanhal/inflection/master/inflection/__init__.py", "MIT"),
    ("pytoolz/toolz/master/toolz/itertoolz.py", "BSD-3-Clause"),
)
#: Folders of TheAlgorithms/Python (MIT) that fit what Kosika is for.
FOLDERS = ("strings", "maths", "networking_flow", "neural_network", "machine_learning", "scheduling", "conversions",
           "linear_algebra", "searches", "financial", "geometry", "physics", "quantum", "bit_manipulation",
           "boolean_algebra", "dynamic_programming", "greedy_methods", "fuzzy_logic", "electronics", "other")
#: Software Nexus runs on; a new version is worth a look.
WATCHED = ("pydantic-ai", "fastmcp", "mcp", "ollama")
PAPERS = ("http" + "s://export.arxiv.org/api/query?search_query=cat:cs.PL+OR+cat:cs.MA+OR+cat:cs.SE+OR+cat:cs.CL"
          "&sortBy=submittedDate&sortOrder=descending&max_results=60")

#: Public feeds of the people who make the software and the models. Sanjaya
#: (kosika-agents, agents/news) reads them, only on these sites.
FEEDS = (("Go", "https://go.dev/blog/feed.atom"), ("Rust", "https://blog.rust-lang.org/feed.xml"), ("Hugging Face", "https://huggingface.co/blog/feed.xml"),
         ("OpenAI", "https://openai.com/news/rss.xml"), ("Ollama", "https://github.com/ollama/ollama/releases.atom"))
Get = Callable[[str], str]


class NotRead(OSError):
    """A page was refused or did not answer."""


def allowed(url: str) -> bool:
    parts = urllib.parse.urlsplit(url)
    return (parts.scheme == "https" and not parts.username and parts.port in (None, 443) and ".." not in parts.path
            and any(parts.path.startswith(start) for start in READS.get(parts.hostname or "", ())))


class _Stay(urllib.request.HTTPRedirectHandler):
    """A redirect is followed only to an address that is itself allowed."""

    def redirect_request(self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str) -> Any:
        if not allowed(newurl):
            raise NotRead(f"{req.host} sent me to another place, which I do not follow")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def get(url: str) -> str:
    if not allowed(url):
        raise NotRead(f"{urllib.parse.urlsplit(url).hostname} is not on my reading list")
    request = urllib.request.Request(url, headers={"User-Agent": "kosika-nexus"})
    try:
        with urllib.request.build_opener(_Stay).open(request, timeout=30) as answer:
            data = answer.read(MOST_BYTES + 1)
    except NotRead:
        raise
    except (urllib.error.URLError, OSError) as exc:
        raise NotRead(f"{urllib.parse.urlsplit(url).hostname} did not answer") from exc
    if len(data) > MOST_BYTES:
        raise NotRead("the page is too big")
    return data.decode("utf-8", "replace")


# ------------------------------------------------------------- functions

def _kind(value: Any) -> str | None:
    """The Kosika type of a plain value, or None when it has no simple one."""

    if isinstance(value, bool):
        return "Bool"
    if isinstance(value, (int, float)):
        return "Number" if value == value and abs(value) < 1e12 and len(repr(value)) <= 14 else None
    if isinstance(value, str):
        return "Text" if len(value) <= 200 and all(c == "\n" or c.isprintable() for c in value) else None
    if isinstance(value, (list, tuple)) and len(value) <= 40:
        inside = {_kind(v) for v in value}
        if len(inside) == 1 and inside <= {"Text", "Number", "Bool"}:
            return f"{inside.pop()}[]"
        return "[]" if not value else None
    return None


def _one_type(values: list[Any]) -> str | None:
    kinds = {_kind(v) for v in values}
    if "[]" in kinds and len(kinds) == 2:
        kinds.discard("[]")
    only = kinds.pop() if len(kinds) == 1 else None
    return None if only == "[]" else only


def literal(value: Any) -> str:
    """A plain value as it is written in Kosika."""

    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (list, tuple)):
        return "[" + ", ".join(literal(v) for v in value) + "]"
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    return format(value, "f").rstrip("0").rstrip(".") if isinstance(value, float) and "e" in repr(value) else repr(value)


def snake(name: str) -> str:
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", name).strip("_").lower()


def _about(doc: str) -> str:
    """What the function does, in its author's words, before the examples."""

    kept: list[str] = []
    for line in doc.strip().splitlines():
        text = line.strip()
        if text.startswith((">>>", "@", "Args", "Arg:", "Parameters", ":param", "Return", "Examples", "Example", "Source", "Wikipedia", "Reference")):
            if kept:
                break
            continue
        kept.append(re.sub(r"https?://\S+", "", text))
    return " ".join(" ".join(kept).replace("``", "").replace("`", "").split())[:400]


def finds_in(source: str, link: str, licence: str) -> list[dict[str, Any]]:
    """The functions of a Python file whose published examples are plain
    values. The file is parsed, never run."""

    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError, RecursionError):
        return []
    found = []
    for node in tree.body:
        if not isinstance(node, ast.FunctionDef) or node.args.vararg or node.args.kwarg or node.args.kwonlyargs:
            continue
        doc = ast.get_docstring(node) or ""
        if ">>>" not in doc:
            continue
        try:
            examples = doctest.DocTestParser().get_examples(doc)
        except ValueError:
            continue
        cases: list[dict[str, Any]] = []
        for example in examples:
            if example.exc_msg is not None or example.options:
                continue
            try:
                call = ast.parse(example.source.strip(), mode="eval").body
                if not (isinstance(call, ast.Call) and isinstance(call.func, ast.Name) and call.func.id == node.name and not call.keywords):
                    continue
                case = {"args": [ast.literal_eval(a) for a in call.args], "gives": ast.literal_eval(example.want.strip())}
            except (SyntaxError, ValueError, TypeError, RecursionError, MemoryError):
                continue
            if case not in cases:
                cases.append(case)
        if not cases:
            continue
        size = Counter(len(c["args"]) for c in cases).most_common(1)[0][0]
        cases = [c for c in cases if len(c["args"]) == size][:12]
        names = [snake(a.arg) for a in node.args.args][:size]
        types = [_one_type([c["args"][i] for c in cases]) for i in range(size)]
        gives = _one_type([c["gives"] for c in cases])
        about = _about(doc)
        if (not size or len(names) != size or None in types or gives is None or len(cases) < 3 or len(about) < 15
                or len({literal(c["gives"]) for c in cases}) < 2):
            continue
        if any(all(literal(c["args"][i]) == literal(c["gives"]) for c in cases) for i in range(size)):
            continue  # handing back an input would pass
        found.append({"name": snake(node.name), "about": about, "takes": [{"name": n, "type": t} for n, t in zip(names, types)],
                      "gives": gives, "cases": [{"args": [literal(a) for a in c["args"]], "gives": literal(c["gives"])} for c in cases],
                      "values": cases, "link": f"{link}#L{node.lineno}", "licence": licence})
    return found


def page_of(path: str) -> str:
    """The page a person can open for a raw file."""

    owner, repo, branch, rest = path.split("/", 3)
    return f"https://github.com/{owner}/{repo}/blob/{branch}/{rest}"


def pages(read_before: set[str], most: int, fetch: Get = get) -> list[tuple[str, str]]:
    """The next pages to read, none read before: the libraries, then one file
    from each folder in turn, so a round is never all about one subject."""

    out = [(path, licence) for path, licence in LIBRARIES if path not in read_before]
    listed = re.findall(r"\]\(([\w/]+\.py)\)", fetch(RAW + ALGORITHMS + "DIRECTORY.md"))
    rows = [[p for p in listed if p.split("/")[0] == folder and ALGORITHMS + p not in read_before] for folder in FOLDERS]
    for turn in range(max(map(len, rows), default=0)):
        out += [(ALGORITHMS + row[turn], "MIT") for row in rows if turn < len(row)]
    return out[:most]


# ----------------------------------------------------------------- ideas

def papers(fetch: Get = get) -> list[dict[str, str]]:
    """The newest papers: title, first words and link."""

    text = fetch(PAPERS)
    if "<!DOCTYPE" in text or "<!ENTITY" in text:  # a feed needs neither
        raise NotRead("arXiv's answer was not a plain feed")
    atom = "{http://www.w3.org/2005/Atom}"
    try:
        entries = ET.fromstring(text).findall(atom + "entry")
    except ET.ParseError as exc:
        raise NotRead("arXiv's answer could not be read") from exc
    out = []
    for entry in entries:
        link = re.search(r"arxiv\.org/abs/([\w.\-/]+)", entry.findtext(atom + "id") or "")
        if link:
            out.append({"title": " ".join((entry.findtext(atom + "title") or "").split())[:200],
                        "text": " ".join((entry.findtext(atom + "summary") or "").split())[:1500],
                        "link": "https://arxiv.org/abs/" + re.sub(r"v\d+$", "", link[1])})
    return out


def feeds(program: str) -> tuple[list[dict[str, str]], list[str]]:
    """What the feeds say these three days, read by Sanjaya in a process of his
    own that may open no other site, and what could not be read. An item has
    the shape of a paper, with who said it at the start of its title."""

    want = {"want": {"days": 3, "sources": [{"name": name, "url": url, "topic": "software", "kind": "official", "letters": 1500} for name, url in FEEDS]}}
    root = Path(__file__).resolve().parent.parent
    with tempfile.TemporaryDirectory() as scratch:
        given = Path(scratch) / "want.json"
        given.write_text(json.dumps(want), encoding="utf-8")
        command = [sys.executable, "-m", "kosika.cli", "run", program, "--json", "--input", str(given), "--trace", str(Path(scratch) / "trace.jsonl")]
        for _, url in FEEDS:
            command += ["--allow-site", str(urllib.parse.urlsplit(url).hostname)]
        try:
            done = subprocess.run(command, cwd=root, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300, stdin=subprocess.DEVNULL)
            got = json.loads(done.stdout)
            got = got.get("got", got)
            return ([{"title": f"{i['source']}: {i['title']}", "text": i["text"], "link": i["link"]} for i in got["items"] if i["link"].startswith("https://")],
                    [str(name) for name in got["unread"]])
        except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
            raise NotRead("Sanjaya could not read the feeds") from exc


def versions(fetch: Get = get) -> dict[str, str]:
    """The newest version of each piece of software Nexus runs on."""

    out = {}
    for name in WATCHED:
        try:
            said = str(json.loads(fetch(f"https://pypi.org/pypi/{name}/json"))["info"]["version"])
        except (NotRead, ValueError, KeyError, TypeError):
            continue
        if re.fullmatch(r"[\w.]{1,30}", said):
            out[name] = said
    return out
