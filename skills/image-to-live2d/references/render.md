# Previewing gestures and poses locally

Use the same extracted model, SDK and Core as [the SDK check](sdk.md). You also need an ffmpeg that supports PNG, rawvideo and libx264. Prepare a working folder, and give output names different from existing files.

First, render the default pose to a PNG with no gesture and no expression. Extract the first frame of real footage separately from the video. [Checking the original against the first frame](first-frame.md) shows example runs and how to judge pass or fail.

## Watching one cycle of a gesture

```sh
"$PY" "$SKILL/scripts/render_motion.py" "$MODEL" \
  --motion wave --out work/wave.mp4
```

- `--motion` chooses from `FileReferences.Motions` in the `.model3.json`. Use a name, `group/name` (for example `Idle/S`) or the relative path of a `File`. The name comes from `Type`, then `Tag`, then the file name without `.motion3.json`. The selection must be unique and is case-sensitive.
- The default is a silent 768×768 MP4 at 30 fps. To see it larger, add `--size 1440`. The side is an even number from 64 to 2048, and `--fps` an integer from 1 to 120. From frame 0 it takes the pose at `frame number ÷ fps` seconds, and does not include a duplicate frame at the end. A remainder is rounded up to one frame.
- `--sdk` can also be given with the environment variable `CUBISM_SDK`. To reuse a verified Framework build, add `--objects "$OBJ"` to each command. The same compatibility conditions as the SDK check apply.

## Comparing a single frame

```sh
"$PY" "$SKILL/scripts/render_motion.py" "$MODEL" \
  --motion wave --at 1 --out work/peak.png
"$PY" "$SKILL/scripts/render_motion.py" "$MODEL" \
  --motion wave --at 1 --set ParamAngleX=0 --set ParamAngleZ=0 --out work/peak-neutral.png
```

Change the time, IDs and values to suit the target. `--at` is seconds from the start of the gesture, PNG only. If left out, 0 seconds. Leaving out `--motion` too draws the model's initial pose. `--set` fixes the given axes after the gesture is evaluated and before the Core deforms. It also works for MP4. Unregistered axes, out-of-range values and duplicates of the same axis are not accepted. Neither the model nor the motion files are changed.

For example, if the hair digs into the face in a head tilt, return only the head angle to its initial value at the same time and see how the outline and overlaps change. Near a switch, also check the frames before and after in the MP4. The default PNG evaluates the given time directly, so floating-point rounding or discrete switches can make it differ from the matching frame of the video.

## Comparing physics for hair and decorations

By default, physics settings are not loaded. With `--physics`, the settings that `FileReferences.Physics` of the model points to are evaluated with Cubism Native. Render both with the same gesture, framing and fps, and compare the hair tips just after the head changes direction and the sway after the motion stops.

```sh
"$PY" "$SKILL/scripts/render_motion.py" "$MODEL" \
  --motion shake_head --fps 30 --out work/shake.mp4
"$PY" "$SKILL/scripts/render_motion.py" "$MODEL" \
  --motion shake_head --fps 30 --physics --out work/shake-physics.mp4
"$PY" "$SKILL/scripts/render_motion.py" "$MODEL" \
  --motion shake_head --fps 30 --physics --at 0.6 --out work/shake-f18.png
```

- The elapsed time at the first frame is 0 seconds. After that it advances physics one frame at a time, and the sway carries over even when the gesture changes with `--then`. With `--physics --at`, it advances from 0 seconds in the same steps, and evaluates the remaining fraction of a second last. The output is only the one frame at the given time. To match a video, give the same `--fps`.
- It evaluates the gesture and the expression, and runs physics with the values fixed by `--set` as input. If a physics output is also in `--set`, that axis is fixed again before rendering. If the motion file itself records hair motion, the hair moves even without physics. When both are used, check for amplification or cancellation of the sway too.
- If there is no physics reference or it points outside the model, it stops when `--physics` is given. Version 3 settings are supported. It checks the array counts, vertex numbers, input and output kinds and the parameter IDs in the model. `Meta.Fps` in the physics settings may be left out. The preview accepts 0 to 1000.

## Layering expressions and interruptions

Pass the full `Name` from `FileReferences.Expressions` to `--expression`. The examples use the smile (`happy`) in the default ZIP. It holds one expression at full strength from the start. It overrides in the order gesture → expression → `--set`, so keep previews with the eyes or mouth fixed separate from previews without fixing that show the conflicts.

