# Bringing the fingertip to a target

[rigpack/target.py](../scripts/rigpack/target.py) finds the joint angles that bring the hand closer to a target from the shoulder, elbow, wrist and fingertip on the original. The shoulder uses the center of rotation of one arm. Measure the left and right arms separately, and keep their previous solutions separately too.

## Input and result

- Use pixel coordinates with the origin at the top left of the original, right and down positive. If the target is given on screen, trace back the camera and body transforms in reverse to return to the same coordinate system.
- The `arm`, `elbow` and `wrist` angles are degrees from the neutral original, clockwise positive. The forearm's rotation is the sum of the shoulder and elbow, and the hand's rotation the sum of all 3. `limits` can be left out per joint; the defaults are shoulder ±20°, elbow ±35° and wrist ±30°. These are the defaults of the computation alone. On the waving side of whole-body production, the defaults when not given are upper arm ±80°, elbow ±150° and wrist ±60°. Give whole-body joint ranges as ranges that straddle 0 degrees.
- `anchor` is the absolute position of the shoulder after moving. `finger` is the fingertip on the original before the arm turns, with the finger curl and spread applied. Neither is a displacement. `depth` is the factor applied to the length from the shoulder to the hand, minus 1. For example, at −0.08 the arm's length becomes 92%, and the same factor applies beyond the wrist too.
- The result of `solve` is the 3 angles, the predicted fingertip `tip`, the distance to the target `error`, and `reached`, whether the error is 0.0001 px or less. It returns the angles and residual even for targets out of reach. `forward` computes only the fingertip from a dict of angles or a sequence in the order shoulder, elbow, wrist. It does not clamp values to the range of motion.

## An example that moves the fingertip over 2 seconds

A numeric example that can run from `scripts`. It makes 61 points including both ends at 30 fps.

```python
from rigpack.target import arc, forward, solve, trajectory

arm = {
    "shoulder": [150, 300], "elbow": [100, 450],
    "wrist": [20, 350], "tip": [10, 290],
    "limits": {"arm": [-20, 20], "elbow": [-35, 35], "wrist": [-30, 30]},
}
goals = [arc(arm["tip"], [45, 260], i / 60, bend=6) for i in range(61)]
poses = trajectory(arm, goals)
print(max(p["error"] for p in poses), forward(arm, poses[-1]))
```

`arc` clamps progress to 0–1 and slows down at the start and end. `bend` is the offset of the midpoint toward the direction from start to end turned 90° clockwise, in original px. For a mirrored path, flip the sign too. `trajectory` passes the previous solution in order. When the shoulder, finger or depth moves, use each time's values and call `solve(arm, goal, previous=<previous solution>, anchor=<shoulder>, finger=<fingertip>, depth=<depth>)` each time. The first solution starts from neutral with `previous=None`.

## How it chooses a solution, and previews

It temporarily fixes the wrist to treat the forearm and hand as one, and examines both ways of bending the elbow with the law of cosines. It also adds the joint limits and the position where the arm is straight as candidates. At the same precision it chooses the candidate closest to the previous angles, and recomputes with finer wrist steps. When the target jumps suddenly or the elbow's bending direction switches, also inspect the angle differences. It does not include joint speed limits or collision with the body.

`reached` is a judgment within this flat model. Measure the drift from actual deformation and interpolation in the preview by aligning the rendered fingertip and the target in the same coordinate system. When it does not reach, review the target, the shoulder movement and the arm's original or pose, starting from the frames with the largest residual. For motions that return to neutral, also check all the angles at the end. The same position can be reached with several poses, so if needed, set the final key to neutral and connect before and after it.
