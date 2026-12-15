# Making previews from the distribution ZIP

[Full production](produce.md) makes a run-through of every gesture from the production ZIP. When you try the production version on its own, give the build_avatar.py output folder to `--project` and it tracks both arms, the fingertips and the lower body in the actual previews and [detects anomalies](performance-check.md).

For the model ZIP, use the ZIP you will distribute itself and the original it was based on. It needs what setup installs (see "Check first" in SKILL.md) and [the Cubism Native SDK](sdk.md). Give a directory that does not exist yet as the output.

## Previewing a normal model ZIP

```sh
"$PY" -B "$SKILL/scripts/audition.py" "$ZIP" --source "$SOURCE" \
  --out work/review-01 --size 960 --physics --sample-pairs
"$PY" -B "$SKILL/scripts/audition.py" "$ZIP" --verify-sample work/review-01
```

- The reel plays each entry in every motion group once. It starts with idles other than `Idle/S`, plays the other groups in file order and ends with `Idle/S`. A reel needs at least one motion. For a model with no motions, [render stills](render.md) instead.
- With `--motion wave nod Idle/S` it plays just those entries in that order. Select by name, `group/name` or file path. The name comes from `Type`, then `Tag`, then the file name without `.motion3.json`. `Motion/point` selects all pointing directions together. For other repeated names, give a unique `File`.
- `--sample-pairs` covers each held expression and each one-shot file at least once. It starts from [the preferred pairs](../assets/preview-pairs.json) and uses the larger of the two counts. With the full [default set](edition.md) and 3 pointing directions, that gives 23 representative pairs for 12 expressions and 23 one-shot files. `--verify-sample` checks only those pairs.
- The combination videos apply the expression from the start and are saved to `pairs.tsv` and `pairs/*.mp4`. No expression is added to the run-through `reel.mp4`. To make only the run-through and the stills, leave out the combination option. Run the production tracking `--project` and the combination previews separately.
- `--objects "$OBJ"` reuses compatible existing Framework objects. `--physics` uses the physics settings inside the model in each section of the video. The default-pose and expression PNGs and the SDK checks are before physics. Leave out `--physics` only for a model without physics.
- Missing or ambiguous gestures, missing settings when physics is given, failures to load in the SDK or to join, and formats an old Cubism Native cannot read stop with an error. Intermediate files are kept for diagnosis. Check for exit code 0 and that `index.json` was made, and after fixing, run again into a different output folder.

## Adding pairs you want to see

Draw pairs you are unsure about, or pairs that a real scene will use and that are not checked yet, [one at a time](render.md) with the model in `stage/` unpacked from the same model ZIP. Replace `work/review-01` with your actual preview folder. `EXPRESSION` is the full expression name in `faces.tsv`, and `MOTION` is the gesture file reference in `timeline.tsv`.

```sh
"$PY" -B "$SKILL/scripts/render_motion.py" work/review-01/stage/*.model3.json \
  --size 960 --physics --expression "$EXPRESSION" \
  --motion "$MOTION" --out work/extra-01.mp4
```

Save the extra videos outside the `pairs/` used for verification, and note the expression, the gesture and what you saw separately.

## Previewing all pairs

When the user asks for all pairs, or when expressions and gestures may interfere widely, preview and verify every pair without narrowing the gestures. Multiply the number of expressions by the number of one-shot files. With the full default set and 3 pointing directions, that gives **12 × 23 = 276 pairs**.

```sh
"$PY" -B "$SKILL/scripts/audition.py" "$ZIP" --source "$SOURCE" \
  --out work/review-all --size 960 --physics --pairs
"$PY" -B "$SKILL/scripts/audition.py" "$ZIP" --verify-pairs work/review-all
```

## Scope of the previews and resuming

- Both pairing modes need at least one held expression and one gesture. They use all names in `Expressions` except effects marked as always on, and all motion groups except `Idle` and `Expression`. Different files with the same tag count separately. If you narrowed the gestures with `--motion`, report only the selected one-shots.
- The normal face is separate. The stills in `faces.tsv` cover every entry in `Expressions`. Moving expressions (`Motions.Expression`) play in the reel on their own.
- If a preview stops partway, add `--resume-pairs DIR` to the original preview command. `DIR` is the previous preview folder, and `--out` is a new place. Only pairs whose ZIP, preview settings, renderer and finished-video record all match are reused. Verify the new folder the same way.
- `index.json` records the representative pairs under `sample_pairs` and all pairs under `pairs`. Each has `selection` (the choice) and `clips` (expression name, gesture tag, reference, relative path of the video, frame count and SHA-256).
- To verify again, use the original ZIP and the same preview's `index.json`, `pairs.tsv` and `pairs/`, with the skill's Python and ffmpeg (no SDK needed). It recomputes the targets and lengths from the ZIP and the choice, and checks for missing or extra videos, the actual frame counts, and the hashes of the list and the videos. Mixing up the representative and the full record is an error.

## The order to check

1. Following [checking the original against the first frame](first-frame.md), compare `first/compare.png`: from the left, the original, `default.png` and the first frame of the joined preview. `first/first.png` is the actual first frame. If there are expressions, read `expressions.png` row by row from the top left, and zoom in on the eyes and mouth in the individual PNGs listed in `faces.tsv`.
2. Play `reel.mp4` all the way through. `timeline.tsv` is at 30 fps, start frames are 0-based, and end times are outside the section. Each `clips/*.mp4` plays alone from the initial state, and physics and expressions do not carry over at the joins. It is silent. No lip sync from audio is added to the speaking idle. Test switching away from a gesture partway with [individual previews](render.md).
3. Flips, draw order and visibility switches in `check.tsv` are candidates to look at for **every gesture**. Times are from the start of each gesture. If a gesture outside the target also has candidates, preview it too. Look at the flipped meshes and the frames before and after, and tell visible breakage apart from deformation on the back side. Zero candidates does not guarantee the drawing passes.
4. In each video in `pairs.tsv` and in the extra ones, check the start, the high point and the return. Look at how the expressions differ, how the head tilt goes with the eyes and mouth, and how the hair and fingertips overlap, and step through the frames around anything that looks wrong.
5. Follow the notes of the static checks and the success counts in `stage.log` and `probe.log`, and the real IDs and gestures in `rig.json` and `events.json`. `index.json` keeps the SHA-256 of the input ZIP and the previews, the number of sections and whether physics was on. Report what you previewed and verified, which pairs you inspected and what you found.