```sh
"$PY" "$SKILL/scripts/render_motion.py" "$MODEL" \
  --motion motions/point.motion3.json --at 1.2 --expression happy \
  --set ParamMouthOpenY=0.5 --out work/smile.png
"$PY" "$SKILL/scripts/render_motion.py" "$MODEL" \
  --motion wave --then fist_pump 1.5 --expression happy --out work/cut.mp4
```

`--then` gives the next gesture and its start in seconds. In an MP4, it can switch once, partway through or at the end of the first gesture. It renders from the first frame at or after the given time to the end of the second gesture. Compare switching partway and at the end with the same camera. If the arm drops in a short time or part of the hand stays behind, check the time the switch needs and the exit pose. Check the actual tags, times and value ranges with [the SDK check](sdk.md).

## Identifying the parts actually used

Check whether the picture made to match the references appears in the given pose on the exported model.

```sh
"$PY" "$SKILL/scripts/render_motion.py" "$MODEL" \
  --motion wave --layers --out work/check.mp4 > work/layers.csv
"$PY" "$SKILL/scripts/render_motion.py" "$MODEL" \
  --motion wave --at 1.2 --only ArtMeshHair --only ArtMeshFace --out work/head.png
```

1. `--layers` prints to standard output what is drawn in each frame, in order, with the time, mesh ID, texture number (0-based), draw order and mesh opacity. For a PNG, `frame` is always 0, and the given time appears in `seconds`. Use it separately from `--point`. Save the output to a new file.
2. Give real IDs from the table to `--only`. Several are allowed. Meshes not given are still computed if needed for clipping masks. Opacity and deformation stay as they are; hidden pictures are not forced to show. Match the pose and time to the target.
3. Even when listed in the table, a part may not show in the finished picture because of a transparent texture, a mask or a picture in front. Compare the picture of the target part alone with the whole at the same time. Check swaps in the frames before and after too.

An example that looks for parts that did not appear in the first frame of the MP4. Changes in the deformation or draw order of existing parts are not included in this difference.

```sh
"$PY" - <<'PY'
import csv
with open("work/layers.csv", encoding="utf-8") as f:
    rows = list(csv.DictReader(f))
first = {r["mesh"] for r in rows if r["frame"] == "0"}
for mesh in sorted({r["mesh"] for r in rows} - first):
    hits = [r for r in rows if r["mesh"] == mesh]
    print(mesh, hits[0]["texture"], hits[0]["seconds"], hits[-1]["seconds"])
PY
```

## Following the same landmark

Measure whether patterns and joints moved together when the head or hand moved. First output a PNG of the initial pose, leaving out `--motion` and `--set`. Look up the mesh IDs in `drawables` of [the single-axis check](axes.md), and pick X to the right and Y downward from the top left of the image, in pixels. Use the same `--size` as the preview. Here is an example format that tracks the wrist and fingertip. Replace the coordinates and IDs.

```sh
"$PY" "$SKILL/scripts/render_motion.py" "$MODEL" \
  --motion wave --size 768 --point ArtMeshHand 522 430 --point ArtMeshHand 554 457 \
  --out work/hand.mp4 > work/hand.csv
```

The CSV has, per frame, the time, the point number in the given order (1-based), the mesh, X, Y and the mesh's opacity. The distance between 2 points is `hypot(x2−x1, y2−y1)`. For only a given time, use `--at` and a PNG. Make the outputs, CSV included, new files.

It finds the first triangle that contains the point in the initial pose, and computes the deformed coordinates with the same ratios relative to its vertices. This is **the position of a landmark attached to the picture**. Coordinates come out even in transparent margins, outside masks and on hidden surfaces. It cannot follow the highest outline, or the same part on another picture that swapped in. Always check against the picture rendered at the same time.

## What it can confirm

- The Native Framework evaluates motions and fades, and the Core computes each frame's meshes from the MOC. A dedicated simple CPU renderer applies the original PNG textures, draw order, opacity, normal, additive and multiplicative blending, multiply and screen colors, and masks and inverted masks. It fits the whole canvas into the center of a square, draws at twice the size on a light gray background, and scales down.
- It reads MOC files up to format 5.0 (this skill writes format 4.0). Newer blend modes and offscreen rendering are not supported. Interpolation, mask borders, colors and the handling of transparent parts differ from the GPU version. PNG textures are up to 8192×8192 pixels in total, and a single gesture up to 1 hour.
- Based on the initial pose, it evaluates the given gesture, an optional next gesture and a fixed expression, and physics when given. It does not include transitions between several expressions, expression fades, automatic restarts of idles, automatically added breathing or blinking, audio sync, or an app's own playback processing or framing. Check the gestures in the app that will play the model too.
