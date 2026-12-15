# Making one round trip with the same parts

Decide the intent of the motion on one grid, and design the originals you actually use so that the same lines can be followed. If image generation draws the middle and the deepest point separately, the hair strands, fingers and even the sleeve patterns tend to change. Even if each frame is attractive, swapping the split pictures all at once makes the whole body's outline jump in 1 or 2 frames. Even a short fade shows double lines.

## First make the round trip with the minimum setup

1. Choose the parts of the [references](pose-sheets.md) you adopt. Separate the greetings and expressions before and after the gesture. If an existing model's original has a raised hand, try lowering it as the gesture's preparation. If you change the idle itself, keep the pre-change version, and [check the new look by the same standard](first-frame.md) too.
2. Choose the lines that remain when the pose changes: the hair part, the bases of hair ornaments, the collar, the tip of the cuff, the fingers and so on. As a rule, follow these with the same original and the same mesh. [Split and fill in](layers.md) only the surfaces that first show in the references. Attach the original to image generation, and state the fixed viewpoint and left and right, the backs needed, what it overlaps, and the parts not to draw. Even if the output has extra other angles, you do not have to build all of them in.
3. [Decide the pivots](pose-to-rig.md). Separate the amounts moved independently, such as the forward lean of the upper body and of the head, or how far the arm goes up and the angle the wrist turns. Make the body's pivot the parent, and decide the position of the lines and the exposure of the back surfaces in the children. Eyes and mouth that hide at the back keep their expression input and are covered by the hair in front.
4. Export once, and go slowly back and forth neutral → middle → key moment → middle → neutral. See how the joints, outlines, contact points and patterns move before adding timing and sway. If it breaks in the transitions, fix the shape first. Redrawing tied to playback times or specific frames comes back at other speeds or with interruptions.
5. Where a different picture is needed, such as the front and back of the hand, use the same wrist and finger bases, and show it from a thin side-on shape or the edge of the sleeve. Zoom in on both sides of the switch, and check for doubled fingers, vanishing hands, see-through sleeves and props left behind.

## Checking again from the distribution ZIP

Record what is drawn in every frame with `--layers` of [the preview tool](render.md). The example is 2.5 seconds at 30 fps. Check the mesh IDs in the CSV, and give only parts designed to be always opaque with an unchanging draw order.

```sh
"$PY" "$SKILL/scripts/render_motion.py" "$MODEL" \
  --motion bow --fps 30 --layers --out work/round.mp4 > work/round.csv
"$PY" "$SKILL/scripts/check_layers.py" work/round.csv --frames 75 \
  --mesh ArtMeshHair ArtMeshSleeve ArtMeshHand
```

- If needed, add `--objects "$OBJ"` to the rendering command. The exit code is 0 for a pass, 1 for missing, duplicated, changed draw order or texture number, or translucency, and 2 for bad input. Check separately the parts whose display changes on purpose, such as normal blinks and lip sync.
- **Do not adopt it on a passing CSV alone.** The same mesh can still stretch, bite into other parts or fail to occlude. Judge the intent at normal speed, and look at every frame of short gestures, and zoom in around the contacts, the start of hiding and before parting for long gestures, both ways. If in doubt, change the fps and render again. Also try forced open eyes and open mouth at the deepest point, and the connection with the gestures before and after.
- For an independent review, show another agent (not the user) the original, references and previews from the delivery ZIP without your verdict. Ask it to assess the still poses and transitions separately.
