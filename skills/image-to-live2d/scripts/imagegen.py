#!/usr/bin/env python3
"""Make one image from a prompt and attached images with an image API. Python 3.10+, stdlib only.

For agents without built-in image generation (Claude Code and others). Codex can use its
built-in image generation instead. The key is read from the environment or from a `.env`
file (see `.env.example` at the root of this repository):

  OPENAI_API_KEY=...        # OpenAI Image API (images/edits)
  GEMINI_API_KEY=...        # Gemini API (generateContent with an image model)

  python3 imagegen.py --check
  python3 imagegen.py --image work/input/source.png --prompt-file work/sheets/angles.txt \\
      --out work/sheets/angles.png
  python3 imagegen.py --image work/input/original.png --image assets/a-pose.png \\
      --prompt-file assets/a-pose.txt --size 1024x1536 --out work/input/a-pose-1.png

Images are attached in the order given. Give the character first, as the only reference for
the character and style, and then any guide, such as the A-pose for the pose only.

Only the provider's official endpoint is supported. Each call is billed by the provider.
Next to the output it writes `<name>.json` with the provider, model, prompt and the
SHA-256 of the inputs (never the key).
"""
import argparse
import base64
from contextlib import contextmanager
import hashlib
import io
import json
import mimetypes
import os
from pathlib import Path
import sys
import urllib.error
import urllib.request
import uuid

PROVIDERS = {
    "openai": dict(key="OPENAI_API_KEY", model="OPENAI_IMAGE_MODEL", base="OPENAI_BASE_URL",
                   default_base="https://api.openai.com/v1", default_model=None),
    "gemini": dict(key="GEMINI_API_KEY", model="GEMINI_IMAGE_MODEL", base="GEMINI_BASE_URL",
                   default_base="https://generativelanguage.googleapis.com/v1beta",
                   default_model="gemini-3.1-flash-image"),
}
NAMES = ("IMAGE_PROVIDER", *(v for p in PROVIDERS.values() for v in (p["key"], p["model"], p["base"])))


def read_env(path):
    """KEY=VALUE lines. Blank lines and # comments are skipped; quotes around the value are removed."""
    values = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.removeprefix("export ").strip(), value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        values[key] = value
    return values


def settings(env_file=None):
    """The environment wins over `.env`. `.env` is looked for in the current folder."""
    found = {}
    path = Path(env_file) if env_file else Path.cwd() / ".env"
    if env_file and not path.is_file():
        raise ValueError(f"{path} does not exist")
    if path.is_file():
        found = {k: v for k, v in read_env(path).items() if k in NAMES and v}
    found.update({k: os.environ[k] for k in NAMES if os.environ.get(k)})
    return found, (path if path.is_file() else None)


def choose(conf, wanted=None):
    wanted = wanted or conf.get("IMAGE_PROVIDER") or ""
    if wanted:
        if wanted not in PROVIDERS:
            raise ValueError(f"Unknown provider {wanted}. Use one of: {', '.join(PROVIDERS)}")
        if not conf.get(PROVIDERS[wanted]["key"]):
            raise ValueError(f"{PROVIDERS[wanted]['key']} is not set (environment or .env)")
        return wanted
    for name, spec in PROVIDERS.items():
        if conf.get(spec["key"]):
            return name
    raise ValueError("No image API key. Put OPENAI_API_KEY or GEMINI_API_KEY in .env (see .env.example)")


def endpoint(conf, spec):
    url = spec["default_base"]
    if conf.get(spec["base"], url).rstrip("/") != url:
        raise ValueError(f"Only {url} is supported. Unset {spec['base']} to use it")
    return url


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def post(url, body, headers):
    request = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.build_opener(NoRedirect).open(request, timeout=600) as response:
            return json.loads(response.read())
    except urllib.error.HTTPError as e:
        with e:
            detail = e.read(600).decode("utf-8", "replace")
        raise ValueError(f"The image API returned HTTP {e.code}: {detail}") from None
    except urllib.error.URLError as e:
        raise ValueError(f"Could not reach the image API: {e.reason}") from None


def openai(conf, prompt, images, size, transparent):
    spec = PROVIDERS["openai"]
    fields = [("prompt", prompt), ("output_format", "png")]
    if conf.get(spec["model"]):
        fields.append(("model", conf[spec["model"]]))
    if size:
        fields.append(("size", size))
    if transparent:
        fields.append(("background", "transparent"))
    boundary = uuid.uuid4().hex
    parts = []
    for name, value in fields:
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode())
    for path in images:
        kind = mimetypes.guess_type(path.name)[0] or "image/png"
        head = (f'--{boundary}\r\nContent-Disposition: form-data; name="image[]"; filename="{path.name}"\r\n'
                f"Content-Type: {kind}\r\n\r\n").encode()
        parts.append(head + path.read_bytes() + b"\r\n")
    body = b"".join(parts) + f"--{boundary}--\r\n".encode()
    base = endpoint(conf, spec)
    data = post(base + "/images/edits", body, {"Authorization": "Bearer " + conf[spec["key"]],
                                               "Content-Type": "multipart/form-data; boundary=" + boundary})
    items = data.get("data") or []
    if not items or not items[0].get("b64_json"):
        raise ValueError("The OpenAI response has no image")
    return base64.b64decode(items[0]["b64_json"]), data.get("model") or conf.get(spec["model"]) or "(API default)"


