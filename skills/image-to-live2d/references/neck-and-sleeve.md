# Connecting the chin to the chest, and the elbow to a hanging sleeve

## Measuring the chin and collar

Measure the border between the underside of the chin and the neck in the original, and both ends and the bottom of the collar. Only here, left and right are screen-based. The following is a small imaginary example. Do not reuse the coordinates for another original as they are.

```json
{
  "body": {
    "neck": {"jaw":[301,224],"left":[279,219],"base":[304,258],"right":[329,217]}
  },
  "markers": {
    "jaw":["Head",301,224], "throat":["Neck",302,237],
    "lapelA":["Body",287,239], "lapelV":["Body",304,258], "lapelB":["Body",322,236],
    "seamA":["Neck",292,239], "seamB":["Body",292,239]
  }
}
```

- Add this example to the existing settings, and replace Head with the real layer name that includes the chin. jaw is on the outline of the chin, inside the collar. For a round collar, take an imaginary V touching its left and right slopes. throat is the skin under the chin. The 3 lapel points are both sides and the apex of the collar drawn on the trunk. The 2 seam points track the same position on the neck and on the trunk. Choose a place where both pictures actually overlap.
- The base order, from the back, is the back hair, the neck, the head including the chin, and the collar on the trunk; list all the sections, including the neck, outfit and both legs. Check at the left and right limits and when looking down for a neck with the underside of the chin erased, a cut edge rising above the collar, and gaps between the hair and the shoulders. Do not leave small pieces of the original background color at the hair tips.
- The trunk and shoulders share the hips, twist and breathing. The head and hair rotate on top of them. Keep the base of the neck on the collar, and pass part of the head's movement only to the skin near the chin. A head shake goes from the face to the shoulders and hips, smaller and later. Do not slide the whole body sideways by the same amount.

## Shoulder seams and open cuffs

Use `body.arms.L.armhole` or `body.arms.R.armhole` for a sleeve sewn to the torso when rigid rotation opens a gap at the shoulder or armpit. On a front-facing character, screen left is R and screen right is L. Omit the setting to keep the original rig. A hanging panel (`drape`) may share this shoulder seam. Choose either `armhole.cuff` or `drape` at the elbow.

- **Shoulder only.** Start with `"armhole": {}`. The inside stays near the chest and the outer shoulder turns with the arm. The elbow, wrist and hand keep their original pivots. Measure from the shoulder pivot toward the armpit to adjust `hold`, the radius where the inner edge starts to turn. The default is 30% of the shoulder-to-elbow distance, the range is 0–45%. For a narrow gap during breathing, `overlap` pulls the inside edge toward the torso at rest by up to 5% of that distance (default 0). Both settings are in source pixels. Check the neutral composite after changing overlap.
- **Open cuff.** If a bare forearm emerges near the elbow, also set `armhole.cuff`. A tight sleeve continuing to the wrist does not need it. Name the two extra layers; the opening is measured from the lining you paint.

```json
{
  "armhole": {
    "hold": 36,
    "overlap": 3,
    "cuff": {
      "lining": "InsideL",
      "upper": "SkinL",
      "front_angle": 70
    }
  }
}
```

1. Prepare full-canvas layers in this back-to-front order in `order` (adapt the names to the arm). Keep the garment pattern on the front panel alone.

   | Layer in the example | What to draw |
   |---|---|
   | `InsideL` (lining) | The entire inside of the opening, including the shadow hidden by the forearm |
   | `SkinL` (upper) | The visible skin between trim and elbow, extended behind both with a rounded end. Keep the trim outline on the cloth |
   | `SleeveL` (sleeve) | Bare forearm, rounded behind the elbow and under the palm |
   | `ShoulderL` (shoulder) | Outer cloth from the shoulder to the front lip, with folds and a continuous seam under the arm |
   | `HandL` (hand) | Palm and hand drawings in their usual order |

2. The builder measures the opening from the lining layer and records it in `body.arms.L.cuff_profile` (and its right-side equivalent): `inner` and `outer` are the ends of the opening across the forearm, toward and away from the body, and `depth` is how far the lining reaches past the line between them along the forearm. When the opening sits above the elbow, the lip can advance only by the depth of its lining. Keep a short exposed upper arm visible as the forearm rises. The opening must straddle the elbow-to-wrist line near the elbow, and the lining must reach past the rim by less than half the width of the opening; otherwise the build stops and names the layer. If the rim rolls at the wrong place, repaint the lining rather than adjusting numbers.
3. Supply the extra layers via `files` or full-size cuts. For retouched split parts use `--parts`. The rig deforms existing material. Fill the torso behind the sleeve and extend the shoulder silhouette under the collar before rigging. Check the hidden side seam with `arm_review.py`. Leave `cuff_follow` unset or false, because with an open cuff the wrist turns inside the hand. The open cuff owns this elbow: the measured rounding of `elbow_flex` is not applied to the arm, so paint the forearm rounded behind the elbow as in the table. When converting an existing rig, recheck `markers.elbow`. A marker on the old cuff travels around the joint and can make the upper arm appear to shrink in the motion check. Use the default elbow pivot when it lies inside the new forearm mesh ([joint tracking](acting-controls.md)).
4. As the elbow bends, the front lip rolls up, the lining opens and the forearm passes in front of the cloth. `front_angle` is the absolute elbow bend in degrees at which the forearm should be clear of the lip (default 70, range 10–160). Choose a reachable elbow key (normally spaced 5° apart) and check that the intended gesture reaches it. Preview the approach and return frame by frame. If the hand disappears under the cloth or the forearm cuts through the trim, check the layer order and the painted lining first. Adjust the angle to the first clear elbow key. Inspect both sides at rest, during a wave, at maximum reach and with the hand near the face. Repeat on the delivered ZIP after any foreground hand changes.

