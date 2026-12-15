# Producing a whole-body model and previewing it from the production ZIP

The `build/` you get from this step is the production source that passed the automatic checks. For a new model, finish [the full inspection of the production version](portrait.md) and the visual checks, and go on to [making the model ZIP](edition.md). The production version's `excited` (peace sign) and `emphasize` (quick point) are used for comparison with the references and for the automatic checks, so do not change them.

Following [measuring the original and preparing the materials](builder.md) and [the whole-body production standards](full-rig.md), split the left and right shoulders, sleeves, palms and each finger, the face, the neck, the outfit and the legs. If there is hair, give the hair strands and make `physics_weight` greater than 0. The default is 75. If hair is visible but the settings are empty, look at the original and fill them in.

Before whole-body production, measure [the tracking points of the chin, collar and sleeves](neck-and-sleeve.md). Even when updating the settings, keep the original tracking points. The results are checked in the joints of contract.json.

## Production

Run in the working folder (the folder that holds `work/`). The scripts use [the Cubism Native SDK](sdk.md) that setup found; `--sdk DIR --core FILE` uses another. Give a folder that does not exist yet as the output.

```sh
"$PY" -B "$SKILL/scripts/produce.py" work/ready/project.json --out work/run-01 \
  --size 960
```

- To use a full set of full-size split PNGs, give the project saved with that split and add `--parts "$PARTS"`, for example `work/arm-split/project.json --parts work/arm-split/parts`. If there are Framework objects whose compatibility you have confirmed, `--objects "$OBJ"` reuses them. Previews are 30 fps, with a default side of 960 px.
- It goes in this order: generating the model, PSD and production ZIP → checking [the pointing declarations of both arms and the axis of the 60% toward the fingertip](point.md) → switching every hand shape in the Core and measuring each finger's curl → making the sheet of both hands → reopening the ZIP and [previewing every gesture](audition.md) → [the hair comparison in wave](strand-check.md) if there are strands → numeric checks. The previews always use the tracking points and targets of the model produced, with physics on if there are strands.
- If it stops partway, fix that place and produce again into a new output folder. An intermediate ZIP or partial previews have not passed the numeric checks.

## Reading the results

| File in the output folder | What to check |
| --- | --- |
| `review/first/compare.png`, `review/first/first.png` | The connections of the face, neck and shoulders, hands and clothes in [the original, the default pose and the first frame](first-frame.md). Look at this first. |
| `build/point.json` | With a pointing hand shape: the production ZIP's hash, the finger's opacity in the Core, and the difference between the finger direction from the vertices and weights and the axis of the picture. Production stops if it is over 1° or not shown. |
| `hands/check.png`, `hands.json` | Left and right of every hand shape, hidden sleeves, display combinations, measurements of the 5 fingers. |
| `review/reel.mp4`, `review/timeline.tsv`, `review/expressions.png` | Every section of the idles L and S and wave, nod, head_tilt, shake_head, emphasize and excited, and every expression. |
| `review/probe.log`, `review/rig.json`, `review/events.json` | The SDK's load counts, axis changes, the movement of the left and right shoulders, sleeves and hands and of the trunk, and flipped triangles. Measured before physics. In new production, if there are flipped triangles, fix the deformation and its area, transparent areas included. |
| `review/movement.json` | The arm lengths, raised hand, wave, lower body stopping and fingertip target errors from [the actual preview coordinates](performance-check.md). |
| `strands/compare.mp4`, `strands/report.json` | On the left the whole with physics, on the right only the hair curves without physics. The amount of change on screen is for reference. Look at the actual overlaps and return of the hair tips. |
| `build/` | The settings, original, split materials and PSD for editing, and the production `*-model.zip`. |

From the SDK log, confirm that the hips, hip up-down, hem, lean, twist and shoulders, the left and right upper arms, elbows, wrists and depth, and the curl and spread of each registered finger changed somewhere across the sections. For hair strands, check the curves on the root side and tip side, the changes in actual playback and the physics outputs in every gesture. The input change of each axis and the movement of each mesh are separate measurements; isolate whether a particular axis alone moves the intended part with [the single-axis check](axes.md).

## Rechecking a finished run

