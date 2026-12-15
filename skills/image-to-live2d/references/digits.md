# Finger motion and hand shapes

Whole-body production uses [the split 5 fingers and the joints per hand shape](full-rig.md). The following is a supplement for deforming a single hand picture when analyzing an existing model or making a standalone prototype.

The character's left hand is `L` and the right hand `R`; give the visible fingers per arm. Below is an example of the hand settings in `body.arms.L`. In a whole-body model, register the index finger `Index` on both sides, and also give `shoulder` and `elbow` for the arm. The origin is the top left of the original; right is positive x and down is positive y. Use coordinates from before cropping.

```json
{
  "wrist": [232, 318],
  "tip": [189, 120],
  "fingers": {
    "Thumb":  {"root": [200, 260], "tip": [146, 223], "radius": 20},
    "Index":  {"root": [209, 218], "tip": [189, 120], "radius": 20},
    "Middle": {"root": [235, 210], "tip": [235, 108], "radius": 20},
    "Ring":   {"root": [258, 220], "tip": [271, 129], "radius": 20},
    "Little": {"root": [278, 231], "tip": [306, 160], "radius": 20}
  }
}
```

- The `tip` directly under the arm is the point aimed at the target. For pointing, make it the same coordinate as the index finger's `tip`.
- Each finger's `root` is its base and `tip` the center of the outline at the nail end. `radius` is the distance from the center line between the base and the tip at which the deformation's influence fades out. Start at about the thickness of the finger, and shrink it if it reaches the center line of the next finger. Leave out fingers that are not visible, item and all.
- As a guide, make the hand mesh's `step` at most 1/3 of the smallest `radius` — 4 to 6 px in the example. Keeping the hand beyond the wrist on its own layer keeps down the area that needs a fine mesh.

## Connecting to the model and the gestures

Pass the wrist deformer to `setup(model, part, arm, side, parent)` in `scripts/rigpack/digits.py`. The return value is the parent ID that connects the whole hand's mesh. The forearm and sleeve stay upstream. All the fingers stack deformers that cover the same hand area in a shared coordinate system, and only the area around each finger moves. If no fingers are given, the parent ID does not change.

| Control | Example | Range and direction |
| --- | --- | --- |
| Curl | `ParamCurlThumbL` | 0 is the original, 1 the maximum. Pulls in toward the palm, more strongly toward the tip. |
| Spread | `ParamFanIndexR` | −1 to 1, initial value 0. Positive moves the thumb and index toward the thumb side and the rest toward the little-finger side. Negative is the opposite. |

`pose(arm, side, name)` returns a dict with both axes of the given fingers. `rest` returns every axis to 0. `relax` curls lightly from the little-finger side, and `open` spreads the gaps between the fingers. `point` extends the index finger and pulls in the others, and `pinch` brings the thumb and index finger together. When only one finger is visible, the spread direction is guessed from left and right, so check it in the actual picture.

```python
from rigpack import digits, target

values = digits.pose(arm, "L", "point")
values["ParamFanIndexL"] = 0.22
finger = digits.tip(arm, "L", values)
solution = target.solve(arm, goal, finger=finger)
```

`tip` returns the position on the original before the wrist turns. When interpolating hand shapes, pass all the values at that time, and record the same values in the motion. Omitted values are 0. When the areas of influence of several fingers overlap or the mesh is coarse, the deformers and the interpolation at render time make the computed values drift from the actual picture. Check the outlines of the fingertips, nails and the gaps between fingers in [the previews](render.md).

## Choosing the original

What one hand picture shows naturally is the slight opening and closing that comes with a wave, relaxing, and emphasizing an index finger that is already extended. You cannot make new gaps between fingers whose outlines are connected. For a fist, crossed fingers, a sure contact between the thumb and index finger, or switching between palm and back of the hand, use variants drawn in that hand shape or per-finger layers with the hidden parts drawn in. Even when the fingertip does not reach, do not force a wider deformation; choose the hand shape first, then match the arm angles.