## The inside of the elbow and patterned cloth

For one hanging panel, give the arm `"drape":{"layer":"PanelL"}`. On a lowered forearm the builder looks for cloth near the elbow, midpoint and wrist. When it finds all three, it carries the top edge with the sleeve and lets the hem settle with a delay. Place the elbow inside the upper arm and forearm drawings. Keep the cuff on the forearm, with a rounded overlap at the joint. Use `"seam":false` inside `drape` for a pendant attached only at the elbow, or `"seam":true` for a sewn edge obscured by the cuff. For distinct lining and outer drawings, use `raised` below.

1. With the elbow bent, the end of the upper arm is exposed. If there are strips stretched from the waist or the background, or a flat cut edge, overlap them roundly along the original. Find where the folds of the shoulder-to-elbow picture and the forearm picture meet, and blend only the roots. Keep the outlines of the forearm's cuff and the hand.
2. Split a long hanging sleeve with a pattern (and a fringe, if any) into the outer surface and the lining, so that one pattern and its fringe can be followed in every pose. Swapping pictures with transparency doubles the pattern and the fringe. Put the lining under the outer cloth, and stack the upper arm, forearm and hand on top. There is no need to add a dummy to clothes that have no independent hanging cloth.
3. Below is an example entry for the character's left `body.arms.L.drape`. The elbow is at (401,390). Each point is in original coordinates. For the character's right, the signs of the angles are flipped automatically.

```json
{
  "layer":"InsideL","raised":"PatternL","rest_angle":20,
  "ends":[[504,643],[410,653]],
  "crease":{"radius":74,"cap":28,"sleeve":30,"fold":18},
  "profile":[[400,380,445,380,432],[492,412,491,405,462],[603,474,508,468,500]],
  "lining":[[403,397,452,403,436],[494,425,502,431,474],[602,473,517,480,497]]
}
```

- layer is the lining, and raised the patterned cloth including any fringe. ends is first the lower end of the cloth in the lowered pose, then the same point on the material drawn spread out. Prepare the pictures at full size with the same elbow pivot. rest_angle is the size of the angle difference from the elbow to the tip.
- Measure profile with the spread cloth turned back to the idle direction around the elbow center: counterclockwise for an arm on screen right, clockwise for one on screen left. Each row is `[height, left edge when spread, right edge when spread, left edge at idle, right edge at idle]`, from the top, with the last height between the elbow and the tip. lining measures the lining in the idle direction, as `[height, idle left, idle right, folded-in left, folded-in right]`. The folded-in position is the range where the outer cloth can cover the lining at that height. If the pattern gets compressed too much, review the borders and the cross sections.
- crease's radius is the radius around the original's elbow. Make it shorter than both the upper arm and the forearm. cap, sleeve and fold are the maximum angles at which the upper arm, forearm and hanging cloth follow the bend, 0 to 45 degrees. In each side's `markers`, set `sleeveTopL` on the upper arm, `pleatL` on the forearm's fold, `panelL` on the outer cloth and `liningL` on the lining. For the right, end them with R. The first 2 points are on the cloth about 30% of the radius away from the elbow. Use artboard coordinates in the default pose for all points.
- If there are 2 variants, draw them as the lining and the outer cloth in order. Carry over the existing layer names and control axes, and keep the pattern on only one. When making a new outer cloth, line it up with the original outfit and check the pattern, colors and the shape of the edge. The PSD and composite are at the default display position. Edit the outer cloth on the extracted materials in `parts/`. `neutral/` is for checking; overwriting the full-size materials with it deforms them twice.

## Filling small overlaps

`inlays` are applied in array order. For each item give layer, path, mode and, if needed, axis. path uses absolute M, L, Q, C and Z. The whole area is `*`. To restore patterns or the face, use the original drawing or dedicated filled materials.

| mode | Use |
|---|---|
| over | Default. Paints with 2 colors. Without colors it erases |
| behind | Puts the given colors behind that picture |
| source | Brings back the lines and paint at the same position from the original after background processing |
| extend | Extends the border from the start of axis toward its end. For short hidden margins |
| feather | Transparent at the start of axis, the original opacity at its end |
| radial | axis is center x, center y, the radius that becomes transparent, and the radius that returns to full strength |

## Checking by actually moving it

- The joints in `contract.json` are the tracked values of the preview. With rotation, movement and scale removed relative to both shoulders, it measures the sideways amplitude of the chin and throat, the maximum displacement of the 3 collar points, and the opening of the joints, as percentages of the shoulder width. In a head shake it stops if the chin moves less than 1%, the collar more than 1.8% or 40% of the chin amplitude, or a joint opens more than 0.45%.
- In the wave, the quick point and the peace sign, it measures how far the folds moved in each coordinate system of the main arm's upper arm and forearm. If it is less than 0.4% of the upper arm or forearm length, inspect the parent-child relations and the measuring points. Check the opacity of the continuous patterned cloth and lining meshes in every frame. Look separately by eye at the pixels at the edge of the cloth, how it looks, and the quality of the pattern itself.
- The thresholds detect anomalies; they do not judge the look. Check the wide shot at normal speed, the close-up at half speed, the first frame, the first bend, before and after hand shape changes, and the return. Look at the gap between the neck and hair on both light and dark backgrounds. Do not make changes such as shaking the head only slightly to pass the numbers, stopping the hips, or narrowing how high the arm goes.
