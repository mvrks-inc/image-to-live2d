# Drawing several poses on one sheet and deciding the parts you need

This is for gestures beyond the standard ones. The standard gestures are checked against [the five reference sheets](five-sheets.md).

While keeping [the standing pose in the original](first-frame.md), check which orientations, overlaps and contacts are newly needed. Decide the first gesture, and keep the original, the idle pose, the prompts used and what was adopted in the working folder.

## 1. Decide how many references to make

| Gesture | First reference | Focus |
|---|---|---|
| Speech, breathing, blinking | Try directly with the existing mouth, chest and eyes | Open, half closed, fully closed. Fill in only the missing inside of the mouth or closed eyes |
| Smile, serious, surprise and so on | Put the face alone on 3 columns × 3 rows | How the eyebrows, eyes, cheeks and mouth corners change on the same face in the same direction |
| Nod, head tilt, head shake | For example, one gesture per row on 3 rows, 3 poses each | A different gesture per row. Tell head direction and gaze apart |
| Bow, wave | As a rule, one sheet of 3 columns × 2 rows per gesture | Include the middle where the hips and hands, or the palm direction and the cuff, swap |
| Clapping, heart, finger point | 6 to 9 poses per gesture. Add zoomed views of the hands if needed | Which hand is in front, finger contact, the connection between the wrist and the cuff |
| Contact with props, complex acting | Choose the needed moments from a reference video the user gives | Camera movement, wind-up, acceleration, recoil. Fill in only the missing angles with stills |

If existing references or models show the needed shapes, reuse them. If you use generation, use your built-in image generation or `imagegen.py` (an API key in `.env`). Record the means and the prompts. If generation cannot be used, follow the same steps with a reference video, pictures the user has, or roughs.

Putting them on one sheet reduces the number of generations but lowers the resolution of details. For example, 3 columns × 2 rows at 1536×1024 is 512×512 per frame including margins. That is too small to use the fingers, lettering and inside of the mouth as final materials. The price also depends on the output resolution and the service. Do not make high-resolution versions of every gesture from the start.

## 2. Decide the shared idle pose and generate the gesture references

