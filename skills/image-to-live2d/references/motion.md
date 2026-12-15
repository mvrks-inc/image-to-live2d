# Making gestures from key poses

Decide the IDs that move in the existing rig, and pick the "anticipation, key moment, return" poses from the [pose references](pose-sheets.md). Fit the seconds to the lines and the reference video. The left hand, right hand, gaze and so on can move at different times. Check one gesture first.

For example, here is a `poses.json` for a light nod that lowers the face, holds a little, and returns while shaking slightly sideways. Match the signs and amplitudes of the axes to the model. A [bow](bow.md) that starts from the hips also needs the forward lean of the trunk and head and a pose with the hands put away.

```json
{
  "fps": 30,
  "loop": false,
  "poses": [
    {"t": 0,    "ParamAngleY": 0,   "ParamAngleX": 0},
    {"t": 0.35, "ParamAngleY": -10},
    {"t": 0.52, "ParamAngleY": -10, "ParamAngleX": 3},
    {"t": 1.1,  "ParamAngleY": 0,   "ParamAngleX": 0}
  ]
}
```

```sh
"$PY" "$SKILL/scripts/make_motion.py" model/avatar.model3.json poses.json model/motions/nod.motion3.json --rig rig.json
```

- Run with the skill's Python. Pass the output of [`run_probe.py --rig-out rig.json`](sdk.md#checking-loading) for the same MOC to `--rig` to verify the parameter IDs and ranges. Models without `DisplayInfo` require `--rig`. Without `--rig`, only the IDs in `DisplayInfo` are checked. Writing to lip sync or to targets reset during speech is refused, and overlaps with expressions or physics outputs give a warning.
- `t` is seconds in ascending order starting from 0. Give every ID you use at the first and the last pose. IDs left out in between interpolate between the given points before and after. For a section you want to hold, enter the same value twice. `fps` is metadata. For an Idle that loops, use `loop: true` and the same start and end values.
- The default `"interpolation": "ease"` brings the speed to 0 at each key. To give pass-through points while raising a hand, add `"interpolation": "smooth"` at the same level as `fps` in `poses.json`. For each ID, the speed before and after a middle key moving in the same direction connects. At the start and end, turnarounds and holds, the speed is 0. Both methods are constrained cubic Béziers, and actual playback also applies fades.
- Check shape swaps separately. If the palm switches in an instant, changing only the time interpolation does not solve it. Adjust the rig's in-between pose or the opacity keys, then check the swap section at the actual fps.
- It writes only new files. Set `{"Type":"nod","File":"motions/nod.motion3.json"}` in `FileReferences.Motions.Motion` of the working copy. For other motion groups, follow the model's existing structure. Keeping an existing entry with the same tag increases the candidates, so to bring out a particular piece of acting, replace that candidate.
- The default fade is 15% of the length on each side (up to 0.15 seconds). A non-negative fade given on the model3 side takes priority. Save the file formatted, and check the motion and the return in the SDK again. A one-shot plays once, and expressions are given separately.
