# Brain Movement | one checked animation hinge

`kosika.brain.movement/v1` plans a whole-degree flexion channel over fixed frame ticks. Choose `left_elbow`, `right_elbow`, `left_knee`, or `right_knee`. The receipt names the matching child bone in `std/anatomy3d.kos`: `forearm_l`, `forearm_r`, `shin_l`, or `shin_r`. This v1 slice does not attach a track to a live rig. The caller declares its local flexion convention and inclusive angle limits within `[-180, 180]` degrees, a whole-degree speed cap in `[1, 180]` per frame, and `1..120` frame intervals. Seven intervals produce eight poses (frame 0 through frame 7). No FPS assumption or human joint limit is hidden in the result.

Before planning, endpoints must be in bounds, and the speed cap times the frame budget must cover the angle difference. The planner distributes one-degree steps evenly. A separate checker validates every index and angle, both endpoints, monotonic travel, and every adjacent-frame speed. An invalid or unreachable request has no frames and explains why. This is sampled single-channel animation planning, not collision, balance, smooth acceleration, ergonomics, physical safety, or multi-joint IK.

```text
kosika run examples/brain_v2.kos --workflow use_movement --input examples/brain_v2/movement/held-out.json --json
kosika run examples/brain_core_door.kos --workflow brain_core_v2 --input examples/brain_v2/movement/core-held-out.json --json
kosika run examples/brain_core_door.kos --workflow brain_core_v2 --input examples/brain_v2/movement/core-impossible.json --json
python -m pytest -q tests/test_brain_v2_movement_example.py
```

The held-out elbow travels 17 to 82 degrees across seven intervals at a peak 10 degrees per frame. Reducing the cap to 9 makes the move require at least eight intervals. No partial or clipped path is returned. The independent oracle compares 576 requests with a reachable-state graph, then checks all returned samples. It does not use the planner's interpolation or reachability formulas.
