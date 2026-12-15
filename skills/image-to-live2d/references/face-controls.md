# Eye and mouth settings `features`

Measure them by looking at the original. All coordinates are `[x,y]` with the origin at the top left of the canvas before cropping (px; right and down are positive). Point lists go from screen left to right, in increasing x. Each part is referred to by a unique name, the full-size transparent PNG without its extension. Putting the same picture in the normal layer settings too doubles it.

| Key | What to give |
|---|---|
| `skin` | Required for 9-direction production. The face skin with the moving eyebrows, eyes and mouth removed and their backs filled in. Placed at the very back. |
| `eyes.L` / `eyes.R` | The character's left eye and right eye. Facing front, L is on screen right. For each eye, give `corners` (2 points: inner and outer corner) and one of the sets below. A hidden eye can be left out. |
| `mouth` | `corners` (the 2 mouth corners), `open` (the open picture), `closed` (the closed picture). Align the positions and tilt of the mouth corners. |

For a soft shadow across the eyes, matte irises, star highlights, pooled tears and movable ears, set up [the reaction controls](reactions.md#prepare-the-drawing) before building the face.

## How to split the eyes

Standard whole-body production uses the skin and the split versions of left and right. A single open-eye picture is for standalone prototypes. If the double-eyelid line gets crushed into the lashes when the eye closes, split the line and shadow from the upper lashes and give a separate layer name in each eye's `crease`. Its strength returns as the eye opens. A normal blink bends the upper lashes continuously. If the line jumps in the middle, review the correspondence between `top` and `seal` and the connection at the inner and outer corners.

- **Use a single open-eye picture.** Give the open eye in `open` and the line of the closed lashes in `closed`. It is a simple gaze that pins both ends and moves only the center. If the outline of the eye appears to move too, lower the travel or go on to the split below.
- **Make the iris independent.** Give `white` (the white of the eye), `iris` (iris, pupil and highlight), `lash` (the upper lashes) and `top` (a polyline of 2 or more points tracing the center of the upper lash line). The white clips the iris, and in a blink the upper lashes are carried down to the closed line. Fill in the iris where it is hidden, and check that no break appears at the ends of the gaze.

Both can add an eyebrow part in `brow`. `travel` gives the movement of the gaze to one side as `[horizontal px, vertical px]`. If left out, it is 4% and 2% of the eye width for the single version, and 6.5% and 3.5% for the split version. The upper limit of each axis is 25% of the eye width.

## Keeping the original's mouth

`ParamMouthOpenY` is 0 closed and 1 at maximum opening. `rest` is the value at neutral, and `open_at` is the value at which the open picture is shown as it is (0.35 to 1, default 1).

- Put a closed-mouth original in `closed`, and leave `rest` at 0. The open variant combines the outline, the inside of the mouth, the teeth and the tongue.
- Put an open-mouth original in `open`. Try `open_at` from 1 if it is fully open and 0.5 if half open. The original's opening is kept by the recomposition of the materials. The model gives priority to a natural closed mouth in the non-speaking idle, and `rest` is 0 as a rule. If asked to keep it open, put the same value in `rest` and `open_at`. If the inside of the mouth stretches too much at maximum opening, raise the value. If the player sends 0 during silence, the mouth closes.

Each eye and the mouth can optionally have `seal` (a polyline of 2 or more points tracing the closed line) and `step` (mesh spacing, a positive integer in px). If the line doubles as it closes, match `seal` to the closed-mouth or closed-eye picture, and make `step` smaller on parts that look angular.

`happy`, `gentle`, `surprise`, `sad`, `serious`, `embarrassed`, `thinking` and `angry` do not override speech, left and right blinking, or the idle gaze XY. [Check on the real model](first-frame.md) neutral → half open → fully closed → fully open → neutral, speaking and lowered eyes while smiling, and releasing the expression.

With separate lower lids, `happy` keeps the upper lashes at their resting height and raises the lower lids. A measured `expression_guide.poses.happy.lid` takes priority. Keep `seal` for the ordinary blink. A [smiling closure](face-variants.md#smiling-eyes) can use a separate `smile_seal` curve or a finished `smile_lash` drawing. Check both winks in `face/compare.html` and confirm that the open eye keeps its pupil and highlights.

New whole-body builds and `--face-only` trials enable this lift even when you supply cut layers with `--parts`. Set `features.smile_lift` to `false` to disable it. Previous build folders keep their saved settings. To add the lift to an older model, set `features.smile_lift` to `true` on a copy of its project and rebuild.

## Moving the inside of the eyes and mouth separately

For the eyes, you can add the items you need to the split version's `white`, `iris`, `lash` and `top`. Each image is a transparent PNG the same size as the original, keeping its position. Do not duplicate any layer name.

| Extra item | Material and motion |
|---|---|
| `iris_center` | The center of the iris on the original, `[x,y]`. It is the center of scaling. If left out, the midpoint of the inner and outer corners. |
| `pupil` | The pupil. Follows the gaze, and `ParamPupilSize` scales only the pupil. |
| `glint` | The reflected light. Moves 78% of the iris's distance with the gaze, and `ParamEyeLight` moves it up and down. |
| `lower`, `bottom` | The lower eyelid picture and a point list tracing its top edge from left to right. The character's left is `ParamEyeLLower` and right is `ParamEyeRLower`, moving it together with the bottom edge of the white. |

The white clips the iris, pupil and reflected light. [Split them keeping the original's shading and fine lines](layers.md), and fill in the hidden surfaces on the layers underneath. Check for afterimages in the iris with the reflection removed and in the white with the iris moved. Put the underpaint with the eyebrows removed in `features.skin`, so that raising the eyebrows does not show double lines between the bangs.

For the mouth, `open` is the underpaint of the inside of the mouth and `closed` the closed line, and you can optionally add the tongue in `tongue` and the outline of the lips in `rim`. `ParamTongueY` moves only the tongue up and down. The inside of the mouth clips the tongue and hides it as the mouth closes. Giving `mouth.bottom` a point list tracing the inside of the lower lip from left to right keeps the bottom edge at the mouth while the tip of the tongue moves.

All 5 added axes are −1 to 1, with 0 at neutral. Only the axes that exist are recorded in the 8 expressions. Lip sync and blinking use the standard `ParamMouthOpenY` and `ParamEyeLOpen` / `ParamEyeROpen`.

## Carrying over the differences of the expression references

Where there are differences from the references — the original's smile remains, anger and sadness cannot be told apart, and so on — put measurements in `features.expression_guide` and rebuild. The scale of the original and the references may differ. Within the references, match the face size to the normal frame, and measure the readable parts of the eyebrows, eyes and mouth on the same side. Numbers are px on the reference, with down positive. Here is an example of the format.

```json
{
  "neutral": {"eye_width":50, "mouth_width":40, "brow":[-20,-20], "lid":[20,0]},
  "poses": {"sad":{"mouth":[36,-4], "brow":[-24,-16], "lid":[16,-3]}}
}
```

- `neutral` is the normal face of the reference. It uses the width of one eye and the width of the closed mouth. `poses` holds, per expression name, only the items you want to change.
- `mouth` is the mouth width and the vertical difference from the line between the mouth corners to the center of the mouth. A smile is positive, and lowered mouth corners are negative. It subtracts the curve of the original's closed line `mouth.seal` and transfers it. Do not measure an open mouth during speech.
- `brow` is the height of the inner and outer ends of the eyebrow relative to the mean height of the inner and outer eye corners. `lid` is the opening at the center of the eye and the height difference between the inner and outer parts of the upper lashes. Take "inner y − outer y" at 1/4 and 3/4 of the width from the inner corner. Both apply the difference from `neutral`. `lid` is used when there is a split lower eyelid, measured on an open eye. `ParamLidSlant` adds the tilt.
- Mouth opening and blinking stay independent. Components beyond the range of motion are clamped to the ends. Check differences such as the original eyebrows remaining, gaps when the eyes close, or the mouth staying flat in the original, the measurements and the actual rendering. Leaving items out uses the standard acting and range of motion.
