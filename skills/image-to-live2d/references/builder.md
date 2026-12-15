# Building a whole-body model from an illustration

1. Open the original `work/input/source.png` (for a new model, the [A-pose picture](five-sheets.md#straightening-the-pose-first) when one was made). Measure [the whole-body pivots](acting-controls.md), both arms and fingers, the eyes and mouth and the borders of the hair, and record them in `project.json`. If an existing model's hands or lower body are outside the frame, [fill in the needed surfaces](pose-parts.md) while keeping the character's design and standing pose. Do not substitute coordinates in the transparent margin for the positions of the shoulders, elbows and wrists or the waist, hem and thighs.
2. [Split the two arms and fill in the back surfaces](whole-body.md). First check the split, then prepare the clothes and hair that show when the arms move away, and the turned-back cuffs of long sleeves. Keep them as transparent PNGs at the same position and size as the original.
3. With [full production](produce.md), make all of the idles `L` and `S` and the one-shots `wave`, `nod`, `head_tilt`, `shake_head`, `emphasize` and `excited`, and preview all of them from the production ZIP. Normally leave out `motions`.
4. Compare the original, `build/composite.png` and [the default display and the first frame of the preview](first-frame.md), then check the gestures at normal speed and the problem frames. When fixing, use the previous `build/project.json` or add `--baseline`, and check again into a different output folder. For a new model, do [the comparison with the references and the full inspection](portrait.md), and go on to [the model ZIP and its previews](edition.md).

Run in the working folder (the folder that holds `work/`). The first command is for checking the split. The second regenerates the materials from the settings. If you retouched every layer after splitting, use the split made after registering hand shapes and give its project and parts together ([checking the split materials](full-rig.md#checking-the-split-materials)).

```sh
"$PY" -B "$SKILL/scripts/build_avatar.py" work/input/project.json --split-only --out work/split
"$PY" -B "$SKILL/scripts/produce.py" work/ready/project.json --out work/run-01
```

It needs what setup installs (see "Check first" in SKILL.md) and [the Cubism SDK](sdk.md). Add `build_avatar.py --partial` only for a partial prototype with no arms set up. Do not treat that result as an inspected whole-body model.

## A basic split example

The following is a partial example for trying the arm cuts. For whole-body input, apply [the extra items for whole-body production](full-rig.md), and also prepare the borders of the 5 fingers of the normal hands, the variants, the legs, the outfit, the neck and the eyes and mouth.

An imaginary 1024×1440 px front-facing illustration. The character's left arm is on the right of the screen, and both hands are down. The back hair is replaced with `art/Back.png`, which has the area shadowed by the arm filled in. Measure the pivots, lines, colors, upper-arm angles and joint limits again for each picture.

```json
{
  "name":"Avatar",
  "source":"source.png",
  "body":{
    "head":[512,206,292,320],"shoulder":[512,382],"waist":[512,652],
    "trunk":"Body","wave_side":"L","hem":924,"floor":1380,"cropped":false,
    "markers":{"waist":[512,652],"hem":[512,921],"thigh":[565,980]},
    "arms":{
      "L":{
        "shoulder":[646,382],"elbow":[684,580],"wrist":[744,774],"tip":[782,862],
        "limits":{"arm":[-80,80],"elbow":[-150,150],"wrist":[-60,60]},
        "raise_angle":32,"backing":false,
        "cuts":{
          "shoulder":"M620 347 L713 361 L739 584 L637 594 Z",
          "sleeve":"M639 574 L745 555 L799 773 L708 800 Z",
          "hand":"M712 783 L774 760 L827 857 L747 890 Z"
        },
        "fingers":{
          "Thumb":{"root":[733,807],"tip":[731,839],"radius":10},
          "Index":{"root":[757,815],"tip":[782,862],"radius":9},
          "Middle":{"root":[767,811],"tip":[794,863],"radius":9},
          "Ring":{"root":[777,807],"tip":[804,854],"radius":9},
          "Little":{"root":[786,801],"tip":[810,839],"radius":8}
        }
      },
      "R":{
        "shoulder":[378,382],"elbow":[340,580],"wrist":[280,774],"tip":[242,862],
        "backing":false,
        "cuts":{
          "shoulder":"M404 347 L311 361 L285 584 L387 594 Z",
          "sleeve":"M385 574 L279 555 L225 773 L316 800 Z",
          "hand":"M312 783 L250 760 L197 857 L277 890 Z"
        },
        "fingers":{
          "Thumb":{"root":[291,807],"tip":[293,839],"radius":10},
          "Index":{"root":[267,815],"tip":[242,862],"radius":9},
          "Middle":{"root":[257,811],"tip":[230,863],"radius":9},
          "Ring":{"root":[247,807],"tip":[220,854],"radius":9},
          "Little":{"root":[238,801],"tip":[214,839],"radius":8}
        }
      }
    }
  },
  "cuts":[
    {"name":"Back","path":"*"},
    {"name":"Body","path":"M308 344 L716 344 L836 888 L664 876 L660 1392 L364 1392 L360 876 L188 888 Z","under":0},
    {"name":"Face","path":"M365 100 Q512 4 659 100 L632 292 Q512 421 392 292 Z","under":8},
    {"name":"EyeR","path":"M398 190 Q436 163 474 190 L474 230 L398 230 Z","under":"skin"},
    {"name":"EyeL","path":"M550 190 Q588 163 626 190 L626 230 L550 230 Z","under":"skin"},
    {"name":"Mouth","path":"M480 258 L544 258 L544 294 L480 294 Z","under":"skin"},
    {"name":"BlinkR","ink":"4b263d","stroke":3,"path":"M404 212 Q436 224 468 212"},
    {"name":"BlinkL","ink":"4b263d","stroke":3,"path":"M556 212 Q588 224 620 212"},
    {"name":"Smile","ink":"88384c","stroke":2,"path":"M486 270 Q512 285 538 270"}
  ],
  "files":{"Back":"art/Back.png"},
  "order":["Back","Body","ShoulderR","SleeveR","HandR","@face","ShoulderL","SleeveL","HandL"],
  "features":{
    "skin":"Face",
    "eyes":{"L":{"open":"EyeL","closed":"BlinkL","corners":[[556,212],[620,212]]},
            "R":{"open":"EyeR","closed":"BlinkR","corners":[[404,212],[468,212]]}},
    "mouth":{"open":"Mouth","closed":"Smile","corners":[[486,270],[538,270]],"rest":0}
  },
  "hair":[
    {"layer":"Back","name":"RearA","root":[406,220],"tip":[295,730],"radius":108,"range":32},
    {"layer":"Back","name":"RearB","root":[618,220],"tip":[729,730],"radius":108,"range":32,"period":1.1}
  ],
  "physics_weight":75
}
```

## Materials and overlaps

- A transparent background works as it is. For a single color, add `"background":{"samples":[[3,3]],"low":8,"high":56}`. For a gentle gradient, place 20 to 50 points evenly around the outside and in the gaps, avoiding the character. Compare the coordinates named in outlier warnings with the original, remove the ones that picked up hair or shadow, and try again. Check on both light and dark backgrounds. Color differences at or below low are removed, and at or above high are kept. If parts of the outfit or dark shadows disappear, give the paths of the areas to keep in background.protect. For a complex background, prepare a transparent material separately. Do not change the original standing pose.
- Write cuts from back to front; the actual cutting is processed from front to back. The first `*` is everything left over. Use absolute M L Q C Z, with a command for each segment. Add more pieces starting with M. Part names are letters, digits and _, starting with a letter, up to 40 characters. ink is a separate layer in hex RGB. Leaving out stroke makes it a fill. For closed eyes and a closed mouth, refer to the line width, angle and shading of the original.
- To split one layer again, use [a child cut](layers.md#cutting-within-a-layer).
- under is the underpaint left behind a part when it moves. An integer extends the surroundings by that many px. x interpolates from the colors to the left and right, y from above and below. If stripes appear on the eyelids or the skin of the closed mouth, `"under":"skin"` suppresses outliers in the surrounding colors and interpolates in two dimensions. It is only for small areas surrounded by skin. For the eyes and mouth, choose an area that hides the lines completely with a border of skin only, and do not erase the hair or eyebrows. Check the closed eyes: if blotches or dots of the iris color remain in the hole left by the white, smooth it with a skin-colored entry in `inlays` ([neck-and-sleeve](neck-and-sleeve.md)) over that area. Bangs that move a little need underpaint. Do not force interpolation over large gaps that include arms or belts; use [generating and splitting parts](layers.md), and replace them with full-size PNGs matched in color and shape, given like `"files":{"Back":"art/Back.png"}`.
- order is from back to front in the actual drawing. @face inserts [the set of face parts](face-controls.md) once. The eyes can be tried with the simple version first. For large gaze movements for production, split the white of the eye, the iris and the upper lashes. The closed lines are hidden in the material PSD, and the real model controls opening and closing. The material PSD composite is the normal open eyes and the original's mouth state. If the original has a closed mouth, make an open variant that does not look odd and keep the original's closed line. `"source_state":"closed"` on the mouth closes the mouth in the PSD and the recomposition. Give the model's state when not speaking separately with rest.
- `--split-only` stops at checking the materials. It also applies the replacements in files. It cannot be combined with --parts. To use all existing parts, leave out cuts with `--parts work/parts`, and it reads a same-size "<part name>.png" for each. For a large original, set atlas to 4096 or similar (the total area limit of the preview is 8192² pixels), and if the mesh is too fine, give `"step":{"Back":16}`. It writes the runtime files (`export/`). It does not make an editable cmo3.

## The sway and settling of hair strands

- Hair swayed as one sheet looks stiff. Make the roots follow the head, and define hair for each weight you can tell apart in the picture: long strands on the left and right, the bangs, the hair beside the face, the back hair, ornaments and so on. Each name is a unique alphanumeric. layer is a name in order. It moves the area within radius px on both sides of the root→tip center line, and range is a guide to the upper limit of movement (not more than 58% of radius or 42% of the length). It moves more toward the tip. You can place several areas on one picture at the back. Where it overlaps the character, split the image and fill in the back. Include the long hair tips in the area. If the face or outfit stretches because of the sway, the split is not enough.
- If underpaint streaks show at the edges of places hidden by the outfit or fingers, optionally add `"pins":[[x,y,fixed radius,release radius]]` to that strand's settings (all in original px; several allowed). Within the fixed radius from the center the strand's deformation stops, and it returns to full strength at the release radius. A release band that is too narrow makes it bend sharply. Track the hair tips that actually move, and do not freeze the whole strand. Fix the underpaint for finger afterimages or wide gaps.
- Each area has 2 axes, strand and tip. It takes the speed of the head and upper body, the arms, breathing and wind as input, and bakes a two-stage damped sway into every motion. period is in seconds (0.22 to 2; longer for longer hair), phase is the phase of the wind (rad), and gain is the strength (default 1). Offset the phase and period between left and right. The default `physics_weight` is 75, so the SDK mixes 75% live physics with 25% of the incoming axis values. Valid values for models with hair are above 0 through 100. A duplicate-output warning is expected when a motion also contains the hair axes. Check both motion playback and live tracking without a motion. A low weight can make the hair look stiff during tracking even when it moves well in a motion. Put curves into every gesture, and compare the preview with physics on against the hair-only preview.
- Do not pass it on setting values or vertex counts alone. Check how it settles after the head stops, the gaps with the outfit when the wind moves it, the ends of the gaze, the outline of the face, and a strength you can notice on the real display. When ears or cloth on the same layer get caught up, fix the pivots and borders before lowering gain across the board.
