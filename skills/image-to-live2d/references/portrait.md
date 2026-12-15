# Making direction and expression independent

Use a nearly front-facing whole-body original as the standard. Take the moving parts off the parent skin, and fill in the surfaces needed behind the eyes, under the hair, the shadow under the mouth and behind the ears. Hide the removed parts once and check that no original eyebrows, nose, mouth or shadows remain. Match the line width and color of the hidden continuations of the eyebrows and lashes, the inside of the mouth, and other parts that first show in motion. See [Eyes and mouth](face-controls.md) and [nose variants](face-variants.md).

## Coordinates to register

The production canvas uses coordinates after adding margins. The origin is the top left, down is positive, and left-right points go from screen left to right. R in part names is the character's right (screen left). The chin tip is `body.neck.jaw` and `markers.jaw`, the throat `markers.throat`, and the ends of the eyes and mouth each `corners`. Make sure the end points fall within the drawn area of the upper lashes, and put the chin on the skin of the outline.

Register the following in `body.portrait` for a new model.

| Item | Value |
|---|---|
| `angles_sha256` | The SHA-256 of the measured angles.png, in lower case |
| `neck` | [left x, right x] of a still reference straddling the throat on the production canvas |
| `source` | The face outline at mouth height on the production canvas, `cheeks:[left x, right x]`. With nose variants, the nose tip `nose:[x,y]`, and the nose tips of the screen-left and screen-right nose variants, `noseLeft:[x,y]` and `noseRight:[x,y]` |
| `views` | 9 elements in row order from the top left to the bottom right of the [angle reference](five-sheets.md). For each frame, with its top left as the origin, put in all the items in the table below |
| `crown` (optional) | `{"source": y of the top of the head, "views": [y of the top of the head in the 9 frames]}`. Use it only when a shared outline can be read in the original and the references. Do not be misled by hats or hair tips that bounce independently |

| Item per frame | Value |
|---|---|
| `neck` | [left x, right x, mean y] of the same 2 points that do not move, such as the collar. If the reference moves the shoulders too or the neck changes shape, use fixed decorations or seams on the chest. Measure the same 2 points on the original |
| `jaw` and `nose` | The chin tip and the nose tip, each [x,y] |
| `cheeks` | The left and right outline of the skin at the height of the mouth center [left x, right x]. Do not include hair or the outside of the ears |
| `eyes` | Both ends where the white of the eye meets the eyelid, from screen left: [[x,y],[x,y],[x,y],[x,y]]. Read the heights of both ends of the same eye separately. Leave out lash decorations |
| `irises` and `mouth` | The centers of the left and right irises and the left and right mouth corners, each [[x,y],[x,y]] |

Align each frame by the midpoint and width of the fixed points, and carry over only the change from the center frame. Do not adopt the parts of material where the camera position, expression, left-right decorations or gaze do not match. When something is hidden and cannot be measured uniquely, add material such as the same composition with the hair lifted. Record the estimated measurements and the reasons for rejections. A profile in which the measured points go off screen needs dedicated drawing and a rig.

Measure `crown.source` on the production canvas, and `crown.views` in each frame to match the references. For light up-and-down turns, keep the distance from the top of the head to the chin the same as the level pose in the same column. Spread the difference between how far the eyes move and how far the chin moves, measured with the neck width matched, smoothly over the forehead and the roots of the hair. Do not carry over vertical stretching that comes from how a reference was framed. Without `crown`, the top of the head follows the eyes. For the preview, compare up, level, down and the poses between at the same scale, and look at the height of the head, the shortening from the eyes to the chin, the bangs against the eyebrows, and how the ears and neck connect. A [deep bow](bow.md) needs its own design for how the top of the head and the shoulders look.

## How the pictures overlap

- X is −20, 0 and 20, and Y 12, 0 and −12. The outline, the left and right eyelids, the irises, the nose and the mouth have separate deformers. While nose variants overlap, the nose tips are aligned. The far eye shows the iris from the side to match the actually shrunk eye width, and the near iris is not enlarged. Gaze and blinking are independent. Outside the angle range, the pose at the end is held. Automatically made acting keeps each axis within the references' range.
- Head parts follow the outline of the skin by default. `body.yaw_layers` is a mapping from layer names to −1 to 1. It gives a layer’s horizontal travel as a fraction of the travel of the eye midpoint. On hair that shares the side turn, the weight takes effect below the jaw. 0 means no horizontal movement, negative the opposite direction. The effect decreases away from eye height. Up and down follow the head. [The lag of hair strands](hair-audit.md) applies on top. Split the pictures of strands whose front-back order swaps.
- For ears and ornaments with their own movement, you can use the optional `body.portrait.tracks`. Each element has `layers` (an array of the names of layers with the same movement) and `views` (the [x,y] of the same spot in the 9 frames). To change the visible width and tilt too, add `source` (2 points, left and right, on the production canvas) to that element, and measure each frame as [[left x, left y],[right x, right y]]. Do not duplicate these layers in `yaw_layers`. Put layers that go behind the face behind the skin in `order` too.

