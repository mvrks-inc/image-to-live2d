# Splitting the illustration into movable parts

Cut the visible surfaces out of the adopted original. Use paths and shapes for the borders of the cuts, and carry over the shading of the iris, the reflected light, the eyelid lines and the hair strands from the original. Draw in only the backs that are first exposed by motion and the surfaces missing in the [pose references](pose-sheets.md). If there is a split PSD, carry over the usable layers.

## Split per parent, and check by moving

Split down to units that move independently: head → face → eyes, head → bangs → overlapping strands, arm → sleeve and hand → fingers. At each stage, replace the parent with its children and [overlay them again at full size](first-frame.md). Then hide one of the children in front. If the edge of the iris or the reflection remains on the white, the same hair tip shows on the root side, or the next finger comes along, remove the duplicate in that branch and fill in the underpaint.

If filling wide hidden surfaces or the continuation of a pattern with shapes leaves a seam, do not repeat the same cut; generate or paint the needed surface referring to that parent's picture. Align it with the original on the visible side before going on to the next branch.

With [references](five-sheets.md) at the same scale and the real model, compare the white with the gaze moved, half-closed and closed eyes, open lips, and the armpits and back hair that show when a hand is raised. Partway through a head shake with physics, zoom in on the eye corners and temples, and look for a cut edge that shows for an instant behind lagging hair. For the fingers, show the palm and each finger alone and bend them. Record the filled surfaces and the breakage that remains.

## Cutting within a layer

In `cuts`, put a child after its parent. The path uses the original canvas coordinates. Only that parent's pixels are available, so a curl crossing a sleeve cannot take the sleeve with it.

```json
[
  {"name":"Tail","path":"M40 25 Q120 80 62 170 L20 140 Z"},
  {"name":"Curl","parent":"Tail","path":"M18 100 Q68 144 80 93 L88 163 L15 164 Z","under":5}
]
```

The parent keeps the rest of its drawing. Add both to `order`, back to front. Children can have children. Siblings are cut front to back after the main cuts and supplied PNGs. In a full build, inlays on the parent are included. For a child, `under` extends the surrounding paint by 0–100 px (default 3). Use the overlap for narrow seams and paint larger hidden areas in the source layer. When using `--parts`, supply all layers already separated.

## Splitting parts with image generation

Check whether the existing split materials are enough. If new generation is needed, use your built-in image generation or `imagegen.py`.

