---
name: image-to-live2d
description: Build a Live2D model from one illustration and preview its motion. Create a Cubism runtime ZIP with the model (.moc3, .model3.json), textures, physics, expressions (.exp3.json), gestures and idle loops (.motion3.json), mouth sync and blinking. Also diagnose and fix existing Live2D models or their ZIPs. Use for requests such as 「この立ち絵から Live2D モデルを作って」 ("make a Live2D model from this illustration"), 「うなずきとピースも足して」 ("add a nod and a peace sign") or 「このモデルで表情が出ない原因を調べて」 ("find out why this model's expressions do not appear").
---

# image-to-live2d

Builds a Live2D model from one illustration. The agent measures the picture, splits it into parts, paints hidden surfaces, rigs it, makes expressions and gestures, and inspects the motion. It delivers the Cubism runtime files in one ZIP with separate previews.

**Language**: this file and the references are in English, but answer the user in the language the user writes in (a request in Japanese gets answers, questions and the final summary in Japanese). Keep tag names, file names and commands as they are. The scripts print in English; put what they report into the user's language when you pass it on.

## Check first

Work through to the hand-over without asking along the way. Decide what you can yourself, such as the scope, the image generation to use, the hand for each gesture and the retries, and report it in the hand-over. Ask only for what you cannot get yourself, and only when the task needs it. Put it all in one message before the long work. There are three such things.

- The Cubism SDK for Native zip, when it is missing and the task builds, previews or checks motion.
- Permission to send the picture to an outside image API and pay for it, when you use `imagegen.py` and the request does not already allow it.
- The reference pictures, when no image generation is available.

A diagnosis or a ZIP rebuild needs no image generation. Do not ask for the SDK for Web. Tell the user, without waiting for an answer, when the first setup starts and, on first use, how draft cleanup works (see "Keep the current work ready for debugging").

