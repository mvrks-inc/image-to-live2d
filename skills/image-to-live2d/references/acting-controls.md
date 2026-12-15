# Deciding the pivots and gestures of the head, body and both arms

Measure the `body` of the [example settings](builder.md) on the original picture. The origin is the top left before cropping. Right is positive x, down is positive y, and the unit is px. For left and right, the character's own left is `L` and right is `R`. Keep the left-right differences of the pose. If you change the canvas margins, move the crops, pivots and targets into the same coordinate system.

## Body references and measuring points

| `body` item | How to measure and what it is for |
|---|---|
| `head` | `[center x, center y, width, height]`. From the top of the head to the chin, excluding hats and long hair. Measure the width and height along the axis of the face. |
| `tilt` | The angle the original is already tilted at. Upright is 0°, clockwise is positive. |
| `shoulder`, `waist` | The midpoint of the two shoulder joints and the center of the waist, each as `[x,y]`. Put the waist below the shoulders. |
| `trunk` | The trunk layer that still carries the waist, hem and thighs after the arms are removed. The default is `Body`. |
| `hem`, `floor` | The center of the hem's sway and the y value of the ground line. Put them below the waist. If the feet are drawn, `cropped:false` holds down the sideways movement on the ground side. For an original cut off partway, keep the default `cropped:true` and check the bottom edge of the screen. |
| `markers` | `waist`, `hem` and `thigh`, each as `[x,y]`. Choose places near the waistband, hemline and thighs where the trunk has drawing. Apart from the pivots and heights above, these name points to track after rendering. |

The head uses `ParamAngleX/Y/Z` (each ±30; positive is facing right, facing up and clockwise). On a full-body build with a measured neck, `body.torso_projection` defaults to true. `ParamBodyAngleX` (±10) turns the front of the chest between the shoulder pivots. Positive turns toward screen right. Shoulder spacing narrows and the chest centre moves relative to the shoulders. `ParamLean` transfers weight sideways, `ParamTurn` changes the shoulder slope, and `ParamShrug`, `ParamBodyLift` and `ParamBreath` control shoulder lift, rise and breathing. If reusing a track that relies on `ParamBodyAngleX` for lateral travel, set `body.torso_projection` to false when building the rig. The sideways and up-down movement of the hips is `ParamHip` and `ParamHipY`, and the delayed hem is `ParamSkirtLag`. Body axes with no range given above are ±1, and the neutral value of all of these is 0. For blinking, gaze, lip sync and expressions, see [Face settings](face-controls.md).

## Staging a gesture

The eyes find the target, the head follows, and the shoulders settle last. For a diagonal point, let the eyes return to the viewer while the finger stays raised. A presenter can turn back to the audience while leaving the palm up. For a nod or a fist pump, give the accent to the vertical movement. Watch the return to idle as carefully as the peak.

With nine measured views the generated yaw and pitch adapt to the face. At the cardinal views the default allowances for eye midpoint travel relative to the collar are one quarter and one eighth of the front eye spacing, respectively. Each axis uses one scale for the entire curve. Subtle turns retain their original strength. Explicit `body.focus` head keys keep the artist's values within the rig's range.

## How far the torso sways

For a full-body rig, the builder estimates the shoulder midpoint's horizontal travel from the turn and lean curves. Breathing and twisting can also move the midpoint slightly on an asymmetric drawing. It uses the measured head size and both shoulder pivots to fit the motion to the drawing. The defaults below are fractions of the distance between the two shoulder pivots at rest. A smaller movement keeps its original extent.

| Lead movement | Default travel guide |
|---|---|
| Listening and speaking | `L` 2.4%, `S` 3.2% |
| Face and head | `nod` 2%, `shake_head` and `think` 3%, `head_tilt` 3.5% |
| Hand or shoulder | `wave` 3.5%, `love`, `thumbs_up` and `shrug` 4% |
| Whole-body accent | `present`, `point` and `fist_pump` 5%, `emphasize` 6%, `excited` 7.5% |

For a deliberate larger shift, set `body.sway` by motion name. Use a fraction greater than 0 and at most 1, or `"full"` for the original sideways motion. For example, this limits the speaking loop to 3% and gives the wave its full sideways movement.

