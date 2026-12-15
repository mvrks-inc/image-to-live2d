# Showing the model in the viewer

When you hand the user a model (the final hand-over, or a fixed version after a request), give them a viewer page made by `viewer.py`. Do not stop partway through the work to show one. Do not write HTML pages of your own for this; the viewer is the same every time and costs no tokens to write.

The previews (`reel.mp4`, `pairs/`, `first/compare.png`, `faces/`) stay: they are your own checks and the record of what was verified. The viewer is for the user to look around the model freely.

## Making the page

```sh
"$PY" "$SKILL/scripts/viewer.py" work/delivery/NAME-model.zip --out work/review-01/viewer.html
```

- The input is a model ZIP, a `.model3.json`, or a folder with one `.model3.json` (for example the head-only trial's model). It reads only the files the `.model3.json` points to.
- The output is a new HTML file; it does not overwrite. Tell the user its path and that it opens with a double click. A standard model makes a page of about 20 MB.
- The page embeds the `.moc3`, textures, expressions, gestures, physics and display info, compressed. It shows the user's model, so share it only with the user, and do not put it into the model ZIP or the skill.
- `--title` sets the name shown in the page.

## What the user can do in it

- Choose an expression and an idle loop, then play a gesture or a reaction. The four button groups are **Expressions**, **Gestures**, **Reactions** and **Idle**. All supported [short reactions](reactions.md) appear together and wrap to fit the available width.
- The viewer lists every expression and motion in the `.model3.json`, including added ones and other motion groups. Buttons use the model’s `Label` declarations first, then the standard tags. Otherwise, the viewer uses the expression `Name` or the motion tag, falling back to the file name if needed. Number keys (1, 2, … 0) select expressions, starting with the normal face. Gestures and reactions share the letter keys (Q, W, E, …). Buttons without a key still work by clicking.
- Pressing a chosen button or its key again turns it off: an expression goes back to the normal face, an idle goes back to **None**, and a gesture or reaction that is playing or paused stops where it is and the chosen idle (or none) continues. Each group turns off on its own. A gesture or reaction that has finished plays again. Holding a key down switches nothing more than one press does.
- Pause, slow down (0.25× / 0.5×) or drag the time bar to any moment of the last gesture or reaction. Dragging replays it from the start so physics matches normal playback.
- Move the head and gaze with the two pads and the common parameters with named sliders, grouped as face, eyes and mouth, body and hair (only the IDs the model has). Every parameter, including added ones, is under "All parameters", named from the `.cdi3.json` when it has names. A moved control stays fixed (as `--set` in the previews does) until it is double-clicked; "Reset all" releases all of them. The ID shows when the pointer is on a control.
- The viewer opens on the upper body. Switch to the face or full body with the framing buttons. Scroll to zoom and drag to move the view.
- Toggle sway (physics), automatic blinking and a rough talking mouth (independent of audio).

The viewer opens in Japanese if the browser's preferred language is Japanese, and in English otherwise. Switch between **日本語** and **EN** in the header while the model is playing. To open the page in a specific language, append `#lang=ja` or `#lang=en` to its address. A query parameter (`?lang=ja` or `?lang=en`) takes precedence over the fragment.

Changes last until you reload the page. The viewer never saves changes to the model.

## The Cubism SDK for Web

The page plays the model with the user's own Cubism SDK for Web: its Core (`live2dcubismcore.min.js`) and its Framework, which setup builds into one script (`framework.js`). The Framework does all the playing and drawing (motions, expressions, eye blink, physics, pose and rendering); the page only adds the controls. Neither the Core nor the Framework is included in this skill or copied into the page; the page loads both from the user's computer.

- The user downloads the Cubism SDK for Web zip from [Live2D's page](https://www.live2d.com/en/sdk/download/web/), accepting the license there. Never download it for them. Only the viewer needs it; production and previews do not.
- `sh "$SKILL/scripts/setup.sh" --web-only` reuses the configured Web SDK or looks in `~/Downloads` for a single `CubismSdkForWeb-*.zip` or the folder it was extracted into (the zip if both are there). Use `--web-sdk-zip PATH` to select a specific zip. It copies the Core and its license notes into `web/` in the [tool folder](sdk.md#setting-up-the-sdk), and builds the zip's `Framework/src` and `Framework/Shaders` into `framework.js` there with esbuild (installed into the skill's Python on first use, pinned with hashes in `scripts/requirements-web.txt`: a 5 MB download, about 11 MB installed). It records both in `config.json` (`web_core`, `web_framework`). The rest of the zip is not kept. A full setup also does this when the zip is there. On native Windows run `"$PY" scripts/setup.py --web-only`.
- `viewer.py --core PATH --framework PATH` (or the environment variables `CUBISM_WEB_CORE` and `CUBISM_WEB_FRAMEWORK`) uses other copies.
- The viewer is written for the Cubism 5 SDK for Web and works with 5-r.5 (Core 6.0.1). Prefer the same release as the SDK for Native. If the page says the `.moc3` is newer than the Core, the user needs a newer SDK for Web.

If `viewer.py` says the SDK for Web is not set up, do not ask for it during the work. In the hand-over, show the existing previews (`first/compare.png`, `reel.mp4`, `pairs/`, `faces/`) and tell the user how to get the SDK. Do not write a page instead. Run the setup above once the zip is there.

If the page says it cannot load the Core or the Framework (for example it was opened on another computer, or the folder moved), the user can choose `live2dcubismcore.min.js` and `framework.js` together with the button on the page, or you make the page again after setup.

## How it differs from the previews

- The previews use the Cubism SDK for Native with the skill's own CPU renderer; the viewer uses the Cubism Web Framework and WebGL. Texture filtering and edges differ slightly. The Framework's own rules apply to expression changes (fading between expressions) and to gestures fading into and out of the idle loop.
- Automatic blinking is the Framework's eye blink; the talking mouth is a rough wave, not from audio. User data events and sounds are not played.
- Judge breakage with the previews and their checks, and with the app that will use the model. When the viewer and a preview disagree, trust the preview and report what you saw.
- Use a current Chrome, Edge, Safari or Firefox.