def gemini(conf, prompt, images, size, transparent):
    spec = PROVIDERS["gemini"]
    model = conf.get(spec["model"], spec["default_model"])
    text = prompt
    if size:
        text += f"\nOutput size: {size}."
    if transparent:
        text += "\nTransparent background."
    parts = [{"text": text}]
    for path in images:
        kind = mimetypes.guess_type(path.name)[0] or "image/png"
        parts.append({"inline_data": {"mime_type": kind, "data": base64.b64encode(path.read_bytes()).decode("ascii")}})
    body = json.dumps({"contents": [{"parts": parts}],
                       "generationConfig": {"responseModalities": ["TEXT", "IMAGE"]}}).encode()
    base = endpoint(conf, spec)
    data = post(f"{base}/models/{model}:generateContent", body,
                {"x-goog-api-key": conf[spec["key"]], "Content-Type": "application/json"})
    for candidate in data.get("candidates") or []:
        for part in (candidate.get("content") or {}).get("parts") or []:
            inline = part.get("inlineData") or part.get("inline_data")
            if inline and inline.get("data"):
                return base64.b64decode(inline["data"]), model
    reason = (data.get("promptFeedback") or {}).get("blockReason") or "no image part"
    raise ValueError(f"The Gemini response has no image ({reason})")


def png_bytes(raw):
    if raw.startswith(b"\x89PNG\r\n\x1a\n"):
        return raw
    try:
        from PIL import Image
    except ImportError:
        raise ValueError("The API returned a non-PNG image. Install Pillow to convert it") from None
    out = io.BytesIO()
    Image.open(io.BytesIO(raw)).save(out, "PNG")
    return out.getvalue()


@contextmanager
def new_output(path):
    """Reserve a new file before the billed request and release it on failure."""
    stream = path.open("xb")
    reserved = None
    try:
        with stream:
            reserved = os.fstat(stream.fileno())
            yield stream
    except BaseException:
        if reserved and path.exists() and os.path.samestat(reserved, path.lstat()):
            path.unlink(missing_ok=True)
        raise


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--check", action="store_true", help="Only report which image API is set up. No network access")
    p.add_argument("--provider", choices=list(PROVIDERS), help="Default: IMAGE_PROVIDER, else the first key found")
    p.add_argument("--env", type=Path, help="A .env file (default: .env in the current folder)")
    p.add_argument("--image", type=Path, action="append", default=[], help="An image to attach, in order. The character first, then any pose guide")
    p.add_argument("--prompt", help="The instruction")
    p.add_argument("--prompt-file", type=Path, help="Read the instruction from a UTF-8 file")
    p.add_argument("--size", help="For example 1024x1024 or 1536x1024")
    p.add_argument("--transparent", action="store_true", help="Ask for a transparent background")
    p.add_argument("--out", type=Path, help="A .png path. Both the .png and its matching .json must be new")
    a = p.parse_args()
    try:
        conf, env_path = settings(a.env)
        if a.check:
            name = choose(conf, a.provider)
            spec = PROVIDERS[name]
            model = conf.get(spec["model"]) or spec["default_model"] or "the API default"
            source = "the environment" if os.environ.get(spec["key"]) else env_path
            print(f"{name} ({model}) at {endpoint(conf, spec)}, key from {source}")
            return 0
        if not a.out or a.out.suffix.lower() != ".png":
            p.error("--out takes a new .png file")
        if bool(a.prompt) == bool(a.prompt_file):
            p.error("Give exactly one of --prompt and --prompt-file")
        prompt = a.prompt or a.prompt_file.read_text(encoding="utf-8")
        missing = [str(x) for x in a.image if not x.is_file()]
        if missing:
            raise ValueError("Not found: " + ", ".join(missing))
        name = choose(conf, a.provider)
        a.out.parent.mkdir(parents=True, exist_ok=True)
        with new_output(a.out) as image, new_output(a.out.with_suffix(".json")) as metadata:
            inputs = [dict(file=x.name, sha256=hashlib.sha256(x.read_bytes()).hexdigest()) for x in a.image]
            generate = openai if name == "openai" else gemini
            raw, model = generate(conf, prompt, a.image, a.size, a.transparent)
            png = png_bytes(raw)
            image.write(png)
            log = dict(provider=name, model=model, prompt=prompt, size=a.size, transparent=a.transparent,
                       inputs=inputs, sha256=hashlib.sha256(png).hexdigest())
            metadata.write((json.dumps(log, ensure_ascii=False, indent=2) + "\n").encode())
        print(f"{a.out} ({name}, {model})")
        return 0
    except (ValueError, OSError) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