- Whether it can return transparent PNGs, and several at once, differs by means of image generation. Check the format in the documentation of the means you use (for example, [Google's documentation on transparent images and layer splitting](https://docs.cloud.google.com/gemini/platform/models/capabilities/transparent-images)). Output PNG, around 2K, with the aspect ratio matched to the original.
- Regenerating the face, skin and clothes surfaces already drawn in the original separately can leave lines and colors that do not match even when recomposited. Fix the parts that can be kept from the original first, and draw the continuation of the border only on the side being filled.
- If it cannot return several independent PNGs, fix the same parent, generate only the needed part and check its position. Do not take a generated overview image as split materials as it is. On a timeout, check the saved output and the processing status.

## An example instruction for image generation

Fix the front head together with its margins. Tell the screen's left and right apart from the character's own left and right. In the next example, 4 pictures with the white background removed are used from the back. Adjust the number and the parts to the art style.

> Split this head illustration into 5 PNG images on the same canvas. In every image, keep the original aspect ratio, margins, coordinates, orientation, outline, colors and line width. Do not crop, move, scale or flip after cutting out. Image 1 is a plain white background only. Image 2 is the back hair, image 3 the face including the ears and neck, image 4 the side hair and hair ornaments, and image 5 the bangs and thin loose strands. Images 2 to 5 contain only their parts as transparent RGBA, from back to front. Naturally fill in only the forehead and the backs of strands that show when the hair moves. Overlaid, they must make the original picture. No overview image, labels, text, checkerboard or white edges.

**For the next split, input only the checked parent PNG.** Replace the parts in the instruction above as follows, and add "Do not draw parts that are not in the parent image. Keep the same full frame as the parent image."

| Parent | 4 transparent pictures from back to front | What to look at before moving |
|---|---|---|
| Face | Skin, ears, nose and neck; both eyes; eyebrows; mouth | No afterimage on the skin when the eyebrows or eyes are removed |
| Both eyes | White, iris and pupil, reflected light, eyelids and lashes | Does the circle continue behind the eyelid? Check the gaze before making left and right independent |
| Bangs | Roots, screen left, screen right, center and loose strands | Duplicates of the center strand, the border with the top of the head. Decide borders at the valleys between strands |
| Side hair | Screen left, screen right, stray strands, ornaments | The hidden length, the connection between the roots and the ornaments |

Recomposite each stage without the white background and compare with the parent. Showing parent and children at the same time looks doubled. Save the parent's file separately, and replace the parent's position with the adopted children. The teeth and tongue needed for mouth opening cannot always be restored automatically from a closed mouth. Use an open variant, and make the mouth cavity, tongue, teeth, upper and lower lips, gloss and so on as needed. When the number of layers, transparency or positions of the result differ, keep the result and review only the unusable parts.

## Checking locally and putting it into a PSD

Run the following in the working folder with the skill's Python (`PY`, see "Check first" in SKILL.md). First set `SKILL` to this skill's directory.

```sh
"$PY" "$SKILL/scripts/layers.py" --source work/input/head.png --out work/check-head \
  "BackHair=work/head/01.png" "Face=work/head/02.png" "SideHair=work/head/03.png" "Bangs=work/head/04.png"

"$PY" "$SKILL/scripts/layers.py" --source work/head/02.png --out work/check-face \
  "Skin=work/face/01.png" "Eyes=work/face/02.png" "Brows=work/face/03.png" "Mouth=work/face/04.png"

# Example of bringing the color back to split eyes from a parent with the reflection already cut out
"$PY" "$SKILL/scripts/layers.py" --source work/eye/without-glint.png --out work/restored \
  --inside White --retain Iris --retain Pupil --retain Lower --retain Lash \
  White=work/eye/white.png Iris=work/eye/iris.png Pupil=work/eye/pupil.png Lower=work/eye/lower.png Lash=work/eye/lash.png
```

Each argument is `<layer name>=<file>`. Make the names unique and pass them from the back. Assign the numbers after opening the generated results and checking the parts. Do not pass the white background. For the output, choose an unused name inside an existing parent directory. To put everything together, replace "Face" in the first command with the 4 arguments Skin, Eyes, Brows and Mouth from the second line. Replace the other branches the same way.

- The original and all layers are PNGs with transparent margins, 8 bits or less per channel. If the sizes of the layers do not match, it stops. Output again from source data that can restore the shared canvas position. Stretching each part separately loses the position.
- **Fine lines and reflections that move independently** are cut out of the parent first, and the next layer is made from the surface with them removed. For a small reflection, put in the [cut settings](builder.md) `cuts` the rest of everything (`path: "*"`), then the reflection's outline (`under: "x"` or `"y"`), in that order. Fill in the back from the direction the pupil's color continues, and use the reflection as an independent `glint`.
- **If colors are lost**, match the outlines, then bring back the parent's colors with `--retain`. For each pixel it corrects the one layer that contributes half or more, and outputs only the PNGs of the given layers. Transparency and backs are kept. Pixels hidden under layers in front that are not given are not touched, so pass the hair and decorations too if they show in the parent. `--inside` limits it to the area where the given layer's alpha is 128 or more. Apply the output in `files`, and shift it to check for afterimages.
- Only for comparison with an original of a different size, if the margins and composition match and the relative difference in aspect ratio is within 0.2%, `--normalized-reference` refers to the original with nearest-neighbor sampling. The PSD keeps the layers' size. When bringing back colors, align at full size.
- `layers.psd` is a flat layer structure with normal blending. It rereads the bytes it writes and checks the order, names, positions and RGBA pixels of each layer. Clipping, deformation and the rig are set in later steps.
- `report.json` saves the SHA-256 of the original and each layer, the areas based on transparency, warnings and the comparison results. `silhouetteIoU` is how well the outline areas over 50% opacity match; closer to 1 is better. `meanPremultipliedError` is the error of color and opacity with transparency taken into account; closer to 0 is better. `highErrorPixels` is the number of pixels whose mean error exceeds 0.14. These are guides to decide where to look again. Even when the outlines match, the eyes and mouth can be off, so overlay with the original at 1:1, hide parts and check for duplicates, holes and white edges.
