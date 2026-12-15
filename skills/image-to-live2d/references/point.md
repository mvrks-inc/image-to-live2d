# Finger point and the pointing declaration

## The finger point in the model ZIP

The [default set](edition.md) includes a sustained finger point, `point`. For the diagonal gesture, check that the character looks toward the target, then back at the viewer while the finger is still raised.

- In a new model with the Point hand shape on both arms, `point` holds 3 files that point diagonally up, to the screen left and to the screen right. With all supported hand gestures and 12 short reactions, this gives 23 one-shot files for 21 tags, besides the speaking and listening idles. Keep all 3, so that the extended hand is inside the drawing area the app measures.
- A player that plays `point` picks one of the files with that tag; which direction comes is not fixed.
- The standard hand library adds `PointSide` for left and right. The index finger extends above the folded fingers, with the palm facing down. The elbow sits slightly above the line from shoulder to wrist. Check both elbow contours and the cuff as the arm rises and lowers. The diagonal gesture uses `Point`.
- For a custom hand library, supply a measured `PointSide` drawing on each pointing arm to use this pose. If the drawing is missing or the pose does not fit the joint limits and canvas, the sideways gesture uses `Point`. To add the drawing to an existing model, append it after the existing hand shapes and rebuild the hand layers before export.
- [The production version](produce.md) keeps its 6 one-shots for checking. The 3 `point` files of the model ZIP are made by [edition.py](../scripts/edition.py) from the production version. For an existing ZIP without them, rebuild missing hand shapes, ranges of motion and painted surfaces from the production data; adding a declaration alone is not enough.

## The declaration `Pointing`

The model ZIP carries `Pointing` at the top level of the `.model3.json`: the arms that have the Point hand shape, their joint ranges, the index finger's root and tip, and the irises, measured on the model. The Cubism SDK for Native loads the model with it in place. The skill writes the measurements and checks them against the model. `Arms` and `Eyes` can each be left out. Do not use unknown parts or keys.

- `Eyes` lists the 2 different iris mesh IDs, left and right.
- `Arms` lists the pointing poses available for coordinate targets. Each enabled arm has a `Point` entry and, when available, a separate `PointSide` entry. The primary entries come first in L/R order, followed by side views in L/R order. Entries with the same `Params` IDs describe the same arm. They share the same outward motion file. If an enabled arm has only the primary drawing, it keeps just its `Point` entry. Each entry has three items.
  - `Params` gives `[minimum, maximum]` for each of the shoulder, elbow and wrist IDs (the ranges below).
  - `Hand` holds the number of the selected hand shape and the fixed values of the fingers that need them. Do not reuse hand shape numbers from other models.
  - `Finger.Mesh` is the index finger of that hand shape. Measure each shape on its own mesh. `Finger.Root` and `Finger.Tip` are each `[[0-based vertex number, weight], …]`, with weights summing to 1. `Tip` is the measured fingertip and `Root` the base-side end of the axis of the 60% of the finger toward the tip.

### The declared ranges

Build the model with shoulder ±80°, elbow ±150° and wrist ±60° on both sides as a guide; the normal gestures use these `limits`. The ranges written in `Pointing` are narrower, so that the arm stays in front of the body: with the full range, the upper arm can sink behind the torso and the forearm look as if it comes out of the chest.

| Where the shoulder is in the original | Shoulder | Elbow | Wrist |
|---|---|---|---|
| Screen left | −21 to 80° | −140 to 110° | −22 to 22° |
| Screen right | −80 to 21° | −110 to 140° | −22 to 22° |

This table is the default for a front-facing standing picture. Each axis is kept inside the model's own range, and a rebuild never widens a range that was declared narrower before. To adjust one model, write `body.arms.L.point_limits` and so on in the measured input, with clockwise from the original as positive — for example `{"arm":[-75,18],"wrist":[-20,20]}` for the arm on the screen right. Each range must include 0, the resting angle. Axes you leave out use the table. The `limits` of the normal gestures do not change.

In the model ZIP, a Point hand shape that the other sleeve could hide is drawn in front, and only while that hand shape is shown, its cuff and sleeve come forward with it.

### Only one arm

For a model whose other arm has a small range of motion and only the hand shape, fix the hidden surfaces and the range of the shoulder, armpit and sleeve, and rebuild. Only when the user wants to keep the original look and the narrow range, set for example `body.arms.R.point_enabled` to `false` in the measured settings to leave that arm out of the declaration. The hand shape numbers and existing acting remain. With one arm, `point` has that arm's 2 files (sideways and diagonally up). With both arms left out, there is no declaration and one normal finger point from the main arm. Tell the user about the limits. Both arms are the standard for new models.

## Checks and visual inspection

`SKILL` and `PY` are as in SKILL.md, and the SDK is the one setup found ([Setting up the SDK](sdk.md)). `ZIP` is the model ZIP you hand over. Use an unused folder for the output.

```sh
"$PY" -B "$SKILL/scripts/arm_review.py" work/run-01/build --out work/arms
"$PY" -B "$SKILL/scripts/produce.py" --audit-run work/run-01
"$PY" -B "$SKILL/scripts/model_package.py" "$ZIP" --motion point
```

1. For the arm split, compare `torso.png`, the character's left arm `L.png` and right arm `R.png` with the original. Look for afterimages of the arms, missing bits of the hands and sleeves, and the drawing added in the armpits, back hair and inside of the sleeves. The `--split-only` output right after splitting can also be used.
2. Full production applies each declared `Hand` in the resting pose in the Core and checks that the index finger is shown and has length. It splits the 60% toward the tip in two, and stops unless the direction through the centroids of the opaque pixels of each half and `Root` → `Tip` differ by **1° or less**. The measurement is saved in `build/point.json`, and `--audit-run` checks the record against the outputs.
3. The [ZIP check](edition.md#existing-models) validates the referenced files. `--motion point` also checks that the package contains the pointing gesture.
4. [Preview the model ZIP](audition.md), and for all 3 directions look at the connection of the shoulder and sleeve, the direction of the hand and fingers, overlaps with the body and hair, and cut-offs at the screen edge, at the start of the raise, at full extension and on the return.
