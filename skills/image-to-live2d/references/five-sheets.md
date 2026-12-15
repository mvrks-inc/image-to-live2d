# Preparing five motion reference sheets from the original

The original is `work/input/source.png`. For a new model it is the user's picture or the A-pose picture made from it (below). For an existing model it is the picture the model was made from. The sheets, the measurements and every check (`--source`) use this same file. A whole-body turnaround is usually not needed. A bow is outside the standard.

## Straightening the pose first

This is only for a new model. Keep the user's picture unchanged in `work/input/`, for example as `work/input/original.png`. If it already shows the whole body from the top of the head to the feet, standing with both arms lowered at the sides, copy it to `work/input/source.png` and go on. Otherwise make an A-pose picture first. This covers a picture that stops at the waist or the chest, a hand that is raised, crossed, behind the back, in a pocket or holding something, and a character who sits or leans.

- Attach the user's picture as **image 1** and `assets/a-pose.png` from this skill as **image 2**. Image 1 is the only reference for the character and the art style. Image 2 is a guide for the pose and composition only. Use the instruction in `assets/a-pose.txt` as it is, and add a line only for a decoration that must not change. Built-in image generation takes the same order and instruction.
- With `imagegen.py`, run it from the working folder. It keeps the order of `--image` and saves `a-pose-1.json` with the means, the prompt and the hashes of both inputs. Number each try (`a-pose-2.png` and so on).

```sh
"$PY" "$SKILL/scripts/imagegen.py" --image work/input/original.png --image "$SKILL/assets/a-pose.png" \
  --prompt-file "$SKILL/assets/a-pose.txt" --size 1024x1536 --out work/input/a-pose-1.png
```

- Open each try next to the user's picture. Adopt it only when it shows the same person with the same face, design, colors and left-right features, the whole body from the head to the feet with a margin, both arms lowered a little away from the body, and five fingers on each hand. Also check that nothing (a face, hair, clothes or the drawing style) came from the guide. Copy the adopted try to `work/input/source.png`.
- If a try falls short, try again with a line that names what to fix. Stay within the tries the user allowed, and make no more than 3 in all. Do not ask the user to choose between tries.
- If no try passes, stop before the sheets. Do not build from the picture that was not straightened. Tell the user what the best try still lacked, for example a hand that stayed raised, feet that were cut off or a changed ornament.
- From here on, "the original" is this `source.png`. Attach it alone for the 5 sheets. The guide is not attached again.

For an existing model, keep its original and its pose. If another pose, such as an angled one, is specified, use that picture as the standard. Add an idle picture only when the original cannot be moved as it is, and choose by comparing.

## Generating and choosing

Generate them with your built-in image generation, or with `imagegen.py` (an OpenAI or Gemini key in `.env`), and **attach the same original every time**. Equivalent material the user already has can also be used. Each sheet can be generated independently. Actually open each image and check the order of the boxes, that it is the same person, the left and right of what they wear, the number of fingers, the joints and the inside and outside of the sleeves. If something differs, reject only that part and redraw what is needed. If neither is available, ask the user in the one message of "Check first" in [SKILL.md](../SKILL.md) to make the pictures with a tool they have (for example ChatGPT). Give them the two images and the instruction above for the A-pose picture when it is needed, and the instruction below for the 5 sheets made from it. The standard checks need them. Check the pictures they give you in the same way.

The shared generation instruction is "Keep the same person, build, outfit, lines, coloring, light source and left-right features as the attached original. Fixed camera, evenly spaced boxes, plain background. Same size, read from the top left to the right, then the next row. No grid lines, text, numbers, afterimages or other people." Always state the particular decorations and the hand to use. Save one PNG of each of the following in `work/sheets/`. With `imagegen.py`, run it once per sheet from the working folder (it also saves `<name>.json` with the means and the prompt):

```sh
"$PY" "$SKILL/scripts/imagegen.py" --image work/input/source.png \
  --prompt-file work/sheets/angles.txt --size 1024x1024 --out work/sheets/angles.png
```

