# Swapping pictures to match the face direction and expression

From the references, read which way the shadow of the nose shifts when the head turns, which way the line curves when the eyes close in a smile, and in which expressions the cheeks blush. Measure the positions of the inner and outer eye corners, the base of the nose and the cheeks from this original, and draw the line width, colors and left-right differences to match that picture. The relative movement by direction is applied in [measuring the angle references](portrait.md), keeping the original's front position.

## Settings

Add only the rows you need to [the eye and mouth settings](face-controls.md). Make each layer a transparent PNG on the same canvas as the original, and link a unique name to its path in `files`. Put the existing `@face` in `order` only once. You do not need to list each layer separately.

| Where to add | Example value | Drawing and motion |
|---|---|---|
| `features.nose` | `{"front":"Nose","left":"NoseLeft","right":"NoseRight"}` | Take the original nose off the skin and put it in `front`. Left and right are **screen-based**: left when `ParamAngleX` is negative, right when positive. The head's deformation is added, so redraw the line and shadow from the same base. |
| `features.eyes.L.smile_lash` and `features.eyes.R.smile_lash` | `"SmileL"` and `"SmileR"` | L and R are **character-based**. Draw the lashes of a smiling full close at their finished position. They replace the upper lashes in the split version and the closed line in the single version. Can be used on one eye only. |
| `features.blush` | `"Cheeks"` | One picture with only the redness added to both cheeks. Leave the original complexion on the skin. `ParamCheek` is 0 at neutral, 0.18 for `gentle`, 0.45 for `happy` and 1 for `embarrassed`. |

The recomposition of the original and the PSD show the front nose and the normal open eyes, and hide the left and right noses, the smile lashes and the added blush automatically.

## Checking on the real model

- Shake from front to left and right with `shake_head`, and check the in-between frames too for a doubled nose. If the whole-body angle keys are at ±20°, only one side shows from that angle on.
- Compare `happy` with a normal blink in [a preview with expressions](render.md). When the smile goes above 0.68, the variant mixes in as the eye closes, and at full close of 0.95 or more only the dedicated line remains. Check that no line remains with the eyes open or after releasing the expression, and that the left and right openings and lip sync move independently.
- Go back and forth between `embarrassed` and neutral, and check that the blush does not go outside the outline or hair and returns to the original color when released.
