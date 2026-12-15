# Setting up the SDK, and checking loading and motion

## Setting up the SDK

Previews and motion checks need the Live2D Cubism SDK for Native (5 series). It is not included in this skill. The user reads the license agreement on [the official download page](https://www.live2d.com/en/sdk/download/native/), accepts it and downloads the zip themselves; do not download it for them.

- To find the tool folder, run `sh "$SKILL/scripts/setup.sh" --print-home` (Windows PowerShell: `python .\scripts\setup.py --print-home`). Setup honors `AGENT_LIVE2D_HOME` and otherwise uses `~/.image-to-live2d`.
- `sh "$SKILL/scripts/setup.sh"` reuses a configured SDK. Otherwise it looks in `~/Downloads` for a single `CubismSdkForNative-*.zip` or the folder it was extracted into (the zip if both are there), extracts or copies it into `sdk/` in the tool folder and records the SDK and Core in `config.json`. Use `--sdk-zip PATH` to choose a specific zip or `--sdk DIR` for an extracted SDK (the folder containing `Framework/src` and `Core/include`). The original zip or folder stays on your computer.
- The Core is the shared library for the OS and CPU, picked as in the SDK's `Core/README.md`: `Core/dll/macos/libLive2DCubismCore.dylib` on macOS, `Core/dll/linux/x86_64/libLive2DCubismCore.so` on Linux x86_64 (including WSL 2), `Core/dll/windows/x86_64/Live2DCubismCore.dll` on Windows x64, `Core/dll/experimental/linux/arm64/` on Linux arm64 (experimental). A static library (`.a`) cannot be used: the hand and axis checks of full production load the Core from Python.
- Every script uses the recorded SDK and Core unless given `--sdk DIR --core FILE` (or the environment variables `CUBISM_SDK` and `CUBISM_CORE`).
- `"$PY" "$SKILL/scripts/doctor.py" --compile` checks up to building and loading the Core, and builds the SDK's Framework with the same sources as the previews (`framework_units` in `scripts/run_probe.py`); if this SDK's Framework needs a source the skill does not compile, it names the undefined symbols. Compiling and running are done entirely inside a temporary folder, with the compiler setup installed.

## Windows

In WSL 2 pass the Windows download to `sh "$SKILL/scripts/setup.sh" --sdk-zip "/mnt/c/Users/YOUR_NAME/Downloads/CubismSdkForNative-5-r.5.zip"`. Use the Linux Core.

On native Windows 11 x64 use Python 3.12 or later (x64) and MSYS2 UCRT64. Install `mingw-w64-ucrt-x86_64-{gcc,pkgconf,libpng,cairo}` with `pacman -S --needed` in the UCRT64 terminal. In PowerShell, run these commands from this skill's directory after the user downloads the SDK. Adjust the MSYS2 path as needed.

```powershell
$env:PYTHONUTF8 = "1"
$env:Path = "C:\msys64\ucrt64\bin;$env:Path"
$venv = Join-Path (python .\scripts\setup.py --print-home) "venv"
python -m venv $venv
$py = Join-Path $venv "Scripts\python.exe"
& $py -m pip install --only-binary=:all: --require-hashes -r .\scripts\requirements.txt
& $py .\scripts\setup.py
```

Keep the PATH and UTF-8 settings for later sessions. For example, run `& $py .\scripts\doctor.py --compile`. The setup accepts `--sdk-zip PATH` and `--sdk DIR`.

## Checking loading

Check the final ZIP statically and extract it into a new directory with `"$PY" "$SKILL/scripts/model_package.py" "$ZIP" --stage work/sdk-test`, and give the `.model3.json` in it. Do not mix it up with a file of the same name in production. Even before making the first motion, you can get the rig's real values from the exported model.

`SKILL` is this skill's folder, `PY` the Python setup installed, and `MODEL` the extracted `.model3.json`.

```sh
"$PY" "$SKILL/scripts/run_probe.py" "$MODEL" \
  --rig-out work/rig.json --events-out work/events.json > work/sdk.log 2>&1
```

Check the exit code before reading the log. `--rig-out` is optional. On success, it saves to a new file each `id / minimum / maximum / default` of the `parameters` actually read from the model. Pass the same model's table to `--rig` of `make_motion.py` next. After re-exporting, take it again under another name.

- Use an SDK and Core combination that matches the target OS, CPU and model format.
- If you have a Framework build verified locally, you can add `--objects "$OBJ"` against the same headers and Core. `OBJ` is a directory with `CubismMotion.o` and so on laid out flat.
- Unresolved symbols such as `csmGetParameterRepeats` or `csmGetOffscreenCount` suggest a different SDK generation. If there is no matching combination, record that the SDK check was not done.

## How to read it

- For a two-arm model with all default gestures and expressions, `RESULT expressions=12/12 motions=25/25` means the 12 expressions loaded and the 25 entries (23 one-shots and 2 idles) could each be evaluated alone. The denominator is the number of reference entries in that model, counted separately from the number of kinds of tags. 0/0 means there was nothing to test for that feature.
- `PLAY` is the minimum and maximum of the real parameters evaluated over one cycle per file at about 30 Hz, based on the initial pose. Check that the intended IDs moved. `WARN:no-varying-parameters` also appears for acting that is a constant pose or only part opacity. If unexpected, check the IDs, keys and fades. A single clip over 1 hour is outside the checking tool's scope.
- `visible` is the number of meshes that became visible at least once. `moved` is the number whose vertices moved while visible from the pose where they first appeared, and `maxShift` the largest movement (model coordinates). `faded` is the number whose opacity changed, and `maxAlphaRange` the largest range of change including while hidden. Changes of 0.000001 or less are not counted. `WARN:no-visible-mesh-change` is a warning that nothing moved; non-finite coordinates or opacity fail the check. Check on-screen appearance and masks by rendering.
- `FAIL ... motion parse / consistency` is a failure of loading or of the consistency check. Old parsers fail to load on a closing bracket right after a number, even with a line break at the end of the file. Format inside the arrays too, make a separate ZIP and check again under the same conditions.
- This check covers MOC consistency, loading normal expressions and playing motions alone. Check texture rendering, composition with expressions and physics, and playback in the app that will use the model separately.

You can check the actual picture with [local previews](render.md). It can make a PNG of the key moment, and also take out the coordinates of a point followed on the same mesh from the initial pose.

## Narrowing down where to go back, frame by frame

The optional `--events-out` saves the measurements of each gesture in `clips` in JSON. For example, to check the switch points of the wave:

```sh
"$PY" - <<'PY'
import json
from pathlib import Path
for clip in json.loads(Path("work/events.json").read_text(encoding="utf-8"))["clips"]:
    if "wave" in clip["file"].lower():
        for key in ("opacity", "draw_order", "movement", "visibility", "reversed_triangles"):
            print(key, clip[key][:5])
PY
```

`frame` is the 0-based sample number within the gesture alone. `seconds` is seconds from the start of the gesture, and a neighboring difference shows the time after the change. Taking the preview's start offset, playback speed and fps into account, check a few frames before and after that time. The measurement is evenly spaced near 30 Hz, so it does not always match the preview's frame numbers.

| Item | Candidates per mesh ID and how to read them |
|---|---|
| `movement` | The movement of the vertex that moved most between 2 consecutive visible frames. `delta` is in model coordinates, and `canvas_width_pct` is % of the model's canvas width. It also includes intended motion such as a fast arm swing. |
| `opacity` | The largest difference in opacity between neighbors. For hands, eyes and so on where one part goes 1→0 and another 0→1 at the same time, check the continuity of the outline before and after the switch. |
| `visibility` / `draw_order` | Changes in visibility and draw order. For sections where either side is visible, it records up to the first 4 per ID and item. `changes` is the total number of changes. Look at the actual front-back order overlaid with surrounding parts such as the cuff. |
| `reversed_triangles` | The moment with the most triangles facing opposite to when each first became visible with area. `texture` is the 0-based texture number, and `bounds_xyxy` the top-left and bottom-right of the area, normalized from 0 to 1 with the origin at the top left. Multiply by the PNG's width and height, and check whether it is an area hidden by transparent margins or masks, or bites into the picture. |

For ties, the time of the largest change is the first one. Differences in movement and opacity of 0.000001 or less are left out. Transparent margins of meshes are included in the measurement. Do not judge naturalness by the number of candidates or flips alone. Smooth breakage, such as the face and hair sinking together as one sheet, is found separately by comparing images of neutral, middle, deepest and return.
