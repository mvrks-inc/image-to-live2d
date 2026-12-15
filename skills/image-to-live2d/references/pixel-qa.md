# Checking the screen edges, gaps at the eye corners and the split of the fingers

After the whole-body production previews, compare the video rendered from the production ZIP with the transparent PNGs of the fingers used in production. You need Python 3 and ffmpeg. The SDK does not have to run again. The target is the parent directory of a production result that has both `build/` and `review/`. It cannot judge from stills or the model ZIP alone.

```bash
"$PY" -B "$SKILL/scripts/guard_pixels.py" work/run-01 --out work/pixel-qa-01.json
```

It also prints the same JSON to standard output. `--out` must be a new file. From Python, call `guard_pixels.inspect(Path("work/run-01"))`. It does not change the input.

## Verdicts and rechecking

- If `ok` is true, the exit code is 0. It means no place met the detection conditions of the 3 items. Judge image quality and expressions on the real thing.
- If candidates were detected, it is `fail`; if needed files, tracking points, resolution and so on are missing, `unverified`. In both cases `ok` is false and the exit code is 1. Check the reasons in `failures` and in each item's `issues`. The other items are checked independently.
- See `hits` for each item in `checks`. `frame` in the video is numbered from 0 at the start of the section. For the full preview, add the start frame from `review/timeline.tsv`. `L` and `R` are the character's left and right. `box` is left, top, right, bottom with the origin at the top left; the right and bottom edges are not included. The eye corners are video coordinates, and the fingers coordinates on the production canvas.
- Zoom in before and after the flagged place, and compare the original, the normal pose and the gesture. After fixing settings or materials, preview again into a different production folder. When white decorations or intended overlaps become candidates, keep the section, frame, zoomed image and the reason for your judgment in your findings. Keep the automatic result as it is.

## What each item looks at

| Item | How it judges | Where to look when fixing or checking |
|---|---|---|
| `frame_edges` | In every frame of every section in `review/clips`, 2 or more consecutive pixels on the border that differ by 32 or more from the standard renderer's background luminance of 244 are a contact candidate. The minimum margin on each side is checked up to about 1/30 of the screen width from each edge. A value equal to `margin_cap_px` means that distance or more. | Check the top of the head, hair ornaments, waving fingertips and soles. Consider adding transparent margins while keeping the original, or adjusting how far things are lifted. |
| `temple_gaps` | Tracks the eye corners in `shake_head` and checks an area about one eye width. A transparent area not present in the first frame that appears at a nearby relative position for 2 or more consecutive frames is a candidate. Background that continues outside the check window is excluded. | Check the left and right temples, between the eye corners and the bangs, and behind the side hair. Widen the underpaint exposed by motion, and check that no hole opens during blinks either. |
| `finger_fragments` | For all 10 fingers of the left and right normal hands, it compares the pixels with alpha 128 or more against the lines connecting the finger's base, joints and tip. It measures connected areas that are more than 1.5 times the radius from their own axis and within 1.15 times that radius of another finger's axis. Areas within twice the radius of a neighboring base and tiny dots are excluded. | Show each of the 2 detected fingers alone. Redraw the border along the transparent gap between the fingers in the original, and check the connection to the palm and the bent poses. |

## Head-shake transparency and tracking points

For the head shake only, `audition.py` records `review/coverage/<section number>.gray.gz` from the same SDK rendering as the video. It averages the composite alpha of each 2×2 block of the double-size rendering, one byte per pixel in row order from the top, concatenates all frames and compresses them with gzip. Extracted, it is (the preview's side in pixels)² × (frames in the section) bytes. 0 is transparent and 255 opaque. It checks the SHA-256 of the compressed file recorded in `review/index.json` and the actual number of pixels. If a recorded file is missing or broken, preview again.

- `source: alpha` checks the left and right eye corners in every frame. It narrows to cases where an area with alpha under 144 has pixels under 96, excluding opaque whites of the eyes and white decorations. If there are `eyeL0`, `eyeL1`, `eyeR0` and `eyeR1` on the skin mesh, it is `tracking: eye`. For each eye, 0 is screen left and 1 screen right. Models without tracking points use `tracking: jaw`, which estimates the position from the chin.
- Previews that did not record composite alpha are `source: rgb`. When the difference in horizontal movement between the chin and the throat is 10% of the eye width or more, it looks for a continuous area close to the background color at the eye corner on the side the face moves away from. This method can mistake white decorations or reflections for gaps.

## What numbers cannot decide

It assumes the standard preview's square screen, a single-color background, a head shake starting from the normal pose, and finger layers the same size as the original. Borders close to the background in brightness, contact of a single pixel, a gap in a single frame, a gap that is always open, and gaps that arise outside the head shake also need visual checks. It holds off judging when the eye width is under 12 px, most of the eye corner is transparent, or the tracking points move too little in the chin-estimate method. Extra hand shapes are not covered. Zoom in on each hand shape to check finger overlaps, hidden joints, nails and accessories, and the connection to the palm.