For a finished run with a contract, reuse the saved outputs and previews. This command checks the file hashes and evaluates the recorded motion data without building or starting the SDK.

```sh
"$PY" -B "$SKILL/scripts/produce.py" --audit-run work/run-01
```

## Keeping the features from before a fix

When the numeric checks pass, the same record is saved in `contract.json` and `build/contract.json`. The record next to the input settings is used for comparison automatically. If you moved the settings elsewhere, or want to keep an even earlier version too, add `--baseline`. It can be given several times. The following example builds a revision after editing the split images.

```sh
"$PY" -B "$SKILL/scripts/produce.py" work/run-01/build/project.json --parts work/run-01/build/parts --out work/run-02 \
  --baseline work/run-01/contract.json
```

It stops on reductions in parts, axes and ranges of motion, axes that actually moved, hand variants, hair strands and physics outputs, tracking points, the number of targets per gesture and side, gestures and expressions. Replacing hand shapes of the same gesture on the same side, or changing backings or cuff following, gives warnings; compare the middle of the acting with the previous version. Target positions and frames can be adjusted. Renaming is detected as deleting the earlier item.

When redoing from the split, keep the input before filling and its settings, and give those. The `files` in the output `build/project.json` may point to parts that were already filled. To reproduce with the same pictures, use `--parts` as in the example above to avoid painting twice.

When production stops partway and there is no contract.json, look at the log and the remaining previews and fix the cause. Even when the numeric checks pass, the drawing and acting still need checking by eye.

## Automatic draft cleanup

New builds and previews can use less space immediately, even for protected versions. On macOS the skill tries transparent filesystem compression for large `.moc3` files. When staging a model ZIP next to its `export/` folder, it can share storage for identical files on macOS and Linux filesystems that support copy-on-write. The preview still uses the exact ZIP contents. Editing one copy leaves the other intact. Unsupported systems use regular files. These optimizations leave previous runs in place, work independently of cleanup, and keep the usual paths for debugging.

Draft cleanup is on by default, including when there is no settings file. To turn it off, set `enabled` to `false` in `retention.json` in the [tool folder](sdk.md#setting-up-the-sdk). If the file does not exist, create it with this content.

```json
{"enabled": false}
```

For selective exclusions, leave `enabled` set to `true` or omit it. Use `protect_names` for a list of case-insensitive matches within model names or at the start of folder names. Use `protect_paths` for a list of absolute folders to exclude, including their children. If a protected folder contains any preview or inspection file due for cleanup, the whole run stays intact. Keep character names stable and use one work folder per character. Only new numbered `run-01` directories with a matching full inspection in a sibling `qa-01` directory are eligible. Existing runs without a production record are left alone.

After reviewing the previews, choose the appropriate action for each run. Substitute the actual run number. A pin is permanent. Leave a temporary comparison unmarked until you finish using it, then mark it as reviewed only if it passed visual checks and has been superseded.

```sh
# Protect the final delivery or a permanent reference, including its previews.
"$PY" -B "$SKILL/scripts/retention.py" work/run-03 --keep

# Mark a superseded draft only if its visual checks passed.
"$PY" -B "$SKILL/scripts/retention.py" work/run-01 --reviewed

# See the size and runs eligible for cleanup, without removing files.
"$PY" -B "$SKILL/scripts/retention.py" work/run-03
```

A successful production or a `--reviewed` decision checks older drafts in that work folder with the same model name. To run this check and apply it immediately, use `--apply`. No background service runs. The two most recent reviewed versions stay complete. A draft must also be at least 24 hours past its visual approval. Numeric success alone leaves it pending. An interrupted inspection, failure, or unresolved issue must stay pending. Mark a previously reviewed version with `--keep` before investigating an issue or using it for comparison.

Cleanup permanently removes only unchanged intermediate clips, face renders, coverage masks, hair test videos and staged files matching the preserved production ZIP. It keeps the editable build, parts, PSD, ZIP, main reel, settings, logs, reports, and delivery previews. A cleaned draft cannot be re-audited in place. Rebuild from its saved inputs in a fresh folder. For immediate debugging, use `produce.py --audit-run` on an intact run.
