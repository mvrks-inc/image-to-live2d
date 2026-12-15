# Facial expressions and short reactions

Use these cues when a character reacts to another speaker or to a change in the scene. Each gesture plays once for 3.6 seconds. Six reactions also have a held expression. Play the gesture from the normal face to see the whole transition. A selected expression can keep the eyes or mouth in its pose after a gesture finishes.

| Cue | What to look for | Gesture | Held expression |
| --- | --- | --- | --- |
| A | The eyes narrow under a soft shadow. It lifts while the eyes are closed. | `custom_shadow_smile` | `custom_eye_shadow` |
| B | The eyes move ahead of the head. The second glance lasts longer. | `custom_double_take` | — |
| C | Reflections fade, the gaze holds and the head tilts. | `custom_blank_stare` | `custom_dull_eyes` |
| D | A short dip leads into starry eyes and flushed cheeks. | `custom_star_bounce` | `custom_star_eyes` |
| E | Tears collect along the lower lids before the chin drops. | `custom_tear_up` | `custom_tears` |
| F | A frown, a turn away and a glance back before the face follows. | `custom_sulk` | — |
| G | A smile with two ear flicks. The second one is smaller. | `custom_ear_flick` | — |
| H | The eyes lead two head tilts. The second tilt lingers. | `custom_head_sway` | — |
| I | One eye starts to close, opens and winks. Both eyes close for the smile. | `custom_wink` | — |
| J | The irises shrink under a shadow as the head recoils. The eyes close after a pause. | `custom_stunned` | `custom_stunned_eyes` |
| K | The shoulders bounce and the head swings past the center between laughs. | `custom_laugh_sway` | — |
| L | Both cheeks fill. One deflates before the other, followed by a knowing smile. | `custom_cheek_puff` | `custom_puffed_cheeks` |

All gestures require independent left and right eyelid controls. Run `edition.py --list` to check the other required parameters for each gesture. The generator checks the same controls for a held expression as for its matching gesture. The held face leaves the head, gaze, blink and lip sync free.

## Prepare the drawing

A new whole-body build with [split eyes](face-controls.md) prepares the supported eye layers automatically. Measure both lids and separate the pupils, glints and lower lashes before building. For a character with movable ears, also set up `body.ears` below.

The builder preserves explicit settings. If you specify either `features.eye_shadow` or `features.eye_effects`, list every effect you want. To omit all four, set `eye_effects` to `[]` and leave out `eye_shadow`. A face-only trial, an existing build or a project using pre-cut parts keeps its own settings. For a split performed with `--split-only`, keep the resulting project settings with the parts. To supply all four explicitly, add these fields to `features`.

```json
{
  "eye_shadow": "EyeShadow",
  "eye_effects": ["dull", "star", "tears"]
}
```

- The skin clips the multiply shadow. Reuse a full-canvas transparent layer by the specified name, or let the builder fit the edge above the nose using both measured lower lids. The shadow follows the turn of the face.
- For C and D, separate the whites and irises. C also needs separate pupil and glint drawings. E uses the lower lid and its measured bottom edge. The builder prepares the extra drawings when missing. In the split parts directory the default names are `DullIrisR`, `DullPupilR`, `EyeStarR` and `TearsR` with matching L layers. To supply custom drawings, use those names or set `dull_iris`, `dull_pupil`, `star` and `tears` on the corresponding eye.
- For G, use two separately drawn movable ears. Place the roots under the hair where the ears meet the skull. Set the tips at the far ends. Measure on the source canvas in pixels, in the character's own left and right. Here is an example of `body.ears` for a drawing with upright ears.

```json
{
  "R": {"layer": "EarR", "root": [260, 182], "tip": [212, 68]},
  "L": {"layer": "EarL", "root": [440, 182], "tip": [488, 68]}
}
```

Keep both layers in `order`. With no movable ears, leave out `body.ears`. The gaze and mouth controls alone let a measured character perform B and F with head turns and blinks.

New whole-body builds enable L automatically when the drawing has the measurements below. Set `features.cheek_puff` to `false` to omit it. To add cheek motion to an existing measured model, set it to `true` before rebuilding. Use a separate skin layer, both split eyes with measured corners, mouth corners, the jaw point in `body.neck.jaw`, and the [portrait measurements](portrait.md). Check the nine entries in `body.portrait.views`. The two x positions in `body.portrait.source.cheeks` must straddle the jaw point. Test `ParamCheekPuffR` and `ParamCheekPuffL` from 0 to 1 separately, then together. Check the contour, blush and shading during turns.

## Export

After [production](produce.md), the [model ZIP](edition.md) includes supported reactions A through L by default. Check skipped controls against the drawing. Use `--no-acting-set` to keep the base selection without automatic reactions or the five additional [hand gestures](encore.md). Add `--acting-set` to a custom `--selection` to include supported reactions A through L.

```sh
"$PY" -B "$SKILL/scripts/edition.py" work/run-01/build --out work/delivery
```

To keep just the wink, cheek puff and held puffed cheeks alongside the base selection, turn off automatic reactions and list those tags.

```sh
"$PY" -B "$SKILL/scripts/edition.py" work/run-01/build --out work/playful --no-acting-set \
  --add-motion custom_wink custom_cheek_puff --add-expression custom_puffed_cheeks
```

For a subset or to keep editable files, use [acting_set.py](../scripts/acting_set.py). With `--only`, missing controls for the requested cues stop the export. Omit `--only` for the supported default cues. Use `--only J L` for those two gestures and both associated expressions. To keep other custom actions, merge their declarations and the new ones in a single [custom settings file](edition.md#custom-expressions-and-gestures), preserving relative file paths.

```sh
"$PY" -B "$SKILL/scripts/acting_set.py" work/run-01/build --out work/reactions --only A B C D E F
"$PY" -B "$SKILL/scripts/edition.py" work/run-01/build --actions-json work/reactions/actions.json --out work/selected
```

## Inspect

Check the actual ZIP through [the SDK previews](audition.md). Watch the enter, hold and release of every reaction. Check the effects during a turn and a blink. At full closure the star, matte iris and tear layers should disappear. Check the ear bases at both ends of their range and during head turns. Check G with the hair simulation running. For I, check that the other eye stays open through the wink. Preview K with speech or a laughter track to drive mouth opening. For L, the smile should start after the cheeks relax.

The four effect parameters are `ParamEyeShadow`, `ParamEyeDull`, `ParamEyeStar` and `ParamTears` from 0 to 1. Each ear has an angle from −15 to 15 degrees, `ParamEarR` and `ParamEarL`. The motion owns the timed blinks during the gesture. If a player also applies automatic blinking, let the authored eye curves take priority. Mouth opening remains available for speech. A held expression can override facial curves. Inspect the shared controls listed in `checks.json` under `axes.shared_face_controls` in representative pairs, especially when switching back to the normal face.
