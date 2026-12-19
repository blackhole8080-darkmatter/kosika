# Brain Maths: solve and check a linear equation

Given four bounded whole coefficients, solve `a*x + b = c*x + d`. This covers questions such as “a camera is one unit from the origin, then moves three units per elapsed frame. At what frame does it reach 22?” The answer `3x + 1 = 22` gives `x = 7`. These are supplied coefficients, not free-text interpretation, unit conversion, expression parsing, systems of equations or nonlinear equations. It uses no model, tools, network, or lessons.

Compute `x` as `(d-b)/(a-c)`, reduce it with Euclid's greatest common divisor, and keep a positive denominator. Before returning a number, put the numerator and denominator back into both original sides using integer arithmetic. For `x = 7/2`, comparing `a*7 + b*2` to `c*7 + d*2` tests equality without rounding to a decimal. The receipt shows the two scaled sides, not a confidence score. If the x terms cancel, identical constants mean every x works, otherwise none do. Neither case returns a pretend number. Out-of-bounds values (outside -10000 to 10000), fractions in coefficients, or an unknown version refuse without a solution.

```text
kosika test examples/brain_v2.kos --with-imports
kosika run examples/brain_v2.kos --workflow use_maths --input examples/brain_v2/maths/frame.json --json
kosika run examples/brain_v2.kos --workflow use_maths --input examples/brain_v2/maths/fraction.json --json
python -m pytest -q tests/test_brain_v2_maths_example.py
```

PowerShell: pipe the JSON command to `ConvertFrom-Json | Select-Object -ExpandProperty summary` for the plain sentence. The `frame` example returns 7, with 22 = 22. `fraction` returns 7/2 with 43 = 43 after scaling. The separate `held-out` example returns -1/2 after scaling to 8 = 8. Try `none.json` and `all.json` for the two cancellation states, `invalid.json` for refusal, or `stale.json` for a version that is not installed.

The oracle uses a different solving method: it enumerates every possible exact reduced fraction in a complete grid for 80 generated or boundary equations with small coefficients, tests both sides directly, and compares the result. A separate large case checks an exact 19998/19999 without decimal rounding. This checks a bounded solver; it does not establish the truth of the input or general mathematical reasoning.
