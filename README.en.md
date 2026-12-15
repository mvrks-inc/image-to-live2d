# image-to-live2d
English | [日本語](README.md)

An unofficial skill for AI agents such as Codex and Claude Code that builds a Live2D® model from a single character illustration.

https://github.com/user-attachments/assets/adaa9ba6-8b47-4133-812c-45987e32e511

> [!NOTE]
> This skill is currently in preview. Results vary depending on the illustration, and some expressions or movements may look unnatural. We'll continue to improve quality and stability.

## Features

The skill splits the illustration into parts, paints in what was hidden, and sets up face turns, arm and finger movements, hair sway, lip sync and blinking. Available expressions, gestures and reactions depend on the model.

| Category | Default set | Examples |
| --- | --- | --- |
| Expressions | Up to 12 | Smile, surprise, thinking, teary eyes |
| [Gestures](skills/image-to-live2d/references/encore.md) | Up to 9 | A wave with a smile, a peace sign, a thumbs-up with a wink |
| [Reactions](skills/image-to-live2d/references/reactions.md) | Up to 12 | Eyes lighting up, a double take, a burst of laughter |
| Idle | 2 loops | Speaking, listening |

The model in the video above has extra expressions and gestures. You can ask for a nod, a head shake, a head tilt or a shrug.

The skill exports the model in Cubism runtime format.

## Requirements