```json
{"body":{"sway":{"S":0.03,"wave":"full"}}}
```

For a sampled head performance, `rigpack.follow.tracking(body, samples, fps=30)` returns a list of parameter dictionaries. Use the body from the matching built project and one dictionary of absolute parameter values per frame. It estimates missing body controls using a delayed rotation, weight shift and arm response. Explicit values take priority. An arm with authored joint cues keeps its own motion. Supply the returned controls to the player along with the face input. The default travel guide for `tracking` is 10.5% of shoulder width. The exported gestures already contain body curves.

Check a turn in isolation and then with a weight shift. Track the midpoint of the shoulders and a central garment landmark relative to it. Inspect the side seams, collar and waist at reversals. In a projected yaw, the landmark should cross the shoulder midpoint while the feet stay planted. Compare the movement with the torso held still and the same head track.

### Depth and weight transfer

Start with a measured torso and set `body.torso_projection` to true. The following options default to false. Compare shape and timing on the same head performance.

- For depth, use [a rounded portrait](portrait.md#turning-the-hair-with-the-face) and `body.ribcage`. Yaw narrows the shoulder span and changes the visible breadth of the sleeve caps. The chest center projects in front of the shoulder line. The hand solver follows the same moving sockets.
- For timing, use `body.weight_shift`. A damped turn transfers attention through the chest and pelvis to loose arms and garments. Short changes of gaze move the pelvis less than sustained looks. This affects generated motion curves and `tracking`. A runtime sending only head angles must also supply the body and arm curves to reproduce that response.
- For a standing pose on two planted feet, use `body.stance` with `cropped` false and a measured `body.floor` below the waist. The loaded knee stays near its ankle, the free knee follows the pelvis and the separated garment responds at the hem. Check the overlap at the top of each thigh at both extremes of cloth travel.

Render the base, depth alone, transfer alone and both together. Preserve the timing and expression of the head. Compare the shoulder span, the chest landmark relative to the shoulder midpoint and the heel positions across the whole turn. Inspect the collar in a quick shake as well as a held turn. A large change in landmark travel alone does not establish a convincing turn.

The waist follows the chest closely in the loops. During gestures it can lead or trail the shoulders. Vertical compensation follows the moving waist while preserving breathing and shoulder tilt, including with `"full"`. The builder then solves fingertip targets from the adjusted shoulder positions. Check the [rendered motion](performance-check.md) for reach and torso stretch, especially with custom targets or a tilted original.

### Resting arms and long sleeves

Set `body.articulated_arms` to true with `body.torso_projection`, `body.ribcage` and `body.weight_shift` all true. In generated motions and `tracking`, a free arm follows the moving shoulder. The elbow and wrist settle in sequence. In `tracking`, supplying any arm, elbow, wrist or depth sample disables automatic motion for that arm throughout the clip.

With articulated arms, measure a [free panel](neck-and-sleeve.md#the-inside-of-the-elbow-and-patterned-cloth) from the elbow to the hanging edge. Give this positive distance in pixels as `body.arms.L.drape.length` or `body.arms.R.drape.length`. It defaults to twice the forearm length. Sleeves with `seam: true`, `raised` or `profile` use their own controls. Reverse the turn and check that the cloth trails the elbow while the cuff stays with the hand.

### Waistbands and hems

For a stiff belt or sash, set `body.waistband` to `[top, bottom]`, the two seam y coordinates in increasing order below the shoulders. Check that the pattern keeps its width as the pelvis shifts and the chest turns above it. Inspect both shoulder seams at the extremes.

For a separate lower garment, set `body.stance` to true and `body.cropped` to false. In `body.sections.Dress` (or another separate section), give a numeric `swing` and optional `lag` and `pivot` alongside `garment`. The pivot defaults to the waist. Use source y coordinates with `body.waist[1] ≤ pivot < body.hem ≤ body.floor`.

Set `garment.edges` to `[left, right]` in hem x coordinates. For a slit, add `garment.opening` with the two inner x coordinates in ascending order, strictly inside the edges. Check the upper seam, the leg overlap at the slit and clearance above the floor as the corners swing and settle.

## Both arms and the fingers

Put the following in each of `body.arms.L` and `body.arms.R`. Follow [Splitting the whole body](whole-body.md) for how the materials overlap and how to make long sleeves.

- `shoulder` is the center of rotation of the upper arm, `elbow` the point where the elbow bends, `wrist` the border between the hand and the cuff, and `tip` the fingertip aimed at the target. Each is `[x,y]`. Estimate the bone position from the outline of the sleeve, and measure the line along which the arm actually bends.
- In `fingers`, give `Index` for both sides, plus the `root`, `tip` and `radius` of each visible finger. To point with the index finger, make the arm's `tip` the same as `fingers.Index.tip`. For each finger's `ParamCurl` and `ParamFan`, see [Bending and spreading the fingers](digits.md).
- `ParamArmL`, `ParamElbowL`, `ParamWristL` and the right-side ones with the same names ending in R are relative angles from the original, clockwise positive. The rotations of the upper arm, elbow and wrist add up in the direction of the hand. In `actions`, `depth` is a fraction of the entire arm length. For example, −0.08 gives 92% of the original. The exported `ParamDepthL/R` uses percentage points (−8 in this example). Check `ranges.json` when editing a motion directly. A range of ±0.12 means that rig uses fractions. Where available, `ParamForeshortenL/R` shortens only the projected forearm, in percent. The palm follows the wrist at its original size.
- In `limits`, put `[lower, upper]` for each of `arm`, `elbow` and `wrist`. Each range is within ±160° around 0. For a new whole-body model, the defaults of axes left out on both sides are ±80°, ±150° and ±60° in that order. Limits you give are used as they are. To widen the range of an existing model, check the [back of the arm](whole-body.md) on both sides, adjust each axis on a copy of the measured source and rebuild. The range of motion is baked into the model and cannot be widened afterward, so measure the range in which the picture does not break when pointing left, right and diagonally up.
- Joint tracking uses the rotation pivots. Only when a center falls outside the mesh, name a nearby measuring point in that arm's `markers`. Away from the pivot, rotation alone changes the apparent length. Example: `"markers":{"elbow":[689,587]}`. Track the shoulder on the shoulder, the elbow on the sleeve, and the wrist and fingertip on the surface of the hand. Moving the fingertip also affects the target error. Add any other measuring point at the top level of the settings, like `"markers":{"hairTip":["Back",295,730]}`.

## The wave and per-gesture settings

`body.wave_side` chooses the waving hand. The default is `L`. The elbow starts to bend, then the upper arm opens to bring the wrist above the shoulder, the fingertips go back and forth beside the face, and the arm returns to its place. The waving arm's `raise_angle` is the direction of the upper arm when raised. Horizontal outward from the body is 0°, downward is positive, and the default is 38°. Adjust it by the lengths of the upper arm and forearm and the room between the face and the screen edge. `gain` adjusts the normal arm swing; the height of the raised hand is decided by `raise_angle` and the joint ranges.

In the top-level `actions`, add settings per gesture name and side. Frame numbers start at 0 at the start of each gesture, at 30 fps. Here is an example that makes the left hand point lightly in the quick point (`emphasize`).

```json
{"actions":{"emphasize":{"L":{
  "shapes":[{"frame":9,"name":"relax"},{"frame":26,"name":"point","amount":0.6},{"frame":43,"name":"relax"}],
  "angles":[{"frame":26,"arm":-4,"elbow":-8,"wrist":3,"depth":-0.02}]
}}}}
```

- `shapes` places hand shapes and their strength on frames inside the gesture. `angles` overrides the given axes on that frame.
- `targets` gives original-picture coordinates in the form `[{"frame":22,"goal":[x,y]}]`. Do not stack them on the same frame of the same arm. It takes the hand shape into account, [solves the joints from the fingertip position](target.md) and also corrects the angles before and after. When it overlaps an angle setting, the angles change so that the target is reached.
- For the main arm's `wave`, leaving out targets generates them automatically at F22, 30, 38, 46 and 53. Your own targets replace that list. Design the turnarounds and the return too, and compare the computed values in `build/goals.json` with the [measured values](performance-check.md) in `review/movement.json`.