When the neck tilts, compare from neutral to the turnaround whether the part, both eyes, the mouth and the cheeks rotate on the same head. If the eyes and mouth stay level, check each deformer's parent, and whether the child's grid points are in the area the parent's rotation applies to. When unsure, track 2 points, left and right, of each part in [a preview](render.md), and compare the change of tilt from the initial pose.

## Check the far eye and the collar

With both lid curves specified, a receding eye keeps its measured corner positions. The opening loses height more slowly than width. The iris scales equally in both directions, and the eyelids mask its edges. Check the glints at half blink as well as the fully open pose.

On a full model with a separate neck, measure both lapel ends and the base of the neckline on the original. The upper neck follows part of the chin displacement while the lapels stay fixed. When all three down poses would lower the chin, the builder limits the shared descent to keep space above the collar. Inspect the downward diagonal poses with a slight roll. If a band still bends or intersects the jaw, give the band its own artwork and inspect the overlap at intermediate poses.

## Turning the hair with the face

For a rounded turn, set `body.portrait.volume` to `true` on a measured portrait. For each yaw, the level view sets the horizontal positions. Pitch moves the features and fringe over a curved forehead while the jaw follows a shallower arc. Measure the crown on the original for a more accurate profile. With yaw held constant, scrub through pitch in both directions. The eye line should approach the crown on an upward nod without widening the cheeks or the rear hair. Check the far eyelid and the chin against the collar during the return. The contour, fringe and crown follow different depths. Use the temple measurements and assign hair roles so the front locks pass across the face while rear layers respond from behind the head. Keep the parting attached and check the far accessory against the silhouette in both diagonal views. Inspect the static turn first, with physics off. This option deforms the available art and cannot reveal an undrawn side or change the drawing order.

Align the views by the collar. With side locks, the skin at the visible temple follows the hair seam while the far ear narrows. When the crown is marked and no explicit hairline samples or temples are given, the midpoint of the two cheeks guides the top of the hair and the strands above it. Check that the outer contour of the ear stays covered as it passes behind a lock. Follow the part above each eye, the locks by both cheeks and the nape. If the shoulders drift or a hat changes shape, use the facial landmarks for the turn and skip the unreliable hair measurements.

- Assign `bangs`, `side`, `rear`, `wisp` and `accessory` (including headwear) in `hair_roles`. With an independent `side` layer the builder turns these surfaces together down to the jaw. Each side follows its own eye and cheek. The nape follows the chin when nodding. The long ends can still trail independently. Use `attach_to` for a strand or ornament that also shares its parent's sway.
- For an unusually placed part, set `body.portrait.hairline.layers` to its front layers and add measurements below. The builder adds independent side locks, back hair, wisps and ornaments automatically. To choose the entire group explicitly, supply all its layers and set `sides` to true. Set it to false for a separate front surface.

- `axis` is the x of the part on the original. `samples` lists `[original_y, [left_x, front_x, right_x]]` from the top down. Each x is measured from the left edge of its own cell. Use the three level views, or all nine in row order when pitch changes the turn. The builder aligns by the collar and subtracts the front in each row. Above the highest sample, the shift fades to zero at the crown. Measure the crown itself if the part moves there.
- Optional `temples` gives two `[original_x, [left_x, front_x, right_x]]` entries, screen left first, for corresponding hair roots halfway between crown and eyes. These affect the upper hair only. A separate front surface uses these as its outer edges. Leave them out if the roots are hidden. Measure hair on both sides at the same height, away from hat pins or floating ornaments.

For example, a side part can have its own axis and two measured heights. Use the coordinates and layer names from your artwork.

```json
{
  "hairline": {
    "layers": ["TopHair", "FrontLock"],
    "axis": 236,
    "samples": [[80, [144, 154, 165]], [132, [136, 153, 171]]]
  }
}
```

Automatic selection skips layers with a separate track or a zero, negative or `"contour"` yaw setting. Use `"hairline": false` to keep the original depth planes. Re-exporting an existing build keeps its saved turn. To change it, rebuild from the input.

