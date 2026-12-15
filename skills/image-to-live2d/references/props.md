# Desk props

Only when a prop is specified, a desk and the prop are shown in front of the model. The desk is fixed to the bottom edge of the canvas and stays in the same place when gestures and expressions change. Also keep a version with only the original illustration.

| Use | Example prop setting | What to check |
| --- | --- | --- |
| Online guidance | `{"kind":"laptop"}` | The top edge of the laptop and the chest, the fingertips when waving |
| Recording or streaming | `{"kind":"mic"}` | Overlaps of the stand microphone on screen left with the face, shoulders and arms |
| Presenting a chart | `{"kind":"board","image":"/path/to/slide.png"}` | The size of the text, the distance between the top of the flip board and the chin |

The flip board fits the whole image into a 16:9 frame. It supports PNG, JPEG and WebP, up to 17 million pixels. Margins are white, and the board's base color shows through transparent parts. Leaving out the image shows a sample bar chart. For videos that convey real numbers, give the actual chart. To change the contents, export a separate model from the original build.

## Notes on building it in

- For `build` in `rigpack.props.apply(build, export, option)`, give the production `build/` made by this skill. It needs `source.png`, `project.json` and `layout.json`. For `export`, give a working copy of `build/export`. It can be combined with adding expressions and gestures, and with texture changes that keep the original layout.
- It rebuilds the original deformation settings, confirms that they match the original model byte for byte, then adds the foreground part `PartDeskProp` and one 2048×2048 texture. It does not touch the face or arm deformation, the voice parameters or the motions. The original PSD stays as it is.
- The props on the desk stay still on screen. Holding one in the hand, following the fingertips or face, typing on the laptop's keys or pointing at numbers on the chart each need their own acting design.
- The placement is centered and fitted to the area below the shoulders. When the character is at the edge of the screen or moves the arms widely, check the overlaps of the face, fingertips and sleeves with the prop in the final framing. Cropping the screen to the chest can cut the prop off.
