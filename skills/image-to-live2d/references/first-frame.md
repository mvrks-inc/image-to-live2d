# Checking the original against the first frame

Look with the motion stopped first. The unit of comparison is one character. Even defects that other gestures could hide are fixed where they were first seen.

## What to line up side by side

| Material | What to check |
|---|---|
| The original illustration `work/input/source.png` (the A-pose picture when one was made), or the design sheet the user named | The standard for the character's face, hair, build, lines, shading and outfit. Tell differences of background and expression apart |
| Only when needed, a pose reference with the same orientation | Perspective by orientation, shoulder height and the visible surfaces. Do not adopt faces or decorations that changed in generation |
| The recomposition of the split parts | Overlay them once at their original positions and order, and look for places where lines or shadows disappeared, or where parent and child drew twice |
| The real model's default pose | The state with no expression, idle, gesture, physics or outside input. The picture after going through the atlas and deformation actually loaded |
| Frame 0 of the preview or the finished video | The state with fades, initial values, expressions, the camera and previous gestures applied. For multiple cuts, also look at each appearance |

If the original is angled and the idle faces front, look separately at whether the face can be reproduced at the original angle and whether the neck and shoulders connect when facing front. Changing the pose is not a defect in itself. Judge intentional left-right differences, stylization and mechanical joints by the original's design. Do not adopt something just because it improved on the previous candidate.

## Getting the real thing out

Give the `.model3.json` of the [extracted](sdk.md#checking-loading) candidate as `MODEL`. `SKILL` is the root of the skill and `PY` the Python setup installed; the scripts use the SDK setup found ([Setting up the SDK](sdk.md)). To reuse already built Framework objects, add `--objects "$OBJ"` to the rendering command.

```sh
mkdir -p work
"$PY" "$SKILL/scripts/render_motion.py" "$MODEL" \
  --size 1536 --out work/default.png
"$PY" "$SKILL/scripts/first_frame.py" --source "$SOURCE" --default work/default.png \
  --video "$VIDEO" --out work/first-look
```

- `SOURCE` is the original PNG or JPEG, and `VIDEO` the local video you actually check. The comparison runs with the skill's Python and ffmpeg. `--pose reference.png` adds a reference with the same orientation. `--frame 45` also outputs the 46th frame counting from the start. Frame 0 is kept even if the start is black or a title. For multiple people or multiple video tracks, check the target's position and track. The tool works on the first video track.
- In a new output folder it makes `compare.png`, which lines up from the left the original, the optional pose reference, the default, the first frame and the optional extra frame; the full-size `first.png`; `frame_45.png` when asked; and `index.json` with the column order, file names and SHA256. The comparison fits each whole image into its box and shows transparent parts as white. It does not align face positions or scales automatically, and does not score the drawing.
- If there is no video yet, check up to the original and the default first. For the preview, use an idle tag that exists or the needed gesture. Keep [the rendering conditions](render.md). Tell a still output with `--at 0` apart from the first frame extracted from a real video. Without the SDK, state the extent you could check in a viewer or similar. With only a video, check with `ffmpeg -v error -n -i "$VIDEO" -map 0:v:0 -frames:v 1 work/first.png`, and hold off on the default pose and on asserting the cause.

## The order to open and look

1. **The whole.** First at the size used, check whether it is recognizable as the character without explanation, and whether the head-to-body ratio, pose, left-right weight, silhouette and density of the coloring match. Even if the colors and outfit are similar, if the face alone feels like someone else, find what is different.
2. **The face.** Open the original, the default and the first frame at full size. If needed, also line up zooms with the head widths matched. Follow the heights of the inner and outer eye corners, the iris against the white, the distance between the eyes, the direction of the pupils, the eyelids and eyebrows, the distance from the nose and mouth to the chin, the shadow of the cheeks, the hairline of the bangs and the hair ornaments. When transplanting only the eye or mouth parts, check that the original head direction does not remain. Also check for a different skin color left in small rectangles with the background removed.
3. **Body and outfit.** Trace with your eyes, on both sides, from the chin to the neck, collar, shoulder tips, upper arms, elbows, cuffs, wrists and fingertips. If the neck is cramped, there are two shoulders, or round joint lines or transparent gaps appear, look at the overlapping parts alone too. Also check belts and marks, the front and back of the hair, missing bits of sleeves and belongings, and the skin color of the hands and face.
4. **The verdict.** Put into words once what differs in which part of which image. If the identity or the connections break, "needs fixing". If there is no material to check, "not checked" per item. Keep intended differences such as closed eyes or a wave together with the reason. Do not call it "checked" just because you output the comparison or ran the script.

## Fix from where the breakage first shows

| The first difference | What to isolate next |
|---|---|
| Already different in the recomposition | Bring back the surfaces that were visible in the original. For a shoulder, hide the torso and the upper arm one at a time, and keep the border line on only one of them. For square marks on the nose or lips, check the full-size alpha, the margins of the cut and the bare skin |
| The recomposition matches but the default breaks | With [displaying a mesh alone](render.md), check the UVs, neighboring colors in the atlas, masks, draw order, and the parent-child coordinates and defaults. For a cramped neck, take the head, collar and neck apart and check their positions and how much is hidden |
| The default matches but the video breaks from the start | With the same camera, add idle, expression, gesture, blink, speech and physics one at a time. Check the values before the fade, expression overrides, the inputs before the switch and the composition order |
| Only some gestures break partway | With [Diagnosing motion](quality.md), check the middle and return of that axis, and other gestures that use the same part |

Fix it at the layer of the cause. Pasting a still over the first few frames, moving the problem out of the frame, or hiding the eyes with a blink does not fix it. Check the fixed candidate again through recomposition → default → first frame, and keep evidence that the difference is gone. Even for an existing model that cannot be rebuilt, separate the symptoms confirmed on the real thing from guesses, and state what cannot be fixed.

For an independent review, show another agent (not the user) the original, references and the first frame from the candidate ZIP under the same playback conditions. Ask for observations before sharing your diagnosis.