Attach the same original to each sheet, and if you adopted a different idle pose, attach that too. Referring only to the previous generation makes the face and outfit drift. Keep the pose of the original in the default picture (the A-pose of a new model, or the raised hand or head tilt of an existing model's original). If the acting changes it, think about the preparation and the return.

### The shared instruction

Replace the square brackets with the actual content, and add one of the per-gesture instructions below. To fit the whole body, also change the sheet's aspect ratio to suit tall cells.

> Draw one Live2D pose reference sheet of the same person as the attached original. Landscape 3:2, an even 3 columns × 2 rows, from the top left to the right, then the bottom row from left to right. One of the same person in each cell. Plain background, with margins so that neighbors do not overlap. No grid lines, numbers, captions or afterimages. Fixed front camera, from the top of the head to mid-thigh, at the same scale in every frame. Keep both elbows and the fingertips inside the frame. The reference is [the knot at the waist and the width of the pelvis]. Keep the hair part, eye color, outline, outfit shape, line width and [the hair ornament on the character's left = screen right, etc.]. Do not flip horizontally. Move the given parts starting from [the shared idle pose].

### Bow

> ① Standing upright, making eye contact. ② Upper body still upright, both hands put away in front of the hips. ③ Leaning forward from the hips, the gaze goes down. ④ The deepest bow. The head looking at the floor follows the tilt of the back; the round top of the head, the part and the tops of the shoulders show widely, and the bangs fall over the eyes. ⑤ Rising from the chest, with the head and hair tips following a little later. ⑥ Making eye contact and smiling in the shared idle pose. Keep the position of the hips, and keep the mark on the chest and the thickness of the face.

If an existing model's original has a raised hand, put lowering the hand partway in ②, and both hands put away in ③. Also decide what to do with anything held in the hands. Do not replace the original idle pose to match picture ⑥ without permission. Also compare with [the failure examples of the bow](bow.md).

### Wave

> Greet with the character's right hand (screen left). ① Idle. ② Bend the elbow lightly and bring the wrist to hip height. Show the relaxed hand at an angle. ③ The forearm points diagonally up, partway through turning from the side of the hand to the palm. ④ Raise the wrist near the shoulder, palm toward the viewer, fingertips tilted outward. ⑤ Keeping the elbow in place, turn the wrist inward. ⑥ Lower the hand and return to ①. Keep the other hand fixed, and do not let the fingertips hide the face.

If the sleeve overlaps differently going up and down, add the way down too. For frames where the fingers are ambiguous, use only the arm angle, and remake only the needed palm direction at high resolution.

### Expressions

Change the sheet in the shared text to square 3 columns × 3 rows, the range to the top of the head to the shoulders, and the reference to both eyes and the chin.

> Top row: normal, bright smile, gentle smile. Middle row: surprise, serious, sad. Bottom row: thinking, embarrassed, smiling with eyes closed. Keep the face direction and size the same in every frame, and make the differences with the height of the inner and outer eyebrows, the eyelids, the cheeks and the mouth corners. No symbols or hands.

This is a list of expression candidates. Do not play the 9 frames as a sequence. Normal is releasing the expression, and the smile with eyes open and closed can be handled as a combination of shapes. Match each [expression tag](edition.md) to its drawing, and keep the mouth opening for speech independent.

## 3. Choosing among the generated pictures

- Check the number of cells, the order, the margins, the head-to-body ratio and the positions of the waist and shoulders. If the cells are off, fix the display ranges. Align the hips, and tell changes of perspective apart from a mere zoom or vertical shift.
- Sort each frame into "adopt", "adopt in part" and "redraw". A profile that is someone else, extra or missing fingers, changed lettering, flipped sleeves and vanished hair ornaments: leave out those parts. Do not overwrite the original with the reference's face or lettering.
- Line up the start and end of each gesture side by side. Separate sheets may differ in the other hand or the gaze. Choose a shared neutral pose, and adopt only the parts you want to move. For continuous gestures such as wave → bow, check that the transition works with the same hand and sleeve.
- If only a few parts need fixing, redraw them with emphasis on that part. Enlarging the whole cell does not add finger information. In a high-resolution request, attach the original and the adopted frames, and give left and right as seen by the character, the pivots, the backs needed and what it overlaps.

## 4. Combining all gestures into one model

Before splitting, make a table like the one below. Keep the keys that decide the shape separate from the timing keys that decide when it passes there.

| Reference and adopted part | Shared parts and axes | Materials to add or fix | Checks to keep |
|---|---|---|---|
| The wrist in bow ② and wave ②③ | Left and right shoulder → upper arm → forearm → wrist | The palm side-on, joined hands, the near and far side of the cuff, the hidden torso | Partway through turning, partway through parting the hands, the other arm not moving |
| The head in bow ③④⑤ | Neck → skull → face, bangs, side hair | The hair flow from the top of the head to the bangs, the inside of the collar, the hidden cheeks | The top of the head partway and at the deepest point, the chin and collar, the hair tips on the return |
| Smile, lowered eyes, closed eyes | Eyebrows, eye opening, smiling eyes, mouth corners, mouth opening | The lines as the eyes close, the teeth and inside of the mouth | Blink and speak at the same time while holding the expression |
| Things held in the hands | Follow the target hand or fingers | Filling the object itself and the back of the sleeve | Nothing left on the outfit when the object is hidden |

When the orientation and overlaps change a lot, consider [a structure that makes the round trip with the same parts](pose-parts.md). Go in the order [splitting into parts](layers.md) → [measuring and building](builder.md) → [moving references to the rig](pose-to-rig.md). Reuse existing axes where they can express it.

## 5. Putting time on the poses and previewing

1. Stills cannot settle the speed. Decide the times from the lines, the reference video, and the wind-up and recoil. For example, for a 2.2-second wave: ① 0 s, ② 0.40 s, ③ 0.60 s, ④ 0.90 s, ⑤ 1.20 s, a turn close to ④ at 1.50 s, partway down at 1.80 s, ⑥ 2.10 s, idle 2.20 s. Add the in-between shapes you need, and reuse the same frames too.
2. Match the adopted parts on the real model, and write only that model's IDs and actual values in [the key poses](motion.md). Use `smooth` for pass-through points, and the same value twice for holds. Do not use the reference's angles or coordinates as parameter values as they are.
3. Confirm with [SDK measurements](sdk.md) and [comparing references and previews](compare-grid.md). If the arm picture still switches completely within one frame interval after retiming, interpolation cannot fix it: add an in-between hand shape and the sleeve overlap to the rig, and measure again after re-exporting.
4. Do [the checks at the actual display size and normal speed](quality.md). Even when the references are good, finger jumps, hair getting caught, and clashes between expression and speech can happen only during playback. Judge by rendering from the final ZIP.
