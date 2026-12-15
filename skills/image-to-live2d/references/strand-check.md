# Isolating hair sway during gestures

Check whether, when the hand waves, the hair only moves along with the body, or the hair tips also move independently. Use the same extracted model, Cubism Native SDK and ffmpeg as [the previews](render.md). The defaults are read from the MOC through [the single-axis check](axes.md), so give the matching shared library as the Core.

```sh
"$PY" "$SKILL/scripts/strand_check.py" "$MODEL" \
  --motion wave --out work/wave-hair
```

`--objects "$OBJ"` reuses a verified build. Give `--motion` a unique Type, group/Type or File. It supports only gestures whose curves all target Parameters. It stops on gestures where part opacity or the like remains and mixes with the hair changes. For the output, give an unused folder name whose parent directory exists.

## How to read the comparison

1. In `compare.mp4`, the left is the whole chosen gesture, and the right is a preview with only the hair curves kept. On the right, the gesture's other axes are fixed at the MOC's defaults in every frame, and physics is off. The framing, times and fps are the same on both sides. The default is 768×768 per side at 30 fps; change it with `--size` and `--fps`. The source videos of the left and right are `full.mp4` and `hair.mp4`.
2. In `report.txt`, check the candidate hair axes, the hair curves in the gesture, the candidate hair physics outputs, and the IDs that fall in both. `report.json` also contains all curve IDs, all physics output IDs, the fixed values and the number of changed pixels per frame. If there are physics settings, the output IDs are examined whether or not physics is applied.
3. It decodes the right video with ffmpeg and counts, over the whole screen, the pixels whose 8-bit luminance differs by 16 or more from the first frame. The frame with the maximum is 0-based. With no hair curves, too few frames to compare, or zero change, it reports "needs checking". The number is a guide to prompt checking. It varies with compression noise, the area the hair takes up and other parts moving along.
4. Look on both sides before and after the maximum difference, and right after the hand or head stops. Check the lag from root to tip, the swing back in the opposite direction, the settling, and digging into the face or shoulders. Do not pass it on pixel differences alone. In models where only physics moves the hair, the left may sway even when the right is still.

## Checking physics and custom IDs

If there are physics settings, output the same gesture into another folder with `--physics`. Physics is added only to the left. Comparing the earlier left with this left shows the effect of adding physics. If no physics settings are registered, leave out this option.

```sh
"$PY" "$SKILL/scripts/strand_check.py" "$MODEL" \
  --motion wave --physics --out work/wave-hair-physics
```

Automatic selection takes IDs starting with `ParamHair`, `ParamEnd`, `ParamTuft`, `ParamTemple`, `ParamCurlEnd`, `ParamBangs`, `ParamFringe`, `ParamAhoge`, `ParamPonytail` and `ParamStrand`, and `ParamArc`, `ParamSwish` and `ParamGust`. Names alone cannot settle the part. When other axes such as finger curls or outfits get mixed in, or with your own naming, confirm the meshes with the single-axis check, then give `--id` as many times as needed to replace the automatic selection.

```sh
"$PY" "$SKILL/scripts/strand_check.py" "$MODEL" \
  --motion wave --id ParamHairR --id ParamHairL --out work/wave-side-hair
```

## Rechecking strands that overlap

- Lines that overlapped at the start of the video are hard to see. Watch the chest and cheeks for short strands, and the cuffs and between the fingers for long strands. Zoom in not only on the frame with the largest difference but also when each strand is farthest left and right and before and after it changes direction. You can also ask another agent (not the user), with no prior information, what gesture it looked like and the first oddity it noticed.
- If, after moving, another hair tip remains cutting across, hide the hair and review the layer underneath. Include leftover outlines and shadows in the cut. If one-way interpolation behind a thin strand turns into stripes, compare skin in [underpaint interpolation](builder.md), only for small opaque areas with similar surrounding colors. Use separate filled materials for patterns, outlines and wide gaps. After fixing the cut, preview all gestures again.
- If [point tracking](render.md) is available, track the top of the head, the left and right hair tips and the strands beside the face under the hair-only condition. Give the fixed axes with --set to match fixed_defaults in report.json, and leave out physics. Write the screen size and the maximum movement from the first frame together. Do not make numbers from transparent points outside the picture. Do not turn results with different framing or characters into scores of better or worse.
