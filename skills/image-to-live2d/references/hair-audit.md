# Checking the front-back order and time lag of the hair

## Deciding the surfaces from the original and the references

1. Plan the visible overlaps from the original and the turn references. For long layered hair, start with separate back masses on either side, a center fringe and temple locks, side locks, curls crossing the back masses and loose tips. Keep only groups that exist in the drawing. Give locks that reveal different surfaces their own [child layers](layers.md#cutting-within-a-layer). Several sway points on one surface still share the same overlap.
2. With the actual layer names used in `order` as keys, set each one in `hair_roles` at the top level of the project to one of `bangs`, `side` (side hair), `wisp` (stray strands), `rear` (back hair), `accessory` (hair ornaments) or `other` (other hair). Separate hair from ornaments. Even if one layer has several physics groups, only one surface can be shown on its own. Record why it is one picture, and the source image of each branch and how its back was filled.
3. [Turn the roots with the head](portrait.md#turning-the-hair-with-the-face) before tuning the tips. In the same turn views, follow the opening over each eye, the join with the back hair and the nape. Extend the strands and shading behind each overlap through the area exposed by the turn. For hair tips that go behind the face during a head shake, measure the horizontal movement rate in `body.yaw_layers`. Negative values can be used if they move opposite to the turn. The range is −1 to 1. For layers linked to the outline and particular motions, see [measuring the angles](portrait.md). If the root and the tip react differently, fill in under the seam and make the pictures independent.
4. Register the basic `root`, `tip`, `radius`, `range`, `period` and `pins` for each strand in `hair`. Choose hair tips at points with drawing. Adjust the following only for the strands that need it. Do not force strands with different roles to the same period or direction. Do not force strands that physically sway together apart.

| Setting | Use |
|---|---|
| `attach_to` | For a wisp rooted in a moving lock, name the previously rigged layer on its first hair entry. It inherits that layer’s motion and head turn. Attachments farther along the parent also receive its live swing as input. Leave the child out of `yaw_layers`. Size the local sway to the free end. |
| `head_weight` | The share of horizontal input taken from the head and the body. 0 is the body only, 100 the head only, default 55. Applied to both physics and the paths made beforehand. |
| `sway_axis` | The sway direction for positive input, as [dx,dy] on the image. The length is normalized. Usually perpendicular to the strand. Measure the direction again only for curls that open and close or strands that float up. |
| `damping` | Controls how quickly the live pendulums and baked curves settle. Default 1, range 0.35 to 2. A lower value allows more rebound. Set the timing separately with `period`. |

If the strands in front and behind all sway at once when the head shakes, you can try `"hair_inertia":"root"` at the top level of the production input. The nine measured views give each strand's horizontal root travel relative to the eyes. This scales the head-turn input for live physics and baked motions. Farther along a parent lock, the child increasingly inherits the parent's root travel. It uses the forehead turn at the root for layers in `body.portrait.hairline` and their attached wisps, and the numeric `body.yaw_layers` or `body.portrait.tracks` for other layers. Layers whose roots cannot be determined, and the default `"head"`, use the head input as it is. If even the hair tips stop moving, check the roots and the range of motion again.

The two live axes represent shaft angle and tip bend relative to the shaft. A head turn drives lateral lag. Looking up and down also moves oblique strands, and head tilt changes the direction of gravity relative to the head. Increase `gain` for a stronger response within the existing mesh range. Change `range` only after checking the newly exposed areas near the cheeks, collar and clothing.

When splitting again, keep the strands' gesture names and attach the axes again to the new child pictures. If surfaces that were separate last time are merged into one, or earlier axes, layers or ranges of motion are lost, the comparison stops it. On screen, check that the split strands do not also remain in the original picture.

## Stronger follow-through

For more movement after a turn, set `follow_through` on individual entries in `hair`. It accepts a number from 0 to 1. Omit the key or use 0 for the standard response. Use a nonzero value only when the user asks for stronger sway. This setting affects exported physics and baked motions. Rebuild from the project after changing it.

For example, give the two ends of a bow separate entries and attach both to the lock that carries the knot. Put the root at the knot, pin any fabric held in place and measure each free end separately. Try `"follow_through": 0.5` on the long end and `0.3` on the short one. For a request about the whole hairstyle, start low on the fringe and increase the loose tips first. An attached strand also inherits the movement of its parent.

The setting increases the response to turns, reduces damping and gives the tip more time to catch up with the shaft. The existing `range` still limits local travel. Compare the same head turn with the setting on and off. Watch the reversal and the return to rest in both live tracking and motion playback. Reduce the amount if the tip stays against a limit, hides the eyes or pulls away from the attachment. Check the top edge during lifts and the fingertips when a hand passes in front of a loose accessory.

## Turning a side ornament

If a bow stretches with the temple or looks flat on a turn, give its mount an independent curved path. On a head with nine measured views, add an optional list to `body.portrait.ornaments`. Both sides of the head use the same settings. Each entry covers the layers that share one mount.

```json
{
  "ornaments": [
    {"layers": ["Bow", "Tail"], "anchor": [646, 342], "depth": 92, "span": 130, "underpainted": true}
  ]
}
```

Measure the anchor at the fastening and the span across the ornament on the front drawing. Depth is its distance toward the camera from the head's horizontal rotation axis. Use canvas pixels for all three measurements. A larger depth carries the anchor farther across the picture. Keep the anchor on the hairline through both turns. Each listed layer needs a strand in `hair` and the `accessory` role in `hair_roles`. The projected mount supplies its position during a turn. An existing `attach_to` still contributes to inertia. The inner and outer folds foreshorten separately while the hanging ends retain their own sway.

Use this projection for a separate ornament over a continuous drawing. Inspect the hair with the ornament hidden first. Set `underpainted` to true only after checking that continuous, finished artwork covers the area exposed during the turn. The builder relies on this declaration and keeps the existing mount when it is missing or false. If removing the ornament reveals a hole, keep both layers on the same surface or finish the underlying hair before separating them. A bow tied to a braid tip should inherit the braid. The builder warns and retains the original mount for the entire group if a layer already shares a hairline, track or yaw surface, if the anchor lies outside the head, or if the fastening is closer to the tip of a parent strand than to its root. Free sway remains independent of that choice.

With `volume` and `hairline.sides` enabled, `hairline.dome` blends the top of the fringe toward an elliptical cap. Its range is 0 to 1 and it defaults to 0. Explicit hairline samples or temple measurements take precedence. Check the center part, outer eye, ear, fastening, both folds and free tips in both directions and on return. Compare open eyes at both extremes. Shorten or retime a blink if it hides the turn.

## Hair at the shoulders

For long locks, set top-level `"hair_inertia":"support"`. This adds shoulder lean and tilt to the measured root motion in live physics and baked motions. It requires `hair` entries, [nine measured views](portrait.md#turning-the-hair-with-the-face) and a body with arms. Use `"root"` for a head-only preview. The default is `"head"`.

For a long layer behind the shoulders, set `body.portrait.rear_depth` to its estimated distance behind the shoulder line divided by half the shoulder span (0 to 1, default 0). This uses a full body with `body.ribcage` and the measured face views. The projection applies to independent `rear` layers with a head depth parent and a strand running from above the jaw to below the shoulders. Attached wisps inherit it. It changes the held silhouette independently of physics. Compare both held turns and quick reversals with the depth set to zero. Keep the roots seated, check both shoulder edges and check that short hair and front locks stay put.

For a layer that shares the face contour (`body.yaw_layers` set to `"contour"` for that layer), the shift starts below the shoulder line and the halfway point of the longest shared fall. Inspect the silhouette at both extremes, especially thin strands next to sleeves or ornaments. Check new isolated pixels against the original layers before changing the motion. The absence of mesh inversions does not establish that the painted edges still meet.

Hold the head still and vary `ParamLean` and `ParamTurn`. Watch the lengths near the shoulders trail and settle while short strands above them stay with the head. Then reverse a full turn and check the roots, cheeks and collar for sliding or exposed gaps.

## Extending back hair under the shoulders

If lifting the chin reveals a flat patch along a shoulder, continue the visible strands into the hidden part of the back hair. For a layered model with a measured head, jaw, skin and shoulders, you can generate a separate set of parts.

```sh
"$PY" -B "$SKILL/scripts/extend_rear.py" work/arm-split/project.json --parts work/arm-split/parts --out work/extended
"$PY" -B "$SKILL/scripts/produce.py" work/arm-split/project.json --parts work/extended --out work/run-02
```

Use a fresh destination. The tool follows the local direction of hair in the original canvas and paints only on layers marked `rear` behind all selected clothing. Only pixels hidden by a fully opaque neck, torso or shoulder can change. It preserves alpha and leaves the input files untouched. Skip this step if you have already painted the hidden area. Inspect the returned layers and the three raised poses before keeping the result.

## Comparing after physics

`quality_gate.py` runs this automatically for new whole-body models. To preview again from an existing model's production folder, run:

```sh
"$PY" -B "$SKILL/scripts/hair_audit.py" work/run-01 --out work/hair-01 \
  --roles work/roles.json
```

For the live response, add `--live` (included in the full inspection). The SDK resets authored strand values immediately before solving physics. It then holds the other controls at rest for display. Compare `live.mp4` to `isolated.mp4` and check `live_range_px` per strand. Subpixel tips are listed for visual review. A large baked swing can mask a weak response to live tracking. Confirm that a long end changes direction after its parent, with a natural return. Check the overlap again at playback size. A colored streak should move on a single strand. If the same color remains on the layer below, paint the hidden base and recheck the neutral composite.

Use `--roles` only when the model has no role information (`hair_roles`). Its contents are the same mapping as `hair_roles`. It needs the production version's chin and strand registration and the part PNGs. The standard gesture is the head shake. Also try `--motion wave` as needed.

- `hair/compare.mp4` from the full inspection (`compare.mp4` in the output folder for a standalone check) is a synchronized comparison of, from the left, normal, hair only and sway locked. It zooms in on a fixed area that includes the head and the tracking points. If the motion of long strands goes out of the frame, or for thin strands around the face, also check the following whole-body videos at full size.
- `full.mp4` is the normal preview with physics. `held.mp4` returns only the hair axes to their defaults with the same input. `isolated.mp4` keeps only the hair axes and returns everything else to defaults. In all of them, the motion and physics are evaluated before the output side is fixed. The movement of the whole skull included in the face deformation remains in both the normal preview and the hair-locked one. Hair ornaments are excluded from the hair axes. The separate `strand_check.py` is a different check that looks only at the hair curves made beforehand, without physics.
- `responding_layers` in `hair.json` are the surfaces whose vertices with drawing move at the ends of the axes. Classified roots and the like with no moving axis go in `stationary_layers` and are not counted in the swaying pieces. `traced_layers` are the surfaces whose registered points moved in the hair-only preview, including hidden points. `points.csv` follows the chin, then tracks, in `points` order, the opaque pixel nearest to each given hair tip.
- The full inspection previews with `--visibility` on. To check individually, give the same argument. Each point's `contribution` is the share of the tracked layer in the color at that position after the layers in front are composited normally (mean, maximum, and number of zero frames). It measures only the immediate neighborhood of the tracking point. Check points that stayed hidden against the footage, and choose visible hair tips again.
- When `same_art` in `pairs` is true, it is local deformation of the same picture. Read the horizontal relative displacement divided by the head width, the correlation of horizontal displacement, and the frames where each strand reaches its left and right ends. Correlations that cannot be measured are null. Even with big swings in the same direction, if there is almost no relative movement, check that it does not look like one board. If the bangs do not move, the hair pulls the skin of the face, the hair tips all stop at once, or a cut edge shows on the return, check again from the materials and the parent-child relations.
- `roles_unknown` means missing classification. `single_surface` means relative motion between independent pictures cannot be checked. Fix unclassified ones. Judge single layers and no hair motion (`no_hair_motion`) by eye. For short hair or designs where the hair is one surface, follow the original and write down the scope. `visual_review` does not guarantee that it passes as natural either. Check places that need independent on-screen motion in the real footage.
