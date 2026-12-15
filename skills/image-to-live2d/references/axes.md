# Moving one axis at a time to find the parts it drags along

For each parameter, decide first "the parts that mainly move", "the parts that follow a little" and "the parts that stay still on this axis". The linkage from the shoulder to the hand may be natural, but if every wrist swing pulls the bangs by the same amount, look into the parent-child relations and the extent of the deformers.

## Running it

Run the static checks on the extracted final ZIP before using it. It uses the skill's Python, ffmpeg and the Core shared library from the user's SDK that setup recorded (never a library from inside a model). The SDK's Framework and a compiler are not used. Checked with Core 6.0.1.

```sh
"$PY" "$SKILL/scripts/inspect_axes.py" "$MODEL" --out work/axes.json
"$PY" "$SKILL/scripts/inspect_axes.py" "$MODEL" --out work/arm.json \
  --id ParamArmL ParamHairRear
```

- `MODEL` is the extracted `.model3.json`. The Core is the one setup recorded (`--core FILE` to use another). Use a new name inside an existing folder for the output. Use the IDs of the real MOC (`cdi3.json` lists them). Leaving out `--id` inspects every axis.
- It fixes all other axes at their defaults, sets only the target axis to its minimum and then its maximum, and compares each pose with the default pose. If the default is at one end, not moving at that end is normal. For each condition it shows the top 4 displacements on screen. See the JSON for all of them.
- `maxShiftPx` in `axes → parameter ID → min / max → changes → drawable ID` is the largest vertex displacement. The unit is the MOC's canvas px, which differs from the px of the video output. `opacityDelta` and `drawOrderDelta` are "value at the end − default" of opacity and draw order. `drawables` has the default opacity and draw order, the texture number, the total vertex count and the number of measured vertices.
- Normally it measures only the vertices whose pixel at the vertex's UV position, in the PNG each object refers to, has alpha of 128 or more. It converts Cubism's bottom-left origin to the PNG's top-left origin and excludes positions outside the UV range. The limit for one PNG is 8192² pixels and 16384 px per side. When there is no such vertex, the displacement is `null`. Check meshes such as translucent cheeks, glows, or meshes with vertices only outside the outline again with `--all-vertices`. That option needs no ffmpeg and includes the transparent margins.
- Masks, overlaps, off-screen areas, physics, speech and combinations of several axes are not considered. Hidden variants are measured too. Do not decide by the size of the result alone; look at the target mesh and the actual footage together.

## An example judgment

If raising one arm moves the back hair almost as much as the palm, or the hair sway moves a sleeve, those parts go through the same deformer. Split the arm from the shoulder and the hair from the head into separate branches.

Once you have confirmed something unnatural in the actual rendering, consider the area of influence, re-parenting and splitting the materials again. Measure the same axis again before and after the fix, then check practical combinations such as speech + expression + bow. Variants that do not change on a single axis may appear only in another pose, and motion may exist only at intermediate keys; check those separately. Also run [the playback check of all motions](sdk.md).
