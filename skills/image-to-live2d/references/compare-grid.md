# Comparing the AI pose references with the Live2D previews

Read the grid row by row from the top left, and choose the preview frame that matches each pose. Use the same depth or the same hand direction as the reference point; do not split the time evenly. If there is no matching pose, choose the closest frame and write down what is missing. If the reference itself turned into someone else or changed the outfit, check it against the original illustration and write only the parts you adopt.

## Input and running

It uses the skill's Python and ffmpeg. Here is an example of `work/compare.json`. `grid` and `video` are local paths relative to the JSON. Add one entry to `cases` for each gesture you compare.

```json
{
  "title": "The middle and the deepest point of a bow",
  "intro": "Using the waistline as the reference, check the tilt of the shoulders and how the top of the head shows.",
  "footer": "The preview is the model before the fix, rendered locally. The speech is test input.",
  "cases": [
    {
      "label": "Bow",
      "grid": "bow.png",
      "cols": 3,
      "rows": 2,
      "video": "preview.mp4",
      "video_box": [0, 0, 1, 1],
      "initial_cell": 4,
      "stages": [
        {
          "label": "On the way down",
          "cell": 3,
          "frame": 15,
          "seen": "The hand position is close, but the shoulder height has not changed yet.",
          "fix": "Start the forward lean from the hips, and move the wrist and cuff together."
        },
        {
          "label": "Deepest point",
          "cell": 4,
          "frame": 30,
          "seen": "In the reference the top of the head shows widely. In the preview the bangs keep their front-view shape.",
          "fix": "Fix the combination of the head's forward tilt and the trunk, and check again with the same gesture."
        }
      ]
    }
  ]
}
```

```sh
"$PY" "$SKILL/scripts/compare_grid.py" work/compare.json --out work/compare.html
```

- `grid` is a PNG or JPEG. `cols` is the number of columns and `rows` the number of rows. `cell` is 1 at the top left and 2 to its right. You can compare only the poses you adopted. `initial_cell` is the pose shown first. If left out, the first one opens.
- `video` is a short mp4, mov, webm or mkv. `frame` counts from 0 at the start. Watch out for the start offset of the preview. On the page you can check up to 2 frames before and after with the arrow keys or buttons.
- If the grid is uneven, add a range to the pose, like `"box": [0.01, 0.50, 0.32, 0.49]`. `box` is left, top, width and height as ratios of the whole grid, and `video_box` the same for the whole preview. If left out, they are the evenly split cell and the whole preview. The crops for display keep the image's aspect ratio. The absolute left-right size and position are not matched automatically. If the framing differs, evaluate against common landmarks such as the hips or shoulders.
- The output is a new HTML file inside an existing folder. Check each pose, the whole reference and the frames before and after in a browser. Fill in the pose classification and the proposed fixes yourself, and checks the speed of the motion in the original video at normal speed. Before sharing, check that it contains the whole source file of the reference, the extracted preview frames and both file names. Do not put it in the skill or the model ZIP.
