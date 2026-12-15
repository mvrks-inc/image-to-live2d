# Troubleshooting
English | [日本語](troubleshooting.md)

## Setup

| Symptom | Fix |
|---|---|
| The agent does not find the skill | Restart the agent after installing. In Codex, `codex plugin list` should list `image-to-live2d`; in Claude Code, `/plugin`. If you used `install.sh`, check that `~/.codex/skills/image-to-live2d/SKILL.md` (for Claude Code, `~/.claude/skills/image-to-live2d/SKILL.md`) exists. |
| The setup says there is no compiler | Install a [compiler](../README.en.md#requirements) and run the setup again. If you cannot install one on macOS or Linux, add `--compiler zig` to the setup. Preview frames can differ by about one color level between CPU types and compilers (Zig included). |
| `No matching distribution found for numpy…` | The Python used for the setup is too old (3.11 or earlier). Make the virtual environment again with Python 3.12 or later and run the setup again ([Windows PowerShell](../README.en.md#windows-powershell)). |
| The setup stops, saying it `runs under Rosetta` | On an Apple silicon Mac, the setup was run from a terminal running under Rosetta. Run it from a terminal without Rosetta, or with `arch -arm64 sh scripts/setup.sh`. |
| Windows cannot find g++, pkg-config or a DLL | In the PowerShell where you run the agent, put the MSYS2 UCRT64 `bin` directory first on PATH ([Windows PowerShell](../README.en.md#windows-powershell)). |
| A download in the setup fails | Behind a proxy, set `HTTPS_PROXY` before running the setup. |
| The setup cannot write to `~/.image-to-live2d` | Set `AGENT_LIVE2D_HOME` to a new folder you can write to, both when running the setup and when running the agent. |
| The viewer says it cannot load the Core or the Framework, or `viewer.py` says the SDK for Web is missing | Leave the [Cubism SDK for Web](https://www.live2d.com/en/sdk/download/web/) zip or its extracted folder in Downloads and run `sh scripts/setup.sh --web-only` (in Windows PowerShell, `& $py .\scripts\setup.py --web-only`). If you opened the page on another computer or moved the SDK, choose `live2dcubismcore.min.js` and `framework.js` (both under `web/` in the tools folder) together with the button on the page, or ask the agent to make the page again. |
| The image API line in `doctor.py` is `WARN` | You can ignore it with Codex. With other agents, create a `.env` in the working folder ([.env.example](../.env.example)). |

### `doctor.py` shows `MISSING`

| Line | Fix |
|---|---|
| `Cubism SDK for Native` | The SDK was not found. Check that the zip or its extracted folder is in Downloads, or give it with `--sdk-zip` (an extracted folder with `--sdk`), and run the setup again. |
| `SDK Framework` | The folder given with `--sdk` is not the top of the SDK (the folder with `Framework` and `Core`). |
| `Core library` | No Core for your OS was found. Give it with the `CUBISM_CORE` environment variable: `.dylib` on macOS, `.so` on Linux and WSL 2, `.dll` on Windows. A `.a` cannot be used. |
| `Loading Core`, `Linking with Core` | Check that your OS and CPU match the SDK's Core. If macOS says the developer cannot be verified, allow it in System Settings → Privacy & Security. |
| `Building the Framework` | The SDK's Framework does not build. Use the checked version (SDK 5-r.5), or open an issue with the SDK version. |

If `csmGetParameterRepeats` or a similar name is not found during a preview, the Framework and the Core versions do not match. Use the pair from the same zip.

## Results

| Symptom | Example of what to ask |
|---|---|
| It looks like a different person from the original even before it moves | "Put the model before it moves next to the original, and match the positions of the eyes, nose and mouth and the hair ornaments again. Leave the gestures until this is fixed." |
| Only the arm moves and the body is stiff | "When the arm goes up, have the shoulders, chest and hips follow a little, slightly later." |
| The arm stays straight when waving | "When waving, bend the elbow and wave from the forearm." |
| The hand shape switches in an instant | "Put an in-between shape before and after the hand shape changes, and keep the wrist position the same." |
| A finger is missing, or the number of fingers is wrong | "The little finger is cut off. Zoom in on the sheet of hand shapes, and check and fix the fingers of every hand shape." |
| The face looks flat when it turns sideways | "Put the angle references next to the actual face, and match the width of the far eye and how the cheek shows." |
| The hair sways like a board | "Split the hair into strands and sway them. Also show how it settles after the head stops." |
| The mouth opens on its own, or it cannot talk while smiling | "Check whether the expressions and gestures contain mouth opening." |
| The bow breaks | A bow is not included as standard. We suggest making it a shallow bow or leaving it out. |

## Using the model in NoLang

| Symptom | Fix |
|---|---|
| Expressions or gestures do not appear | Check that you registered the [converted ZIP](getting-started.en.md#7-make-a-video-with-nolang) (`*-nolang.zip`). If needed, ask the agent to check the ZIP for NoLang compatibility without changing it. |
| It looks different in the preview and in NoLang | The previews are a simple CPU rendering. Show the agent a video made in NoLang and have it look into the cause. |
| The upload fails | Use the converted ZIP without extracting it. For a large file, ask the agent which assets take up the most space. |
