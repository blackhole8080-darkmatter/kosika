# Knowledge workbench

Open **Knowledge workbench** from the visual editor. The sample picker loads a five-topic digest, a single Kosi Explains episode notes page or a printable document. Use **Edit topic data (JSON)** to supply your own edition. Render, preview at wide or phone size, then save standalone HTML. Keep the JSON if you want to edit it later. Open the saved HTML to print to PDF. Nothing is scheduled, fetched, uploaded or posted by the workbench.

## Reuse in a daily job

From the repository root:

```text
python examples/ink_quality/editor/knowledge_io.py examples/ink_quality/editor/static/knowledge-digest.json edition.html
```

On Windows use `py -3.12` instead of `python`. Add `--engine /path/to/kosika` to use the native binary built from this patch. The input is a plain edition JSON object, not wrapped in `{ "a": ... }`. The three sample inputs are `static/knowledge-{digest,episode,doc}.json`. Keep the editorial job that gathers and verifies the claims separate from the renderer. The renderer never fetches sources. Source links work when online; everything on the page, including the bundled Figtree variable font under its existing OFL, otherwise works offline.

Use `mode` (`digest`, `episode` or `doc`), `title`, `intro` and an ordered `topics` list. Digests use exactly five topics, episodes one, and documents one to five. Every topic has `field`, `title`, `what`, `why`, `how`, a single `visual`, `example` and `sources`. A visual takes `kind` (`steps`, `contrast`, `cycle` or `bars`), `title`, `caption` and two to four `nodes`. Each node has `label`, `note` and `value` (0 outside bar charts; for bars, a fill percent from over 0 to 100). In bars put the real number or unit in `note` and use the caption to spell out the scale. Each topic needs one to three labelled HTTPS sources. Keep factual claims, figures and examples short; the renderer declares its bounds in `std/knowledge_house.kos`.

The native workflow uses one `knowledge_compile` and one chapter function for every mode. It imposes the five roles and source order, builds text diagrams and vector bars, and generates the responsive/print styles. The host only validates request shape, embeds the already licensed font, previews and saves bytes. Browser PDF output and episode notes are not video rendering or native Google Docs editing.

```text
kosika test --with-imports examples/ink_quality/editor/knowledge_house.kos
python -m kosika.cli test --with-imports examples/ink_quality/editor/knowledge_house.kos
```
