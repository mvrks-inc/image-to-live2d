# Checking whole-body gestures with preview coordinates

Run the following in `scripts`. Put in the preview directory the measurement data obtained by playing the model to be distributed.

```sh
"$PY" "$SKILL/scripts/check_motion.py" REVIEW_DIR --out REVIEW_DIR/performance.json
```

Exit code 0 means within the standards, 1 needs checking, and 2 means missing or malformed input. `clips[].issues` in the report gives the part and the frame number within the gesture. A `stopped` frame is the moment the reference shoulder moved most. Each clip starts at frame 0. For frame numbers in the whole preview, add the `start_frame` column of `timeline.tsv`.

## Measuring points and targets

- It reads `tracks/001.csv` and so on, matching each `clip` entry in `timeline.tsv`. Each CSV is the standard output of `render_motion.py --point`. Point numbers start at 1 and frames at 0, and every frame needs every point. Missing or duplicate points are check errors.
- `markers.json` records the video's side length `size`, the original's `canvas` as width then height, and `points` in the order of the CSV's point numbers. The 11 points below are required. Keep left and right the same as the rig and the targets. Measure the shoulders, elbows and wrists at the center of the joint, the fingertips on the finger that actually points, the waist at the center of the waistline, the hem at its center, and the thigh at the top of the leg. You may add hair, the top of the head and so on.
- The keys of `goals.json` are the preview's Type. Targets are px with the origin at the top left of the original, right and down positive. The long side is fitted to the video's side and centered, and the conversion includes the vertical and horizontal margins. Only the given frames are checked. Without the file, there are 0 targets. Types not in the preview appear in `unused_goal_types`. When you set targets, check that `targets_checked` matches the planned number.

Example `markers.json`

```json
{"size":960,"canvas":[1080,1080],"points":["shoulderL","elbowL","wristL","tipL","shoulderR","elbowR","wristR","tipR","waist","hem","thigh"]}
```

Example `goals.json`

```json
{"wave":[{"side":"L","frame":24,"goal":[865,225]}]}
```

## Conditions that need checking

S is the video's side length. Displacement is the maximum straight-line distance from the position in the first frame to each frame. Judgments are per gesture. The right column shows an example with S at 960 px.

| Check | Condition | Guide at 960 px |
|---|---|---|
| Stretching of the upper arm or forearm | The shoulder–elbow or elbow–wrist length changes from the first frame by more than 12% and more than 0.4% of S | Over 21.6 px for a length of 180 px |
| Wrist stopped | The same side's shoulder moves 1.5% of S or more, and the wrist moves less than the larger of 0.2% of S and 10% of the shoulder's movement | Under 3 px for the wrist with the shoulder at 30 px |
| Waist or hem stopped | The more-moving shoulder moves 1.5% of S or more, and each point moves less than the larger of 0.2% of S and 6% of the shoulder's movement | Under 1.92 px each with the shoulder at 30 px |
| Thigh stopped | The more-moving shoulder moves 1.5% of S or more, and the thigh moves less than the larger of 0.1% of S and 6% of the shoulder's movement | Under 1.8 px with the shoulder at 30 px |
| Fingertip off target | The distance to the target at the given frame is more than 1% of S | Over 9.6 px |

For small gestures where the shoulder moves less than 14.4 px, the stopped checks of a 960 px video do not apply. The arm stretching, the explicit targets and the wave are checked regardless of shoulder movement. Extra points you add also get their maximum displacement and frame recorded. For legs that keep contact with the ground, hands that support objects, or intended perspective, compare the results with the preview.

## Checking `wave`, waving beside the face

Only when `Type` is `wave`, it scores the arm on the side given in `goals.json`. When both sides are given or there are no targets, the wave passes if either arm meets all of the following. The fingertip target error is checked separately at every given point.

| Item | Pass condition |
|---|---|
| Raised hand `wave_pose` | Frames where the wrist is above both the shoulder and the elbow and the elbow is bent 60° or more from fully straight add up to 0.30 seconds or more — 9 frames or more at 30 fps. The playback speed is `fps` in `index.json`, or 30 fps if left out |
| Turnaround `wave_turn` | Within a continuous raised section, the horizontal coordinate of the fingertip has at least 1 peak or valley. Before and after the peak or valley it moves at least the larger of 2% of S and 12% of the initial forearm length. If the raised time is too short, `wave_pose` is reported first |
| Display range `wave_bounds` | Over the whole gesture, the fingertip goes beyond each of the top, bottom, left and right edges of the screen by no more than 2% of S |
| Return to neutral `wave_return` | In the last frame, the elbow, wrist and fingertip are all within 3% of S of their first positions |

`clips[].wave` records the scored side `side`, the number of raised frames `raised_frames` and all their frame numbers `raised_indices`, the maximum bend angle `max_bend_deg`, and the highest wrist position relative to the shoulder `max_wrist_above_shoulder_px`. If the highest position is negative, the wrist did not reach the shoulder. In `turns`, `frame` is the position of the peak or valley, and `confirmed` the frame where it had traveled the needed distance in the opposite direction. Check the overflow out of the frame and the return of each part with `max_overflow_px` and `end_delta_px`.

The numeric checks do not track the outline of the face. Check in the footage before and after the turnaround that the raised hand shows beside the face and does not hide the eyes or mouth.

If the arm is already deformed in the first frame, that deformation itself cannot be measured. The maximum displacement during the gesture alone does not tell pauses, phase offsets or how natural it looks. Tracking points on the mesh move even when hidden by other parts, so also check, before and after the frames in question, that the fingertip is visible and the border between the sleeve and the arm does not break.

## Extra checks in whole-body production

`scripts/produce.py` measures the nod, head tilt, head shake, quick point (`emphasize`) and peace sign (`excited`) individually, even when there is no previous comparison record. The acting is judged per gesture name, independent of the order of the previews or absolute seconds.

- The torso stretch rate is the difference between the maximum and minimum distance from the midpoint of the shoulders to the waist, divided by the first distance. It must be 4% or less, and no more than 1.5 points worse than the comparison source. Whether the waist follows is checked by displacements of the shoulders and waist in the same direction lasting 5 frames. It also checks that the shoulder line does not stay fixed in the head tilt.
- The quick point and the peace sign hold, for 5 frames on the same arm, a wrist displacement relative to the shoulder of 10% or more of the arm length and elbow angle changes of 25° and 45° or more respectively. 60% of the previous sustained elbow movement is also used as a lower limit. Momentary spikes and achieving it with left and right separately are excluded.
- For the fingertips, it takes opaque pixels near the given points on the original and tracks only the hand being shown. In each frame it checks that all fingers of one hand shape per side are shown, and that the fingertip margin is 0.4% or more of the preview's side length. Zoom in to check changes of hand shape, holes in the outline, and fingers mixed up with the background separately.
- `contract.json` keeps the measured values in `performance` and `visibility`, the order, places of use and features of hand shapes in `features`, and the hashes of the input and previews in `sha256`.
- These thresholds are tuned to the skill's own gestures. They do not guarantee natural acting.

## Collar following and fold deformation

See [the checks based on the shoulders and elbows](neck-and-sleeve.md). The numbers are saved in the joints of contract.json. Changes of the axes alone cannot judge double display of patterns or breaks at the chin, so look at the same sections by eye.
