# Brain Language: Sanskrit script transliteration

Convert supported Sanskrit spellings between lower-case IAST (International Alphabet of Sanskrit Transliteration) and Devanagari. `namaste` becomes `नमस्ते`; `शान्तिः` becomes `śāntiḥ`. This is the same spelling represented in another script, not meaning, translation, word validity, grammar, pronunciation grading, or a claim about general language understanding. The older standalone Sanskrit pack is not in this example's dependency chain.

The worker tracks inherent `a`, written vowel marks, aspirated consonant pairs, and the virama that removes the inherent vowel in clusters and at word ends. Supported extra marks are anusvara (`ṃ`, `ं`) and visarga (`ḥ`, `ः`) following a vowel. Use precomposed IAST characters, unaccented Sanskrit text within the supported alphabet and a single ordinary space between words. Length limit: 128 Unicode characters. It refuses uppercase, mixed scripts, punctuation, the special ॐ glyph, Vedic tonal marks, and decomposed Unicode rather than silently normalizing or guessing. Some spellings outside the chosen canonical encoding refuse even if a broader transliterator supports them.

The result carries the rendered spelling and a round trip back to the exact input. Round trip checks reversibility in this implementation, not correctness of the mapping on its own. The separate oracle vectors establish the latter on tested cases: 85 spelling pairs, including vowels, aspirates, clusters, final consonants and spaces, generated independently with `indic-transliteration` 2.7.4 (`sanscript.transliterate`, IAST / DEVANAGARI). The required test uses the checked-in vectors and does not install the external package. See the [UBC Sanskrit transliteration chart](https://www.ubcsanskrit.ca/transliteration.html) for alphabet reference and the [oracle package release](https://pypi.org/project/indic-transliteration/2.7.4/) for provenance. UBC examples also include punctuation this slice deliberately does not support.

```text
kosika test examples/brain_v2.kos --with-imports
kosika run examples/brain_v2.kos --workflow use_language --input examples/brain_v2/language/forward.json --json
kosika run examples/brain_v2.kos --workflow use_language --input examples/brain_v2/language/reverse.json --json
python -m pytest -q tests/test_brain_v2_language_example.py
```

In PowerShell, pipe the `--json` command to `ConvertFrom-Json | Select-Object -ExpandProperty summary` to see just the sentence. If the console font does not render Devanagari, pipe that sentence to `Set-Content -Encoding utf8` and open the text file in Notepad instead. `held-out.json` checks `gaṇeśaḥ` ↔ `गणेशः`; `unsupported.json`, `invalid.json` and `stale.json` demonstrate refusals. No model, tools, memory, or network access is used by the worker.
