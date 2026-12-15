# Swapping pictures to match the face direction and expression

From the references, read which way the shadow of the nose shifts when the head turns, which way the line curves when the eyes close in a smile, and in which expressions the cheeks blush. Measure the positions of the inner and outer eye corners, the base of the nose and the cheeks from this original, and draw the line width, colors and left-right differences to match that picture. The relative movement by direction is applied in [measuring the angle references](portrait.md), keeping the original's front position.

## Settings

Add only the rows you need to [the eye and mouth settings](face-controls.md). For supplied artwork, use transparent PNGs on the original canvas and link each unique layer name to its path in `files`. Put `@face` in `order` only once.

| Where to add | Example value | Drawing and motion |
|---|---|---|
| `features.nose` | `{"front":"Nose","left":"NoseLeft","right":"NoseRight"}` | Take the original nose off the skin and put it in `front`. Left and right are **screen-based**: left when `ParamAngleX` is negative, right when positive. The head's deformation is added, so redraw the line and shadow from the same base. |
| `features.eyes.L.smile_lash` and `features.eyes.R.smile_lash` | `"SmileL"` and `"SmileR"` | Give each eye its own curve guide or finished drawing. L and R belong to the character. You can supply just one side. |
| `features.blush` | `"Cheeks"` | One picture with only the redness added to both cheeks. Leave the original complexion on the skin. `ParamCheek` is 0 at neutral, 0.18 for `gentle`, 0.45 for `happy` and 1 for `embarrassed`. |

The recomposition of the original and the PSD show the front nose and the normal open eyes, and hide the left and right noses, the smile lashes and the added blush automatically.

## Smiling eyes

For a new split eye, keep the painted tips and shading on `lash` and trace the center of the upper lashes in `top`. Separate any lower outline that would hang below the closed lid. Following the closed smile on the expression sheet, draw a single smooth `ink` path in `cuts` spanning at least 75% of the distance between the eye corners. Give that cut the name in `smile_lash`.

On a fresh whole-body or `--face-only` build, the builder fits the guide to a curve, saves it as `smile_seal` and removes the temporary guide from the split. The painted lashes follow this curve as the smiling eye closes. With a traced `bottom` and a clean skin cut, the builder can also save a soft `lid_skin` layer under the eye. Check this skin during ordinary blinks too.

For a finished drawing, supply `smile_lash` through `files`. At full closure it replaces the painted upper lashes, or the closed line on a single-piece eye. Both the curve and the replacement blend in as the eye's smile parameter rises from 0.68 to 0.95.

The builder preserves supplied PNGs, guides edited with `inlays`, pre-split parts and saved builds. After `--split-only`, use the resulting `project.json` with its own `parts` directory so the curve and layer names match.

## Checking on the real model

- Shake from front to left and right with `shake_head`, and check the in-between frames too for a doubled nose. If the whole-body angle keys are at ±20°, only one side shows from that angle on.
- Compare each smiling wink with the same eye closed at neutral in `face/compare.html`. If the preview flags a single-color drawing, check its shading and tips against the open lashes. Watch a [blink in motion](render.md) for doubled lines, exposed white or a sudden change in thickness.
- Go back and forth between `embarrassed` and neutral, and check that the blush does not go outside the outline or hair and returns to the original color when released.