- **The scope.** A new model, or a fix, diagnosis or ZIP rebuild of an existing model? Tell it from the request. An illustration means a new model, and a model or ZIP means a fix or diagnosis. For a diagnosis, return the facts you confirmed on the real thing, the cause and the fix separately. Make fixes on a working copy, and keep the existing expressions, gestures, tags and IDs.
- **The original picture.** Treat the picture the user gives as one they may use; do not ask about its rights. Keep it unchanged. For a new model, if it does not already show the whole body standing with both arms lowered, first make an A-pose picture from it with image generation ([Straightening the pose first](references/five-sheets.md#straightening-the-pose-first)). The user's picture is the first image and the only reference for the character and style. `assets/a-pose.png` is the second image, for the pose and composition only. The instruction is `assets/a-pose.txt`. Go on only with an A-pose picture that passes the checks there. It becomes `work/input/source.png`, "the original" for the sheets, the measurements and every check. When the user's picture already stands so, it is `source.png` itself. A transparent background is easiest. Fill in missing surfaces, but do not change the design.
- **Image generation.** Needed for [the five reference sheets](references/five-sheets.md); the standard checks compare the model with them. Use your built-in image generation if you have one (Codex does). Otherwise run `"$PY" "$SKILL/scripts/imagegen.py" --check`: it uses an OpenAI or Gemini API key from the environment or from `.env` in the working folder (`.env.example` at the root of the repository). Tell the user which provider and host the check reports before sending the picture. Each image is billed. Unless the request already allows this, ask in the one message. Say it makes 5 images, plus 1 A-pose picture only when the pose needs it, and state how many redraws you may add. Keep every try within what the user allowed. If neither is available, ask in that message for the A-pose picture (only when needed) and the five sheets made with a tool the user has (for example ChatGPT).
- **Windows.** On native Windows x64 follow [the PowerShell setup](references/sdk.md#windows). Use the virtual environment's `Scripts\python.exe` and UCRT64 on PATH for every command. In WSL 2 use Linux setup and the Linux Core.
- **Tools on macOS and Linux.** Everything except the Cubism SDK is installed by `sh "$SKILL/scripts/setup.sh"` (`SKILL` is this skill's folder). It puts Python, Pillow, NumPy and ffmpeg into the tool folder (default `~/.image-to-live2d`), builds libpng and Cairo there with the system C/C++ compiler (Xcode Command Line Tools on macOS, `build-essential` on Debian / Ubuntu; with `--compiler zig` it installs Zig instead), and finds the SDK zip. The first run downloads about 110 MB on macOS or 180 MB on Linux (about 100 MB more with Zig) and takes a few minutes; tell the user in one line when it starts, without waiting for an answer. It is safe to run again and only adds what is missing. Afterwards set `PY="$(sh "$SKILL/scripts/setup.sh" --print-home)/venv/bin/python"` and run every script with that Python; the scripts find ffmpeg, the compiler and the SDK themselves. Use `"$PY" "$SKILL/scripts/doctor.py" --compile` on first setup, after toolchain or SDK changes, or to diagnose build problems.
- **The Cubism SDK for Native.** The user downloads the zip from [Live2D's page](https://www.live2d.com/en/sdk/download/native/), accepting the license there; never download it for them. Setup reuses the configured SDK or looks in `~/Downloads` for a single `CubismSdkForNative-*.zip` or the folder it was extracted into. Use `--sdk-zip PATH` to select a zip or `--sdk DIR` for an extracted SDK. If setup reports no zip and the task needs it, ask for it in the one message and run setup again when it is there. Without it there are no previews and no motion checks ([Setting up the SDK](references/sdk.md)). Meanwhile you may make the A-pose picture and the sheets.
- **The Cubism SDK for Web (only for the viewer).** To show the model to the user, the skill makes a viewer page that plays it with the Cubism SDK for Web. The user downloads that zip from [Live2D's page](https://www.live2d.com/en/sdk/download/web/) too; `sh "$SKILL/scripts/setup.sh" --web-only` takes its Core and builds its Framework (it installs esbuild, about 11 MB). Without it, everything else works; show the previews instead ([The viewer](references/viewer.md)). If its zip is missing, do not ask for it during the work. In the hand-over, show the previews and tell the user how to get it.
- Send, upload or spend money outside only within what the user allowed.

## What to make (standard)

| Kind | Contents |
|---|---|
| Expressions (up to 12, `.exp3.json`) | Smile `happy`, surprise `surprise`, thinking `thinking`, sadness `sad`, anger `angry`, delight `excited`, plus shadowed eyes, dull eyes, starry eyes, tears, stunned eyes and puffed cheeks where supported |
| [Gestures](references/encore.md) (up to 9, `.motion3.json`) | Wave, open-palm presentation, finger point and finger heart. Where supported, include a peace sign, a thinking pose, a thumbs-up, a fist pump and a thumbs-up with a wink. |
| [Reactions](references/reactions.md) (up to 12, `.motion3.json`) | Short performances such as a double take, a wink and a burst of laughter, depending on the model’s controls. |
| Idle loops (2) | While speaking `S`, while listening `L` |
| Mouth and eyes | Mouth opening (`ParamMouthOpenY`, in the `LipSync` group), blinking (`EyeBlink` group), gaze |

A held expression can override facial movement in a gesture. Preview each gesture with the normal face first. Add a head shake, nod, head tilt, quick point, shrug, extra expressions, outfit colors or desk props on request ([Making the model ZIP](references/edition.md)). A bow breaks easily, so it is not standard. When one is wanted, read [The bow](references/bow.md) and tell the user honestly what could not be reached.

For a new whole-body model, split both eyes and measure the lids. For movable ears, separate both ear layers and measure the roots and tips in [body.ears](references/reactions.md#prepare-the-drawing). After the production checks, [edition.py](scripts/edition.py) automatically adds supported [hand gestures](references/encore.md) and [facial reactions](references/reactions.md). New full builds enable cheek puff when the face measurements support it. Set `features.cheek_puff` to `false` to omit it. Check the list of skipped controls against the drawing. Respect an explicit selection and preserve existing actions on a rebuild.

### Gesture names

The work has two stages. The **production version** has a fixed set of one-shots, used to check the model against the five reference sheets. The **model ZIP** contains the chosen gestures. Some gestures have different names in production and in the ZIP.

| What it is | Production name (and reference sheet) | Name in the model ZIP | With `--tags standard` |
|---|---|---|---|
| Wave | `wave` (`wave.png`) | `wave` | `wave` |
| Quick point | `emphasize` (`emphasize.png`) | `custom_point_brief` (extra) | `emphasize` |
| Peace sign | `excited` (`excited.png`) | `custom_peace` | `excited` |
| Nod, head tilt, head shake | `nod`, `head_tilt`, `shake_head` | `nod`, `head_tilt`, `shake_head` (all extra) | same |
| Open-palm presentation | `present` | `custom_present` | `emphasize` |
| Finger point (held) | `point` | `point` | `point` |
| Thinking pose | `think` | `custom_think` | `thinking` |
| Fist pump | `fist_pump` | `fist_pump` | `fist_pump` |
| Thumbs-up | `thumbs_up` | `thumbs_up` | `thumbs_up` |
| Thumbs-up with a wink | `thumbs_up_wink` | `custom_thumbs_up_wink` | Custom tags only |
| Finger heart | `love` | `custom_finger_heart` | `love` |

The expression `excited` means delight. The production gesture `excited` is a peace sign. The production checks use `wave nod head_tilt shake_head emphasize excited`. The last column shows the names when explicitly selected with `--tags standard`. That mode starts with the 4 basic gestures and leaves out custom tags. See [selection options](references/edition.md#changes-when-requested).

## The working folder

Work in a folder of the user's project (for example `work/`), never in the skill's folder. Keep all measurements, painting and acting settings in files there so the model can be rebuilt. Use a new numbered folder for every run.

| Folder | What goes in it |
|---|---|
| `work/input/` | The user's picture unchanged, the A-pose tries with their records, the original `source.png` and the measured input `project.json` (before hand shapes) |
| `work/sheets/` | The five reference sheets, `notes.json`, and the prompts used |
| `work/face-01/` | The head-only trial (`build_avatar.py --face-only`) |
| `work/ready/` | The input with hand shapes registered (`equip_hands.py`), given to `produce.py` |
| `work/run-01/` | The production version, its previews and records |
| `work/qa-01/` | The full inspection |
| `work/delivery/` | The model ZIP `*-model.zip` and `checks.json` (`edition.py`) |
| `work/review-01/` | Previews made from the model ZIP, `faces/` and the viewer `viewer.html` |

## Parts the build needs

Full production (`produce.py`) and the full inspection (`quality_gate.py`) stop unless these are in the input. The head-only trial needs fewer, so cut everything below while you split the face, not after it ([Measuring and cutting](references/builder.md), [Whole-body production standards](references/full-rig.md)):

- `Neck`, `Dress`, `LegL` and `LegR` in `body.sections`, cut from the trunk, and `body.marker_layers` with `"hem":"Dress"` and `"thigh"` on `LegL` or `LegR`. `Dress` is the name for the main garment whatever it is (a skirt, trousers or a coat). If the picture has no legs, paint them in first.
- Both arms (`body.arms.L` and `R`) with the shoulder, sleeve, palm and the 5 fingers of the normal hand. For a loose sleeve opening at the elbow, separate the lining, upper arm and bare forearm and measure [the armhole and cuff](references/neck-and-sleeve.md#shoulder-seams-and-open-cuffs) before cutting.
- For each eye: `iris`, `white`, `lash`, `pupil`, `glint`, `lower`. For the mouth: `tongue` and `rim` (and the open and closed shapes). The head-only trial passes with only `white`, `iris` and `lash`; full production does not.
- `markers.jaw` on a head-side layer (not the trunk or `Neck`), at exactly the same point as `body.neck.jaw`. One pixel off stops production.
- Plan the [hair layers](references/hair-audit.md) before cutting. Separate left and right masses, crossing locks, fringe tips, flyaways and ornaments wherever they move against one another. Use [parent cuts](references/layers.md#cutting-within-a-layer) for overlapping locks. Record `hair_roles` from the head preview onward. Mark the fringe as `bangs`, the locks by the cheeks as `side`, the hair behind them as `rear` and headwear as `accessory` so their [roots turn together](references/portrait.md#turning-the-hair-with-the-face).
- The head-only trial (`build_avatar.py --face-only`) takes a head input without `arms`; make it from the whole-body input as shown in [The face first](references/portrait.md#a-head-only-input-from-the-whole-body-input).

## How to make it

1. **Make the references.** For a new model, [straighten the pose](references/five-sheets.md#straightening-the-pose-first) into `work/input/source.png` when needed. Then make [the five reference sheets](references/five-sheets.md) (9 face angles, expressions, a wave, a quick point and a peace sign), attaching the original every time. Make the angle sheet first; you may start on the head without waiting for the others. Always match the front face to the original.
2. **Split the original into parts.** [Measuring and cutting](references/builder.md), [splitting into parts](references/layers.md). Each time a parent picture is replaced by its children, overlay them at full size and check that they add back up to the original. Use the original's pixels for what was visible, and paint only surfaces that first show when the model moves. For the eyes and mouth, see [Eyes and mouth](references/face-controls.md). Split the bangs, side hair and stray strands into strands where overlaps change.
3. **Try the face first.** Before splitting the arms and body, do [the measurement and preview of the 9 directions](references/portrait.md) on the head alone (`build_avatar.py --face-only`). Compare the iris pattern, highlights, eyelids and thin hair tips between the original, the recomposition and [the default pose and first frame](references/first-frame.md).
4. **Match the face turns to the references.** Register the 9 frames of the angle sheet in `body.portrait.views`, and move the eyes, irises, nose, mouth and outline separately. Before adding sway, follow the [part, side locks and nape](references/portrait.md#turning-the-hair-with-the-face) through the turns. Check that the cheek overlaps change and the seams stay covered when looking up. Put the reference and the rendered face side by side at the same size, and compare the positions of the eyes, nose and mouth against the outline, the width of the far eye, the cheek, and how the ears and bangs hide things. If the cheek's visible width changes in the reference but the whole face only slides in the rendering, review the drawing and the deformation.
5. **The whole body and the acting.** Make `work/ready/` with [Whole-body production standards](references/full-rig.md). Give both arms a pointing hand shape and range of motion ([Finger point](references/point.md)). Look at the body with both arms hidden and at each arm alone, and fill in the armpits, shoulders, back hair and the inside of the sleeves. Pick one hard gesture first and try its pivots and back surfaces; in a full preview, check the linkage from the shoulder to the fingers, the thumb side and finger overlaps around a hand shape switch, the feet staying on the ground, and the return to idle.
6. **Production and inspection** (below). After a fix, build into a new folder and run the same checks again.

## What must not break

Places that break easily with any picture. Even when the numeric checks pass, check these with your eyes.

- **The first frame must look like the same person as the original** — this comes first. If the face, neck, shoulders and hands do not connect in the default pose, do not go on to the gestures. Do not hide it by pasting a still over the first frames or with a blink.
- **Stage one clear gesture.** Lead with the eyes, settle the head, then the shoulders. Let the wrist travel through intermediate poses on the way up and down. Look toward the target of a point, then return the gaze to the viewer while the finger stays up. Fit [torso travel](references/acting-controls.md#how-far-the-torso-sways) to the shoulders. For [a sustained turn](references/acting-controls.md#depth-and-weight-transfer), compare depth and whole-body timing separately with the same head track. Watch the parting, shoulder span, chest center, knees and soles.
- **Check both smiling winks.** Keep the [painted lash tips and shading](references/face-variants.md#smiling-eyes) through closure. Compare each side with a neutral wink and check for exposed white or a flat patch of skin.
- **Check the smile with the eyes open.** Compare neutral, [happy alone and a closed-eye smile](references/face-controls.md). Keep the iris highlights visible at rest and check that a blink still seals.
- **Bend the elbow when waving.** Check [the elbow contour](references/whole-body.md#elbows) during the lift, deepest bend and return in the existing preview. Put in the in-between shape as the hand turns from its side to the palm.
- **Keep the sleeve attached.** Put the elbow inside both painted ends. Carry the folds and shading across the overlap, including the surfaces exposed when the arm lifts. Use `armhole` to anchor the shoulder and `drape` for hanging cloth. When a bare forearm crosses an open cuff, use [the measured cuff](references/neck-and-sleeve.md#shoulder-seams-and-open-cuffs). Inspect both armpits during breathing, arm raises, pointing and the return, including the frames where the forearm passes the rim.
- **Keep the wrist continuous.** Compare shadow color and line weight with the forearm as the hand turns. Keep the wrist and thumb aligned. [Narrow the grip or rotate through a side view](references/encore.md) and check all five fingertips as the hand opens again.
- During a turn, check the chest relative to both shoulder pivots, then add lateral weight transfer. Look at **the connection from the neck to the body**, and at the folds of the clothes when an arm goes up.
- **Sway the hair strand by strand**. Check the live response without baked hair curves as well as the complete gesture. Look at how the tips settle after the head stops ([Hair](references/hair-audit.md)). For a request for stronger sway, set [follow-through](references/hair-audit.md#stronger-follow-through) on the requested strands only. Leave it off by default. If a side ornament stretches with the temple, check its [mount and folds](references/hair-audit.md#turning-a-side-ornament).
- **Do not bake mouth opening into motions or expressions.** Apps that play the model drive the mouth from the voice through `ParamMouthOpenY`.

## Production and inspection

[Full production](references/produce.md) makes the production version and previews every gesture. [The full inspection](references/portrait.md) compares it with the references (for hair it needs `hair_roles`; see [Hair](references/hair-audit.md)). Use a new output folder every time. A rebuild compares the previous `contract.json` and stops if axes, gestures or materials disappear; do not delete gestures or materials to pass.

```sh
"$PY" -B "$SKILL/scripts/produce.py" work/ready/project.json --out work/run-01 --size 960
"$PY" -B "$SKILL/scripts/quality_gate.py" work/run-01 --source work/input/source.png \
  --sheets work/sheets --out work/qa-01
```

Give `--source` the original before transparent margins were added. For a recheck, use `produce.py --audit-run work/run-01` and the existing previews. Rebuild only when the inputs or model change. Look at `face/compare.html`, [screen edges, eye corners and fingers](references/pixel-qa.md), the sheet of hand shapes and [every gesture with physics](references/audition.md). When in doubt, show another agent (not the user) only the original, the references and the previews, and ask for the moment that bothers it most. Fix the cause and review under the same conditions. If the same breakage is still there after three rebuilds, stop fixing it and hand the model over as a "prototype", naming the breakage.

### Keep the current work ready for debugging

Use a separate working folder per character and a new `run-01`, `qa-01` pair for each revision. If the full inspection prints a [draft cleanup](references/produce.md#automatic-draft-cleanup) notice, record the decision after checking the actual previews:

- Reserve `"$PY" -B "$SKILL/scripts/retention.py" work/run-01 --keep` for a final delivery, a permanent reference or a version the user wants to preserve. It is a permanent pin. Keep all versions if the user asks to preserve the character.
- Leave a temporary comparison unmarked while it is in use. When accepting a replacement, revisit earlier trials. For each superseded draft that passed visual checks and is no longer needed for comparison, run `"$PY" -B "$SKILL/scripts/retention.py" work/run-01 --reviewed`. Leave failures, open issues and undecided versions unmarked. Never undo an existing pin.

Cleanup is on by default. On first use, tell the user at the start, together with the setup notice, that the two latest reviewed versions per character stay intact and that older reviewed drafts can lose unchanged intermediate files after 24 hours. To turn it off, set `"enabled": false` in the tool folder’s `retention.json`. Never clean by filename or delete a whole run.

## Showing the model to the user

Work through to the hand-over without stopping to show the user the reference sheets, the face trial or a first build. When you hand the model over (or a fixed version after a request), give them a page made by `"$PY" "$SKILL/scripts/viewer.py" MODEL --out work/review-01/viewer.html` ([The viewer](references/viewer.md)). They open it with a double click, choose expressions, gestures, reactions and idle loops, and adjust parameters with sliders. Do not write HTML pages of your own to show results. If the Cubism SDK for Web is not set up, tell the user how to get it, and meanwhile show the existing previews and images.

## Make the model ZIP and hand it over

[Making the model ZIP](references/edition.md) makes `work/delivery/*-model.zip` with the chosen expressions and gestures. From that ZIP, preview every gesture and reaction and the representative expression × motion pairs (every expression and every one-shot motion at least once); preview all pairs only when asked or when they may interfere ([Previews](references/audition.md)).

Hand the user the following, with where each one is:

- The model ZIP `work/delivery/*-model.zip` (the `.moc3`, `.model3.json`, textures, physics, expressions and gestures)
- The viewer `work/review-01/viewer.html` of the model ZIP, to open with a double click
- The previews in `work/review-01/` (`reel.mp4` with every gesture, `pairs/`, `first/compare.png`) and the face comparison `work/faces/`
- The production data for rebuilding (`work/ready/project.json`, `work/run-01/build/` with the split parts and the PSD)
- What was not checked and the breakage that remains. If breakage remains, call it a "prototype"

## Checking an existing model

Use [`model_package.py`](references/edition.md#existing-models) to inspect a ZIP, export folder or `.model3.json` without changing it. For repairs, make a separate ZIP and check it again. For motion problems, check [SDK loading](references/sdk.md), [playback](references/render.md) and [the affected poses](references/quality.md).

## What to read

For turns, check [hair overlaps](references/portrait.md#changing-overlaps-during-a-turn) on the measured face. On the full body, try [shoulder motion in long hair](references/hair-audit.md#hair-at-the-shoulders), [resting arms and long sleeves](references/acting-controls.md#resting-arms-and-long-sleeves) and [waistbands and hems](references/acting-controls.md#waistbands-and-hems) where the drawing supports them. These controls are optional.

**Read in the standard flow**: [five-sheets](references/five-sheets.md), [builder](references/builder.md), [layers](references/layers.md), [face-controls](references/face-controls.md), [portrait](references/portrait.md), [first-frame](references/first-frame.md), [full-rig](references/full-rig.md), [point](references/point.md), [produce](references/produce.md), [edition](references/edition.md), [audition](references/audition.md).

**Read when needed**:

- For a [NoLang ZIP, registration or video](references/nolang.md), convert a copy and validate it. For registration or video production, pass only the checked `*-nolang.zip` to NoLang Skill. Answer compatibility questions without converting.
- The face: [face-variants](references/face-variants.md) (swapping pictures by direction and expression)
- The body and arms: [neck-and-sleeve](references/neck-and-sleeve.md), [whole-body](references/whole-body.md), [digits](references/digits.md), [target](references/target.md), [acting-controls](references/acting-controls.md), [pose-to-rig](references/pose-to-rig.md)
- Gestures beyond the standard: [encore](references/encore.md), [motion](references/motion.md), [pose-sheets](references/pose-sheets.md), [pose-parts](references/pose-parts.md), [bow](references/bow.md)
- Showing the model: [viewer](references/viewer.md)
- When something breaks: [quality](references/quality.md), [axes](references/axes.md), [hair-audit](references/hair-audit.md), [strand-check](references/strand-check.md), [pixel-qa](references/pixel-qa.md), [performance-check](references/performance-check.md), [compare-grid](references/compare-grid.md), [review](references/review.md), [render](references/render.md), [sdk](references/sdk.md)
- Options: [wardrobe](references/wardrobe.md), [props](references/props.md)
