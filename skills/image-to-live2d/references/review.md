# Comparing preview frames at the same scale

It uses the skill's Python and ffmpeg. For a short local video, it puts the chosen frames and descriptions into one HTML file. Check how the video actually looks, and write in the scenes and descriptions yourself. The tool does not generate originals, render models or score automatically.

For example, if there is `work/preview.mp4`, save the following as `work/review.json`. Match the frame numbers and findings to the actual preview.

```json
{
  "title": "Greeting preview",
  "intro": "Check the fingers and the cuff in the frames before and after.",
  "footer": "Local preview. The speech is test input. Before the fix.",
  "cases": [
    {
      "video": "preview.mp4",
      "label": "Wave",
      "title": "The moment the palm turns",
      "ref": 12,
      "at": 13,
      "frames": [10, 11, 12, 13, 14, 15, 16, 17],
      "focus": [0.02, 0.4, 0.45, 0.59],
      "seen": "The spacing of the fingers widens in a single frame.",
      "cause": "The arm picture switches at the same time.",
      "fix": "Align the wrist position, and add an in-between pose where the palm turns."
    }
  ]
}
```

```sh
"$PY" "$SKILL/scripts/review_frames.py" work/review.json --out work/review.html
```

- `video` is a path relative to the JSON or an absolute path. Local mp4, mov, webm and mkv are supported. `ref` is fixed on the left, and `at` is the initial frame on the right. Both are 0-based. Include `at` in `frames`. For a switch use consecutive frames; for a long gesture narrow it to a few frames that show the change. The arrows move between the chosen frames, and the times use the video's presentation timestamps.
- `focus` is left, top, width and height as ratios of the original screen. If left out, the whole. Left and right use the same crop. Adding scenes to `cases` makes tabs to switch between. If the cause is not confirmed, write so in `cause` along with how to confirm it.
- The output is a new file name inside an existing folder. In the finished page, check each tab, the whole and the zoom, and the frames before and after. The comparison images are JPEG. For checking transparency or fine lines, also use the original PNGs and renders. The full-screen images and the video file names are embedded, so share it only with the user, and do not put it in the skill or the model ZIP.
