# Outfit variants

Use only when an outfit change is requested. Apply one outfit per model, and save each as a separate distribution ZIP. No parameter for switching is added.

Keep the passing build's `parts/`, `layout.json`, `project.json` and `export/`, and change the textures copied into a separate output folder. Make each new outfit from the original build every time. It uses `Pillow`, and recoloring also uses `numpy`.

## Choosing colors and patterns

Give one of the following in the outfit settings.

| kind | Color scheme |
| --- | --- |
| green | Green, with blue trim and pale gold lines |
| pink | Pale pink, with red trim and pale gold lines |
| navy | Navy, with orange-gold trim and gold lines |

```json
{"kind":"green","pattern":"diamond"}
```

With no `pattern`, the original pattern is kept; `diamond` lays a fine diamond pattern over it. The area it applies to is chosen from the registered trunk, outfit, shoulders, sleeves and hanging cloth. Check the character's layer structure, and narrow the targets with `layers` as needed. The example dyes only part of the skirt.

```json
{"kind":"pink","layers":["Dress"],"masks":{"Dress":"/path/to/dress-mask.png"}}
```

Trim is found as clearly red-violet pixels and lines as bright greenish pixels; the rest is base fabric. The standard detection keeps warm-colored skin and metal fittings. If warm-colored fabric does not change, or the skin or hair changes too, give an 8-bit grayscale PNG the same size as the original canvas in `masks` for each layer concerned. White changes and black is protected. Gray gives intermediate strength. On a layer with a mask, the mask replaces the protection by color.

## Swapping in a different outfit with the same outline

```json
{"kind":"custom","parts":{"Dress":"/path/to/Dress.png","Body":"/path/to/Body.png"}}
```

Copy the original PNGs in `parts/`, lock the transparency and draw the cloth and decorations. Use RGBA PNGs keeping the same canvas size and position as the original, without cropping. If it detects an expanded outline, a missing bit or a change in transparency of even one pixel, it stops before writing. Check shifts of the design within the same outline by eye. For requests that change the outline or overlaps, such as longer sleeves or an added jacket, design new parts and deformation and rebuild.

## Inspection

- Compare the colors of the face, hands, hair and exposed shoulders, and the borders of the collar, waist and sleeves, with the original rendering.
- At the start, peak and return of the arm-waving gesture, check that the colors and patterns of the lining and turned-back cuffs connect. Fixing only one side shows the original colors the moment the arm goes up.
- Even without drawing spilling into another texture area, the direction of the clothes and the continuity of the pattern cannot be guaranteed automatically. If something looks wrong in motion, fix the mask or the redrawn material and preview again.