- macOS, Linux (glibc) or Windows 11 (PowerShell or WSL 2). Checked on macOS (Apple silicon) and Linux (x86_64). In Windows 11 (x64) PowerShell, the setup and the previews have been checked. The setup also supports Intel Macs and Linux (arm64), but they have not been checked. Linux with musl (Alpine and others) does not work.
- Codex, with GPT-6.3 Astra or a model at least as capable. Other agents such as Claude Code also work, but the quality may be lower.
- A C++17 compiler (Xcode Command Line Tools on macOS, `build-essential` or similar on Linux, MSYS2 UCRT64 in Windows PowerShell). The skill compiles C++ programs on the spot when it builds a model and when it makes previews.
- In Windows PowerShell, Python 3.12 or later (x64). On macOS, Linux and WSL 2 the setup installs Python itself.
- On Linux and WSL 2, curl or wget (the setup uses it to download Python and other tools)
- [Live2D Cubism SDK for Native](https://www.live2d.com/en/sdk/download/native/)
- (Only for the viewer) [Live2D Cubism SDK for Web](https://www.live2d.com/en/sdk/download/web/). The viewer, which plays the result in a browser, uses its Core and Framework. Without it, building models and preview videos still work.
- Image generation (nothing more is needed with agents that have it built in, such as Codex; otherwise an OpenAI or Gemini API key, or reference sheets made with an image generator you have)

## Installation

### 1. Install the skill

**Claude Code** (one line in a terminal)

```
claude plugin install image-to-live2d --marketplace mvrks-inc/image-to-live2d
```

Inside Claude Code you can also use `/plugin marketplace add mvrks-inc/image-to-live2d` and `/plugin install image-to-live2d@image-to-live2d`.

**Codex**

```
codex plugin marketplace add mvrks-inc/image-to-live2d
codex plugin add image-to-live2d@image-to-live2d
```

You can also use `/plugins` → Add Marketplace inside Codex. Restart after installing (in Claude Code, `/reload-plugins` also works).

**Other agents**: clone this repository, run `sh install.sh --dest <skills folder>` and restart.

### 2. Download the Cubism SDK

Accept the license agreement on the [download page](https://www.live2d.com/en/sdk/download/native/), download the SDK, and leave it in your Downloads folder, either as the zip or as the folder it was extracted into (Safari on a Mac extracts it automatically).

To use the viewer, leave the [Cubism SDK for Web](https://www.live2d.com/en/sdk/download/web/) in Downloads the same way. The setup (`sh scripts/setup.sh --web-only`) takes its Core (`live2dcubismcore.min.js`) into the tools folder and builds its Framework into JavaScript there (it installs esbuild for this: a 5 MB download, about 11 MB installed). Neither the Core nor the Framework is put into the skill or the viewer page; the page loads them from there.

### 3. Set up image generation

The skill uses image generation to make the five reference sheets, and an A-pose picture when the illustration is not a full body standing with the hands down.

- Agents with built-in image generation, such as Codex, need no setup.
- With other agents, create a `.env` in the folder where you make the model and set `OPENAI_API_KEY` or `GEMINI_API_KEY` ([.env.example](.env.example)). Each generated image is billed by the provider.
- Without an API key, you can also make the reference sheets with an image generator you have (ChatGPT or another one, not only OpenAI or Gemini) and give them to the agent.

The first time you ask for a model, the agent runs the setup script, which installs Python and the libraries it needs into the tools folder. Its default location is `~/.image-to-live2d`.

To uninstall, remove the skill and then delete the tools folder. To check its location first, run `sh scripts/setup.sh --print-home` (or `python .\scripts\setup.py --print-home` in Windows PowerShell) from the skill folder.

```sh
claude plugin uninstall image-to-live2d@image-to-live2d    # Claude Code
codex plugin remove image-to-live2d@image-to-live2d        # Codex
sh install.sh --uninstall    # if you used install.sh (give the same --dest if you installed with one)
rm -rf ~/.image-to-live2d    # only if you use the default location
```

In WSL 2 (Ubuntu) on Windows, the steps are the same as on Linux.

### Windows PowerShell

In PowerShell, run the setup yourself before you ask the agent.

1. Install Python 3.12 or later (x64) and [MSYS2](https://www.msys2.org/), and run `pacman -S --needed mingw-w64-ucrt-x86_64-{gcc,pkgconf,libpng,cairo}` in the MSYS2 UCRT64 terminal.
2. In PowerShell, go to the installed skill folder and run the setup. The folder is `~\.codex\plugins\cache\image-to-live2d\image-to-live2d\<version>\skills\image-to-live2d` for Codex, and the same place under `~\.claude\` for Claude Code (`<version>` changes with the installed version). Change `C:\msys64` to where you installed MSYS2.

   ```powershell
   $env:PYTHONUTF8 = "1"
   $env:Path = "C:\msys64\ucrt64\bin;$env:Path"
   $venv = Join-Path (python .\scripts\setup.py --print-home) "venv"
   python -m venv $venv
   $py = Join-Path $venv "Scripts\python.exe"
   & $py -m pip install --only-binary=:all: --require-hashes -r .\scripts\requirements.txt
   & $py .\scripts\setup.py
   ```

In the PowerShell where you run the agent, set the first two lines (`PYTHONUTF8` and `Path`) every time. You can give the SDK to `setup.py` with `--sdk-zip` or `--sdk`.

## Usage

Put the illustration in a working folder, open your agent there, and ask:

> Use the image-to-live2d skill to turn `chara.png` into a Live2D model.

The agent works through to the end without stopping, checking the reference pictures, the face preview and the full model itself, and hands you the model, the viewer and the previews. After you get them, ask for changes such as "Lower the wave a little."

Illustrations that work best face nearly front, show the full body, have both eyes open, and have a transparent or plain background. When the picture is not a full body standing with the hands down, the agent first redraws it as an A-pose picture with the same character and style. See [Your first model](docs/getting-started.en.md).

## Output

`work/delivery/*-model.zip` holds the Cubism runtime files (`.moc3`, `.model3.json`, textures, physics, `.exp3.json` and `.motion3.json`). The preview videos are in `work/review-01/`.

Double-click `work/review-01/viewer.html` to open the viewer in your browser. Select **日本語** or **EN** at the top to switch languages. Use the buttons to choose expressions, gestures, reactions and idle loops, and the sliders to adjust parameters. Press a chosen button (or its key) again to turn it off: the expression goes back to the normal face, the idle to None, and a gesture or reaction that is playing or paused stops there and the chosen idle continues. A finished gesture or reaction plays again when pressed. The viewer requires the Cubism SDK for Web and does not save changes. It contains your model, so do not share it.

The head, eyes, mouth, body and breathing use Cubism's standard parameter IDs, and mouth sync and blinking are declared in the `LipSync` and `EyeBlink` groups of the `.model3.json`.

### Automatic draft cleanup

By default, the two latest visually reviewed versions of each character stay intact. Once a draft has been marked disposable for 24 hours, the next successful build or draft review for that character in the same work folder can permanently remove intermediate files from older drafts. Original art, PSDs, model ZIPs and delivery previews stay intact.

To keep all versions, set `"enabled": false` in `retention.json` in the tools folder. If the file is missing, create it with `{"enabled": false}`. See [how to protect individual versions](skills/image-to-live2d/references/produce.md#automatic-draft-cleanup).

## Make a video with your character in NoLang

[NoLang](https://no-lang.com/?utm_source=github&utm_medium=referral&utm_campaign=image-to-live2d) is an AI service that turns text into videos. You can use your Live2D character to make videos like this quiz in Japanese.

https://github.com/user-attachments/assets/f1e55ccb-9efb-4378-977f-defa594ba93c

You can choose expressions and gestures for each line. For example, have your character point to the moon when asking the question and smile when giving the answer.

### Ask your agent to make the video

Install [NoLang Skill](https://no-lang.com/plugin?utm_source=github&utm_medium=referral&utm_campaign=image-to-live2d), then ask the same agent that built your model to register the character and make the video.

> Register this character in NoLang and make a quiz video about the phases of the moon.

### Make the video in the web app

Ask your agent to export the model.

> I want to use this character in NoLang. Export a ZIP for NoLang.

On your computer, open [NoLang’s character creation page](https://no-lang.com/char?utm_source=github&utm_medium=referral&utm_campaign=image-to-live2d) and upload `*-nolang.zip` without unzipping it. Once you save your character, you can start making your video.

[See the steps for both options](docs/getting-started.en.md#7-make-a-video-with-nolang).

## Limitations

- Side views, back views, seated poses, hidden hands, long hanging sleeves and lots of fine decoration make the results vary.

## Documentation

- [Your first model](docs/getting-started.en.md)
- [Troubleshooting](docs/troubleshooting.en.md)

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).

## For AI agents

When a user asks you to install this skill, use the commands under [Installation](#installation). Ask the user to download the Cubism SDK zip themselves (and the SDK for Web zip, for the viewer). Afterward, tell them to start a new session.

## License

[Apache License 2.0](LICENSE)