| File | Contents |
|---|---|
| angles.png | Square, 3 columns × 3 rows. From the top of the head to both shoulders. Top row looking slightly up, middle row level, bottom row looking slightly down. In each row from the left: facing screen left, front, facing right. As a guide, the face turns about 20 degrees left and right and about 12 degrees up and down, with no change of expression. Keep the camera, scale, shoulders and collar still. Turn the head, hair and headwear together. Show how the near and far locks overlap the cheeks and what appears below the chin. Discard cues from a sliding crop, a changed hairstyle or a tilted hat. |
| expressions.png | Square, 3 columns × 3 rows. Same direction and scale. Normal, happy with eyes closed and smiling, gentle / surprise with the mouth open about as much as speaking, sad, serious / embarrassed, thinking, angry. Show the differences in the eyebrows, eye corners, cheeks and mouth corners, at a size where the inside of the mouth, the tongue and the closed eyelids can be read. |
| wave.png | 3 columns × 2 rows. Idle → the elbow moves and brings the hand to the hip → shows the side of the hand and turns the forearm → waves the palm outward beside the face → turns it back inward → idle. |
| emphasize.png | 3 columns × 2 rows. Idle → bends the elbow → partway through curling the other fingers, leaving the index finger → points diagonally outward → lowers while uncurling the fingers → idle. |
| excited.png | 3 columns × 2 rows. Idle → lifts the hand → partway through folding the ring and little fingers with the thumb on them → peace sign beside the face → uncurls the fingers and turns the hand → idle. |

These 5 sheets are used for checking the production version. `excited.png` shows the peace sign and `emphasize.png` the quick point (see "Gesture names" in [SKILL.md](../SKILL.md)). The model ZIP includes the peace sign where supported. Request the quick point separately. The expression `excited` is delight. The held finger point is `point`.

Preview [all selected gestures](edition.md) from the model ZIP. Zoom in on the palm direction in the open-palm presentation and the thumb and index finger of the finger heart. Check the fingertip near the chin when thinking, the second lift of the fist pump and the extended thumb during a wink. If these hand shapes or the overlaps of the sleeves cannot be judged from the 5 sheets, add [per-gesture references](pose-sheets.md).

The 3 arm sheets use the same hand, and include the fingertips when the hand is lowered from the top of the head, both elbows and the hips. The character's left is screen right. Keep a framing in which the hand is not cut off at the side. Do not separate the wrist and the cuff. Pointing at coordinates also uses the opposite arm, so check [the split materials of both arms](full-rig.md), and preview pointing left, right and diagonally up on the real model.

## Applying them to the model

- Save the 5 sheets above with the means of generation and the prompts, and `notes.json`, in `work/sheets/`. The JSON has 5 keys, the file names without extensions, and each value describes in sentences **the adopted frames, the specific place they are applied, and what was excluded or decided** (for example `"wave":"From ③ the side of the hand to ④ the palm. Run the sleeve along the cuff. Do not use the extra finger in ⑤"`). For the 3 hand sheets, tell the way up, the key moment and the return apart. Add a sixth key, `source_sha256`, with the SHA-256 of `work/input/source.png`. `check_sheets.py` needs all 6.
- Check the input with `"$PY" -B "$SKILL/scripts/check_sheets.py" work/sheets --source work/input/source.png`. Match the poses of the references to the actual [pivots and deformation](pose-to-rig.md) by the hip position and the shoulder width. List the palms, the inside of the cuffs and the back hair newly visible in the adopted frames, and the parts moved in the face. Use the original lines and colors for surfaces that are the same as the original, and fill in only the missing surfaces. Do not swap whole low-resolution whole-body frames.
- For the face, compare the normal pose in the middle with the original. Make eye opening and mouth opening independent, and register [the eye and mouth materials](face-controls.md) and their deformation. For a closed-mouth original, fill in the open mouth and the tongue, and set `source_state: "closed"` and `rest: 0`. If serious, embarrassed and thinking look alike in the preview, review the eyebrow angle, gaze, lower eyelids and mouth corners one by one. Do not fix the mouth opening for speech in expressions.
- For the hands, after [measuring the normal hands](full-rig.md), register the bundled hand shapes with `equip_hands.py`. Choose a [continuous grip or a side view](encore.md) to match the reference. Existing shapes and targets are not changed automatically. As needed, give something like `{"frame":8,"through":11,"variant":"Side","name":"relax","amount":0.25}` in `actions.<gesture name>.<side>.shapes`. Ranges include both ends. Do not overlap the sections. Hand shape selection switches by integers, and the finger curl and spread are interpolated inside the same picture. If the outline jumps, fix it from the wrist position, the orientation and size of the material, and the time the curl starts.

