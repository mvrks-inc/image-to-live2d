# Contributing

## Reporting a problem

Open an issue with:

- your OS and CPU, your agent (Codex or Claude Code) and the Cubism SDK version
- for setup problems, the output of `doctor.py --compile`
- what you asked, what you expected and what happened

Redact usernames, local paths and API keys from logs. Keep `.env` and `viewer.html` private.
Do not attach illustrations or models that you are not allowed to share.

## Development setup

Put the Cubism SDK zip in your Downloads folder first, then:

```sh
git clone https://github.com/mvrks-inc/image-to-live2d.git
cd image-to-live2d
sh skills/image-to-live2d/scripts/setup.sh
```

On Windows, do this inside WSL 2 (Ubuntu), or follow [Windows PowerShell](README.en.md#windows-powershell) in the README instead.

## Running the tests

```sh
SKILL=skills/image-to-live2d
PY="$(sh "$SKILL/scripts/setup.sh" --print-home)/venv/bin/python"
export PYTHONPATH="$PWD/$SKILL/scripts"
"$PY" -B -m unittest discover -s tests -p '*test*.py'
```

`tests/test_edition.py` and `tests/test_encore.py` need a built model (`work/run-01/build` after `produce.py`):

```sh
"$PY" -B tests/test_edition.py work/run-01/build
"$PY" -B tests/test_encore.py work/run-01/build --motion present --motion point
```

## Pull requests

- Keep each pull request to one change, and write what you checked.
- If you change how models are built, install the skill into a new folder (`sh install.sh --dest /tmp/try`), build a model with it, and compare the previews with those from before the change. If expressions and gestures can be affected, preview all pairs (`audition.py --pairs`).
- Versions are pinned in `scripts/setup.sh`, `scripts/requirements.txt` and `scripts/setup.py`. When you change one, check that a model built with the new version has the same pixels and values as before. Compare builds made on the same CPU type with the same compiler; previews can differ by about one color level between CPU types and compilers.
- Find tools through `scripts/toolchain.py`. Do not call `ffmpeg`, `c++` or `pkg-config` by name.
- The skill's instructions and script messages are in English. The README and the docs are in Japanese (`*.md`) and English (`*.en.md`); change both together.
