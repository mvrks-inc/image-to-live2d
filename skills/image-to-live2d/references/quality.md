# Isolating unnatural motion after the drawing is checked

Open [the original, the real model's default and the first frame of the video](first-frame.md) first. If it breaks in the shared pose, go back there. Before going on to key moments and interpolation, find under which condition it first breaks.

## How well the original suits the gestures

Choose the hardest pose from [the per-gesture references](pose-sheets.md). Line up [the grid and the preview](compare-grid.md), and compare the parts to reproduce. Keep the acting at normal speed, the connections frame by frame, and the findings of the technical checks separate, and state the checks you did not do.

1. **What is drawn from the start.** Record the head tilt, the foot carrying the weight, a raised hand, the direction of the fingers and how props are held. If the original is waving, prepare both "the pose that reproduces the original" and "a listening idle pose". If you removed the background or retouched, overlay the eyes and nose, the outline, the marks on the outfit and the fingers with the original image and look again.
2. **How far to move.** Draw the farthest pose, and the pose just before it where the front-back order swaps. If the needed backs, hand directions or neck length are missing, draw them in here. For a bow, use [the dedicated steps](bow.md). Do not apply another work's coordinates, angles or ranges of motion as they are.
3. **What should move.** Make a note like the table below for each gesture. Separate movement from the parent from local deformation. Left and right in the example are as seen by the character. Even if the hand and hair are at the same screen position, keep their parents separate.

| Fix one input | Mainly moves | Follows or touches | Should stay still |
|---|---|---|---|
| Left arm raise | From the shoulder to the left hand | Left sleeve, objects held in the hand | Head, back hair, the other sleeve |
| Wrist turn | Palm, thumb and other fingers | The connection to the cuff | The elbow pivot, shoulder, face |
| Hair sway | Hair tips, ornaments | Gradually stronger from the roots | Skin, eyebrows, arms, belt |
| Mouth open/close | Lips, mouth cavity, the jaw if needed | The range where the teeth and tongue show | Eyebrows, eyes, hair, neck |

Try each input with [the single-axis check](axes.md), or with `render_motion.py --set ID=VALUE` ([previews](render.md)). Set the other axes to their defaults, and go back and forth minimum, middle, default, middle, maximum. Narrow down the target from the differences at the tool's end points, and check the middle and the actual rendering by eye. Do not use the amount alone as the pass criterion.

## Where to go back when you find something unnatural

| Condition that reproduces it | Isolation and fix |
|---|---|
| Unnatural even with the key moment held still | Make the same pose by hand with `render_motion.py --set`. If the shape cannot be made, add variants or deformation. If it can, check the actual axis's sign, amplitude, fade and composition order. |
| The stills are good but the switch jumps | Compare [the SDK's change times](sdk.md) with the start position of the preview. Output at least 3 frames before and after, both going up and going down. Align the position and outline, then fix the in-between shapes, masks and front-back order. If a long crossfade doubles the fingers, make the in-between picture. |
| Swinging only the arm changes the hair or torso too | Check whether a shared whole-body deformer is also deforming other parts through overlapping coordinates. Branch the head and the left and right shoulders off a shared trunk, and limit local deformation to the target branch. After measuring again, add the intended following. |
| Each axis is right but they break when combined | Put back expression, speech, blinking and physics one at a time to find the condition. Different IDs can act on the same vertices. Make keys for the combination of poses, and fix the amount of influence and the override order. |
| The shape is good but it stutters partway | Look at the slopes of the curves and the number of holds. Check that the speed is not zero at pass-through points. Play at the actual fps, then adjust the fades. |
| It moves in the SDK but changes in another player | Check how that player handles the distinction between expressions and one-shots, multiple candidates with the same tag, conflicts during speech, interruption by the next gesture, and the return to idle. |

### Common breakage and fixes

- **Hands and sleeves.** If the outline of the fingers swaps in a single frame while the hand goes up, the arm picture is switched; if a round elbow then appears over the sleeve, the draw order of the whole forearm changed. Compare the wrist, the base of the thumb and the fingertips, and make the variant that turns from the side of the hand to the palm. Split the cuff into the cloth at the back and the edge in front, and adjust the area that hides the elbow. Check the two problems separately.
- **Ornaments on the hands.** Fit a ring to its finger and a bracelet to the wrist side of the forearm. Check the number, position and the order of hiding behind the sleeve in the palm, side and back variants. If an ornament is drawn on both the torso and the sleeve, split it off first and fill in the hidden outfit; re-parenting alone leaves a copy behind.
- **Closed eyes.** An open eye that narrows may turn into a different thick line in just the next frame. Match the inner and outer corners of both eyes, the tangent of the lashes and the line width. Check what remains of the white and iris at the intermediate keys as the eyes close. With a smile on top, the coefficient that curves the eyelid can become almost zero. Decide the target line when the eyes are closed, and change how the smiling eyes take effect according to the opening.
- **False detections.** Flipped triangles in a hand may all turn out to be in the transparent margin of the texture. Compare the detected UV range with the PNG's alpha, the masks and the actual outline. Do not remake a normal hand just to clear a warning.

## Combinations to try on the final version

With [the preview command](render.md), `--expression` holds an expression, and `--then` compares the previous gesture ending with moving to the next one partway. When showing candidates to another agent (not the user), keep the framing and speed the same. Hide the gesture names and which one you plan to adopt, ask first what it looks like, then compare with the references.

- **Both at the front and at the key moment**, try normal, the smile and the most different expression. For each expression, close, half-open and fully open the mouth, and check that the mouth corners do not vanish and the teeth do not leak. For each expression, open, half-close and fully close the eyes, and check for leftover iris and flipped closed lines. Give priority to the expressions actually used.
- **In continuous playback**, try speaking idle → wave → put the hand away → another gesture → return → listening idle. Play each idle twice, and make runs where gestures play to the end and runs where they move on to the next partway. Tell test input for lip sync apart from checks with real audio. Turn on physics and check the hair tips and props again.
- **At the actual display size at normal speed**, then **frame by frame at full size**. With the expression and gesture names hidden, can you tell smile from gentle, nod from bow, and head shake from head tilt? If it is hard to tell, decide which difference — gaze, eyebrows, mouth corners, shoulders or timing — conveys it, and adjust before adding similar tags.
- For a fix request, fix the reproduced problem and repeat the same tests from a new ZIP. For a diagnosis request, return the facts confirmed in the footage, the guesses from the editing data and the proposed fixes separately. Keep a record of the version, framing, playback conditions, seconds or frames, symptoms, changes, recheck results and what was not checked. Attach [a comparison HTML](review.md) as needed.