## Reading the previews back

After [full production](produce.md), compare with [the full inspection](portrait.md). To check individually, run the following, giving the original before transparent margins were added. If the configured side differs, the side chosen in each of project.json's actions is used.

```sh
"$PY" -B "$SKILL/scripts/check_sheets.py" work/sheets --source work/input/source.png \
  --run work/run-01 --out work/sheet-check.json
```

It checks the 5 files and the record, that the original matches, and, from the actual SDK tracking points, normal hand → in-between → key moment → in-between → normal hand for each gesture. The default key-moment names are Palm, Point and Peace. Give materials with other names in notes.json, like `"peaks":{"wave":"<other name>"}`. This does not include judging the look.

In the result, start and end are 0-based within each clip and include both ends. Zoom in on the 2 frames before and after each switch in the clip, and check at normal speed too. Also look at the return to idle. For the face, line up left-right and up-down angles and the real model's 8 expressions with the original's face. Report where it differs from the references, what was adopted, and the problems that remain. Put the references in the editing materials, and do not include them in the model ZIP.

## Reproducing the references' faces on the real model and checking

After extracting the production ZIP, preview in the same order as the references. MODEL is the path of the .model3.json extracted into the production version's review/stage/. Give a directory that does not exist yet as the output.

```sh
"$PY" -B "$SKILL/scripts/face_audit.py" "$MODEL" --out work/face-check
```

- `angles` are the combinations of X at −20, 0 and 20 and Y at 12, 0 and −12. These are parameter values and do not guarantee the apparent angle. For new models, use [the measured face](portrait.md). For a model that does not use the 9-direction measurements and shows little difference from the front, adjust `body.look_depth` from 0 to 1 on the whole-body model. If left out, it is 0. At 1, the movement of the central face and chin increases and the far cheek shrinks. If the pupils or ornaments squash sideways, weaken it. If the chin's original outline remains on the neck, fix the underpaint.
- `expressions` shows neutral and the 8 production expressions, or the selected held expressions in [the model ZIP](edition.md). Check `happy` on its own with both eyes open. The preview sets mouth opening to 0.7 for `surprise` and `excited` without changing the expression files.
- `detail` includes a neutral wink on each side, half-closed eyes during speech, both eyes closed with the mouth fully open, four gaze directions and the open mouth with both eyes open. When `happy` is available, the preview uses it for the full closure and adds smiling winks in `detail/10.png` and `detail/11.png`. Compare them with `detail/1.png` and `detail/2.png` respectively. Check for gaps in the skin, visible iris or white under closed lashes, and lines inside the mouth.
- `render.json` records each pose and image hash. Check the transition into and out of each pose in video.

## Margins above the head and below the feet

In every frame of the full preview, check that the top of the head, the soles and the hands do not touch the frame. If margins are needed to fit the whole body, keep the original image and add transparent margins of equal width at the top and bottom or left and right of the production canvas. Move the hidden surfaces, pivots, crop areas, pictures and tracking points by the same amount. Give the original in `notes.json` and `check_sheets.py --source`. When the production canvas's hash differs, the check confirms that the added area is transparent and that all the original pixels match in position, opacity and visible RGB, and records `canvas_sha256` and `padding`. Scaling, color changes and shifting to one side are not allowed.
