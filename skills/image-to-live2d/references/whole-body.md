# Making both arms and the back surfaces, and showing the weight of long sleeves

Split the left and right arms from the trunk as in [the example settings](builder.md). In addition to the original's shoulders, elbows, wrists and fingertips, [measure](acting-controls.md) the waist, hem and thighs. First line up the pose with the hands lowered and the pose with a hand raised beside the face, and list the surfaces newly visible in the armpits, back hair, the inside of the sleeves and the palms.

## Splitting the shoulders, sleeves and hands per side

For a sleeve opening near the elbow, first read [Shoulder seams and open cuffs](neck-and-sleeve.md#shoulder-seams-and-open-cuffs). It needs two more surfaces and its own layer order. A shoulder seam alone works with the three standard surfaces.

1. In the top-level `cuts`, cut out the torso, arms included, as a part with the same name as `body.trunk`. The default name is `Body`. Keep the bangs and decorations hanging in front on separate surfaces.
2. In `body.arms.L.cuts` and `body.arms.R.cuts`, give closed paths for `hand`, `sleeve` and `shoulder`. Each path is one line in original coordinates. They are cut out of the trunk's picture in the order hand, forearm sleeve, and upper arm from the shoulder to the elbow. Zoom in and trace the outline of the fingers, the cuff line and the border between the shoulder and torso.
3. After cutting, the color of the remaining surface is extended inward from the border to make overlaps. The per-arm default is `"overlap":{"hand":5,"sleeve":10,"shoulder":9}`, given as 0 to 100 px on the original. If holes open when the wrist turns, increase the overlap and the underpaint. If the original hand's lines look doubled, remove the leftover lines and draw in the inside of the sleeve.
4. Order them from back to front in `order`. The default names are the three surfaces `ShoulderL`, `SleeveL`, `HandL`, and the same ending in R. To rename them, map them per arm like `"layers":{"shoulder":"UpperL","sleeve":"ForeL","hand":"PalmL"}`. Do not share layers between left and right, the hair or the face.

If there are full-size split materials, leave out each arm's `cuts` and register names and PNGs in `files`. If every layer is prepared, `--parts` can be used. The processing order is the top-level cuts, the replacements in `files`, then re-splitting the arms. If you redrew an arm after splitting, avoid overwriting it by re-splitting. `--parts` skips these cuts and replacements.

## Elbows

Place the pivot in the middle of the hinge. Paint the upper arm and forearm far enough past the cut to cover the joint at full bend. Keep the outside line and shade on the exposed surface. The layer in front should have a short tapering crease on the inside.

The builder measures both sides of each cut from the split PNGs and records the result in `body.arms.L.elbow_profile` and its right-side equivalent. The `ParamElbowL` and `ParamElbowR` keyforms round short cuts and retract the inside edge locally as the joint bends. The neutral pose, shoulder and wrist remain in place. This uses existing pixels. A missing painted outline still needs drawing.

Use `"elbow_flex": false` on an arm for a rigid hinge or a separately drawn bend. Each arm bends its elbow one way: a hanging sleeve (`drape`) and an [open cuff](neck-and-sleeve.md#shoulder-seams-and-open-cuffs) (`armhole.cuff`) use their own controls and are not rounded. If the pivot or the silhouettes cannot be measured reliably, the arm retains its simple rotation. Look at the existing preview at onset, mid-bend, full bend and the return. If a notch, doubled line or cuff distortion remains, check the pivot and overlap before changing the gesture.

## The back side when an arm is raised

- With the hands and sleeves hidden, check that no cuts or original lines remain on the torso, armpits, waist or hair. For large gaps, make [full-size filled materials](layers.md). For arms with a complete back surface prepared, set `"backing":false` so that clothes and back hair are not pulled along with the hand.
- For new whole-body production, both arms are `backing:false`. Settings given explicitly in existing models are carried over. `backing:true` makes the underpaint near the arm follow the joints. It does not fill gaps in the image. To give its area of influence, put the inner edge of the arm as **[y,x]** in ascending y, like `"inner_edge":[[382,618],[580,641],[774,710]]`. `blend` is the width that softens the border, and `backing_bleed` the width it spreads toward the underpaint, both in original px. By default the area is found from the distances between joints.
- With [checking the split materials](full-rig.md), examine the backs of the left and right upper arms and cuffs, and fill in what shows when the joints move. If raising an arm stretches the hair or outfit, review the split and the underpaint. If one side's original cannot be prepared, keep the existing model, and say which surfaces need painting.
- For a sleeve ending at the wrist, the default `cuff_follow:true` makes only the cloth near the wrist follow its turn. If the sleeve and hand patterns are pulled in different directions, fix the pivots and overlaps. Set it to `false` for an independent cuff. An open elbow cuff uses `false` automatically.
- Prepare [the drawing of each hand shape](full-rig.md), and track the fingertips in each variant as well as the normal hand.

## Pointing the hanging cloth of long sleeves downward

Separate the sleeve that fits the forearm from the cloth hanging from the elbow, and keep the cuff on the forearm. Use [the measurement example of the chin and collar, and the elbow to a hanging sleeve](neck-and-sleeve.md). Keep the trunk's parent on the shoulder side, and the neck connects the chin and the collar.

- The base order of patterned cloth is lining, outer cloth, upper arm, forearm, hand. ParamCrease gathers the cloth at the elbow from both sides, and ParamDrape delays the hem. ParamGather changes the width of the patterned cloth, and ParamFold folds in the lining. The pattern (and any fringe) stays on the same outer cloth from start to finish.
- For both arms, match the elbow position of the spread material to the original's elbow. Using material already moved to the raised position applies the deformation twice.
- Zoom in on the start of the raise in `wave`, each frame where the hand turns beside the face, and the lowering. If you find gaps at the elbow, double lines on the sleeve, a hem that jumps up with the forearm, or back hair sticking to the hand, fix the underpaint and pivots at the first frame that breaks. Finally [preview all gestures again](produce.md), and keep the numeric results and your findings on the drawing and acting separate.