### Changing overlaps during a turn

With nine measured views, set `body.portrait.occlusion` to true to let the bangs cover a receding side lock or ornament. This works independently of `volume`. In `hair_roles`, mark the overlapping layers as `bangs` and `side` or `accessory`. Draw the bangs first. Keep each side piece entirely to one side of the jaw centerline, away from the middle. Both meshes must be unmasked and have a single keyform.

Check both half turns, the extremes and the return to front with physics off. Look for gaps and doubled edges at the temple. Then repeat with [strand motion](hair-audit.md#hair-at-the-shoulders) enabled.

## Previewing the face early

Once the head materials are ready, you can try it without waiting for the arm and hand measurements. In a JSON for the head (`work/input/head.json`), put `source`, `features`, `files` or `cuts` for the head and face only, an `order` that includes `@face`, `body.head`, `body.neck.jaw`, `body.portrait` and the needed `body.yaw_layers`. Do not put in the arms' `arms`. Keep the same production canvas as the original. If there are already parts, the build can take `--parts DIR`.

`--face-only` is only for checking still angles, expressions and the eyes and mouth; it does not generate physics or the model ZIP. Carry the adopted head settings and materials over to the whole body, and review them again with the neck, shoulders, hair and arms moving at the same time. If there are whole-body settings, use that JSON in the first command and remove `--face-only`.

```sh
"$PY" -B "$SKILL/scripts/build_avatar.py" work/input/head.json --face-only --out work/face-01 --no-psd
"$PY" -B "$SKILL/scripts/face_audit.py" work/face-01/export/*.model3.json \
  --project work/face-01/project.json --angles work/sheets/angles.png --out work/face-01/check
```

### A head-only input from the whole-body input

`--face-only` requires a project without arms. After `--split-only`, derive the head input from the `project.json` saved beside `parts/`. It records the [smile curves and eyelid layers](face-variants.md#smiling-eyes) used by that split.

```sh
"$PY" - <<'PY'
import json
from pathlib import Path
src = Path("work/split/project.json")
p = json.loads(src.read_text())
b = p["body"]
head = {
    "name": p["name"] + "Head",
    "source": str((src.parent / p["source"]).resolve()),
    "body": {k: b[k] for k in ("head", "shoulder", "waist", "neck", "portrait", "yaw_layers") if k in b},
    # the head layers back to front, with @face where the face goes; use your own layer names
    "order": ["HairBack", "Neck", "@face", "HairSideR", "HairSideL", "HairFront"],
    "features": p["features"],
    **{k: p[k] for k in ("hair", "hair_roles", "hair_inertia", "physics_weight") if k in p},
}
if head.get("hair_inertia") == "support":
    head["hair_inertia"] = "root"
Path("work/input/head.json").write_text(json.dumps(head, ensure_ascii=False, indent=1))
PY
"$PY" -B "$SKILL/scripts/build_avatar.py" work/input/head.json --face-only --parts work/split/parts \
  --out work/face-01 --no-psd
```

`work/split/parts` is a folder of parts already cut on the same canvas (for example the `parts/` of a `build_avatar.py --split-only` run). The order names must exist there.

In `compare.html`, look at the front, the eye area, the 9 directions of the references and the real model, closed eyes and speech side by side. Opening an image shows it at full size. Show the measuring points, and check the tilt of the inner and outer eye corners, and the center of the iris against the margin of the white. If something disagrees, first check that the same parts were measured on the production canvas and the references. The reference, production source and preview images are referred to relatively. Next, match the face sizes of the reference and the preview. Find the midpoint of both cheeks at mouth height, and compare which way the mouth and nose lean against that midpoint and how much of the far eye is hidden. Also look in the video at double lines of the nose in between, the pupils as the eyelids close, and ears and hair that should go behind.

In [the full inspection](produce.md), `quality_gate.py` checks the poses for the registered expressions. Standard production gives 29 stills across 9 angles, 9 expression previews including neutral and 11 detail views including both smiling winks. The chin and both ends of the upper lashes in the 3 level poses confirm that the control points were transferred. Errors of eye width and movement are compared against the larger of 1/4 of the change in the references and the measurement precision. Small changes within the measurement precision are marked `within_measurement_noise` and not used as evidence of direction. Judge overlaps and face direction on screen. `blocked`, a failed machine check, means fix the cause and preview again. `needs_review` is waiting for a visual check. Measuring a model without 9-direction measurements against an external measurement table with `--guide JSON` is for diagnosis only.
