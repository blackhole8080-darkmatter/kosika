# Brain Senses | supplied light readings

`kosika.brain.senses/v1` checks a caller-supplied sample window on the `ambient_light` channel in whole `lux`. It does not turn on hardware, calibrate devices, or claim the readings describe a real room. The usable range and decision thresholds are the caller's declared policy, not a recommendation about brightness.

Input: 2 to 64 ordered samples at a declared period of 1 to 10000 whole milliseconds. Use relative offsets starting at 0. Values must be whole lux inside the inclusive, declared calibrated range (within 0 to 1000000 lux), and the inclusive low/high classification band must lie inside that range. A bad timestamp, value, unit, or configuration rejects the whole window with no reading. No clipping, resampling, or guessing missing values.

Output: minimum, maximum, and exact mean as `mean_numerator / mean_denominator` (the sum divided by the count, left unreduced). The mean, not each sample, is classified as `below`, `within`, or `above` the low/high decision band; equality is `within`. The separate checker validates cadence, range, extrema witnesses, exact arithmetic, and the threshold label. There is no hardware permission or lesson storage.

```text
kosika run examples/brain_v2.kos --workflow use_senses --input examples/brain_v2/senses/held-out.json --json
kosika run examples/brain_core_door.kos --workflow brain_core_v2 --input examples/brain_v2/senses/core-held-out.json --json
kosika run examples/brain_core_door.kos --workflow brain_core_v2 --input examples/brain_v2/senses/core-out-of-calibration.json --json
python -m pytest -q tests/test_brain_v2_senses_example.py
```

The held-out window contains 35, 42, 51, and 47 lux. Exact mean 175/4 lux (43.75), min 35, max 51, within the caller's 40 to 60 lux band. Replacing 51 with 801 exceeds the declared 0 to 800 measurement range and returns no reading. The independent tests compare 512 windows to a sorted-list and exact-rational oracle, with separate malformed-window and Core dispatch tests.
