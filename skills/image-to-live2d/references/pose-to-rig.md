# Making the reference poses on the real model

Use this when making a big gesture, or when an existing gesture looks unnatural. **Reproduce the still pose of the key moment before deciding the gesture's length.** If there is an existing gesture, fix the parameters at the same time and keep the picture from before the change.

## 1. Read what changed, and how, in the references

When the visible surfaces themselves change a lot, such as from front to looking down, [sort out the shared surfaces and the missing ones](pose-parts.md) before using the alignment below.

- From [the gesture-specific references](pose-sheets.md), choose neutral, the middle where the shape changes, and the key moment. When the needed surfaces cannot be read, attach the original and the adopted frames and have just that pose drawn large. Check the actual marks, left and right, the number of fingers and the face proportions against the original.
- In both the references and the real model, choose **a reference that does not move**. For a standing upper body, the pelvis center and the hip width. Align the reference points, and match the scale by the reference width. For a wave, align on the torso, then look at the arm. Aligning on the part whose change you are examining makes the motion disappear.
- With screen right as +x and down as +y, pick the joints, the borders of surfaces and the contact points in the reference's neutral and key moment. Tell the highest point on an outline apart from points in the drawing such as the hair part. For points that hide, record "behind which outline it disappears".
- If the art style or head-to-body ratio differs, use **the difference from neutral**. In each frame, `q = (landmark − reference point) / reference width`. A first guess at the real model's target position is `the real model's neutral landmark + the real model's reference width × (q at the reference's key moment − q at the reference's neutral)`. Do not use frames where the reference moved or the framing changed; adopt only the shapes and the front-back order. When looking inside the head, also compare in head-width units with the head tilts aligned.

Work notes like the following are enough. For example, in a reference where the shoulder goes down 30 and the wrist 40 in total, if the wrist already goes down 30 from the parent, add only the remaining 10 to the wrist. The numbers are illustrative.

| Part | Change decided from the reference | Trial with the parent applied | Where to fix next | Re-preview |
|---|---|---|---|---|
| Wrist | Down 40, touching the cuff | Down 30 | Turn the forearm, and match the edge of the sleeve too | Check the contact and the elbow partway too |

### Carrying the arm direction over from the references

To adopt the arm direction in `wave`, `emphasize` (the quick point) or `excited` (the peace sign), choose the hand shapes and display sections with `shapes`, and put the measurements in `actions.<gesture name>.L.guide` of the production input (`R` for the character's right arm). The example returns to the original path before and after the key moment. Frame numbers are 0-based at 30 fps.

```json
[
  {"frame": 12},
  {"frame": 25, "shoulder": [120,170], "elbow": [147,230], "wrist": [177,190], "tip": [185,150], "mix": 0.75},
  {"frame": 48}
]
```

- Measure the shoulder, elbow, wrist and index fingertip of each frame in the coordinates of the same picture. It finds the angle differences from the directions of the upper arm, forearm and the hand shape being shown, and corrects them keeping the original arm lengths and the timing of the gesture. The resolution and margins of the references may differ between frames.
- Adjust the amount of correction with `mix` (above 0 up to 1; 1 if left out), and connect smoothly to the frames before and after. The start and end are automatically zero correction. A `frame`-only entry also means zero correction at that position. Put several key moments inside the gesture in ascending order.
- If the same gesture of the same arm has `angles` or `targets`, keep the adopted input and try this as a separate version. If there are constraints on the fingertip position, use `targets`. Even if the direction matches, the hand may hide the face or the swing may disappear, so check the round trip and before and after switches in the preview.

Choosing `guide` for the wave computes the fingertip's turnaround positions from the arm direction. It differs slightly from the default fingertip targets, so look at the whole round trip, not only the measured frames. Matching tracking points is for confirming the transfer; judge separately whether it looks like the reference.

### Matching the face direction and gaze

If staging such as looking at the hand or bringing the gaze back first is needed, give it in `body.focus` per production gesture name. Example: `{"wave":{"look":[[12,0.2,0],[25,0,0]],"blink":[42]}}`. Axes left out keep the original acting. Tell the poses readable in the references apart from the timing decided for staging.

- `look` is [frame, gaze X, gaze Y], each ±1; `head` is [frame, left-right, up-down, tilt], ±20, ±12 and ±30. Positive is screen right, up and clockwise. Put them inside the gesture in time order, and return to neutral at both ends.
- `blink` is an array of blink start frames. One blink is 8 frames, with no overlaps. An empty array removes the gesture's blinks.

## 2. Align one step at a time, from big pivots to small ones

1. **Can the existing axes reach the end?** Return to neutral, then stop with the main axis alone, then combined with the needed axes. If it reaches, record the parameters. If not, add the keys or parts in the measured settings and rebuild ([builder](builder.md)). When sharing an axis with another gesture in use, save that gesture's pose too. If keys can be added in a range of the existing axis that other gestures do not use, try that first. Add an axis only when a separate input is needed.
2. **Make movement and rotation with the parent.** Place the fixed point, the center of rotation and the far end, in that order. Make the joint the same position on both sides. Then take the residuals of the landmarks again on the picture with the parent applied. If the parent rotates or scales, bring the target points back into the child's coordinates with the parent's inverse transform. Also check the actual order of deformation and the up-down direction of the coordinates.
3. **Make the direction of surfaces and the outline with the children.** Think about the depth of the turning surface, and decide the parts that come forward, the parts that hide at the back, and the surfaces that start to show. Put deformer control points on the outline, the inner lines and the borders with neighboring surfaces. Keep the outline on the fixed side, distribute the residuals over nearby control points, and connect between them smoothly. If the density of lines or the direction of triangles changes suddenly, review the pivots, the grid spacing and the split.
4. **Split places where one deformation contradicts itself.** If hair and eyebrows in the same place move in different directions, keeping the same deformer on both will not work. Make them separate surfaces under a shared parent, align the roots and move only one end. Fill in newly visible skin or the inside of sleeves from the original, and cover them with the borders matched. Avoid switching whole-body images with neutral or double exposure.
5. **Make the ends, then add the middle.** Go back and forth between the key moment and neutral, and look for sections that break only partway. Add shape keys at the arcs of joints, where the front and back flip, and before and after contacts. Keep speech and blinking movable separately. If single axes work but break when combined, correct the combined shape.

## 3. Judge by the picture actually exported

To track the same points, [the preview tool's `--point`](render.md) takes the position in each frame from the mesh ID and coordinates in the initial pose. For models with different initial poses or variant pictures, take the matching points again on that picture.

- Examine the same parts as the references on **the exported model**. [Render neutral and the key moment with the same camera](render.md), and check whether the width of surfaces, the outline and the overlaps changed in the intended direction. Even if individual distances match, if other lines stretch or surfaces that should hide remain, it falls short. Choose one noticeable difference, and repeat fixing the settings → rebuilding → comparing under the same conditions.
- Once the still pose holds up, make [the timing keys](motion.md). Reopen the final ZIP, and check what gesture it looks like at normal speed, what breaks frame by frame, and whether it returns with expressions and speech on top. Keep the adopted parts and remaining differences in [the comparison of references and previews](compare-grid.md). If it does not improve, stop amplifying the same axis, and state which is missing: the needed surfaces, the measurements or the references.
