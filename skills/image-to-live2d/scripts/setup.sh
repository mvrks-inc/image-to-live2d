#!/bin/sh
# First-time setup for image-to-live2d (macOS and Linux). Safe to run again; it only adds what is missing.
#
#   sh scripts/setup.sh                      # tools, then the Cubism SDK zip from ~/Downloads
#   sh scripts/setup.sh --sdk-zip PATH.zip   # the SDK zip is somewhere else
#   sh scripts/setup.sh --check              # only report what is in place
#   sh scripts/setup.sh --print-home         # show the tool folder without installing anything
#
# Everything goes into one folder, AGENT_LIVE2D_HOME (default ~/.image-to-live2d):
# uv (pinned, SHA-256 checked) -> Python (pinned) -> Pillow, NumPy, ffmpeg, Meson (pinned with hashes)
# -> scripts/setup.py, which builds libpng and Cairo with your C compiler and finds the SDK.
# Needs curl or wget, and a C/C++ compiler (Xcode Command Line Tools on macOS, build-essential on Linux).
# Delete the folder to remove everything.
set -eu

HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=${AGENT_LIVE2D_HOME:-$HOME/.image-to-live2d}
if [ "${1:-}" = --print-home ]; then
  printf '%s\n' "$ROOT"
  exit 0
fi
export AGENT_LIVE2D_HOME="$ROOT"
UV_VERSION=0.13.15
PYTHON_VERSION=3.12.16

say() { printf '%s\n' "$*"; }
die() { printf 'setup: %s\n' "$*" >&2; exit 1; }

VENV="$ROOT/venv"
STAMP="$VENV/.image-to-live2d-stamp"
for arg in "$@"; do
  if [ "$arg" = --check ]; then
    [ -x "$VENV/bin/python" ] || die "Python is not installed yet. Run sh scripts/setup.sh first"
    export PYTHONDONTWRITEBYTECODE=1
    exec "$VENV/bin/python" "$HERE/setup.py" "$@"
  fi
done
[ ! -e "$VENV" ] || [ -f "$STAMP" ] || die "$VENV was not made by this setup, so it is left as it is. Set AGENT_LIVE2D_HOME to a new, empty folder"

if [ "$(uname -s)" = Linux ] && { ldd --version 2>&1 || true; } | grep -qi musl; then
  die "Linux with musl (Alpine and others) is not supported: the Cubism Core and the pinned packages need glibc. Use a glibc distribution such as Debian or Ubuntu"
fi
if [ "$(uname -s)" = Darwin ] && [ "$(sysctl -n sysctl.proc_translated 2>/dev/null)" = 1 ]; then
  die "this terminal runs under Rosetta on an Apple silicon Mac. Run the setup without Rosetta: arch -arm64 sh $0"
fi
case "$(uname -s)-$(uname -m)" in
  Darwin-arm64) T=aarch64-apple-darwin; S=fd5de59c5e2bb987ee79ecfc4176973a0ad0befa8a8833e2dbf09a17678a6c21 ;;
  Darwin-x86_64) T=x86_64-apple-darwin; S=75e3ab5a3697d6dcc63c1a164d22e1737b7f3d14f81ee0a139eae6727f95def5 ;;
  Linux-x86_64) T=x86_64-unknown-linux-gnu; S=0bfe1e1319fcf977189b2cae1e39de6525f9412714a580b5c6d209d03e7dceab ;;
  Linux-aarch64|Linux-arm64) T=aarch64-unknown-linux-gnu; S=9c7ffc5ef480251577f6388ef1c09b5d717a61df5b23bdbd03ebf63ee9102767 ;;
  *) die "this setup supports macOS and Linux on x86_64 and arm64 (found $(uname -s) $(uname -m))" ;;
esac

fetch() {
  if command -v curl >/dev/null 2>&1; then curl -fsSL --retry 3 -o "$2" "$1"
  elif command -v wget >/dev/null 2>&1; then wget -q -O "$2" "$1"
  else die "needs curl or wget to download its tools"; fi
}
sha256() {
  if command -v sha256sum >/dev/null 2>&1; then sha256sum "$1" | cut -d' ' -f1
  elif command -v shasum >/dev/null 2>&1; then shasum -a 256 "$1" | cut -d' ' -f1
  else openssl dgst -sha256 "$1" | sed 's/.*= *//'; fi
}

mkdir -p "$ROOT"
UV="$ROOT/uv/$UV_VERSION/uv"
if [ ! -x "$UV" ]; then
  say "Downloading uv $UV_VERSION (the installer for the skill's own Python)"
  tmp=$(mktemp -d "$ROOT/.uv-XXXXXX")
  fetch "https://github.com/astral-sh/uv/releases/download/$UV_VERSION/uv-$T.tar.gz" "$tmp/uv.tar.gz"
  [ "$(sha256 "$tmp/uv.tar.gz")" = "$S" ] || { rm -rf "$tmp"; die "the uv download does not match its pinned SHA-256"; }
  tar -xzf "$tmp/uv.tar.gz" -C "$tmp"
  mkdir -p "$(dirname "$UV")"
  mv "$tmp/uv-$T/uv" "$UV"
  rm -rf "$tmp"
fi

export UV_CACHE_DIR="$ROOT/cache/uv" UV_PYTHON_INSTALL_DIR="$ROOT/python" UV_NO_CONFIG=1 UV_MANAGED_PYTHON=1
export UV_PYTHON_INSTALL_BIN=0 UV_PYTHON_INSTALL_REGISTRY=0 UV_NO_MODIFY_PATH=1
want="$(sha256 "$HERE/requirements.txt") $PYTHON_VERSION"
if [ ! -x "$VENV/bin/python" ] || [ "$(cat "$STAMP" 2>/dev/null)" != "$want" ]; then
  say "Installing Python $PYTHON_VERSION, Pillow, NumPy, ffmpeg and Meson into $ROOT (once)"
  "$UV" venv --quiet --clear --python "$PYTHON_VERSION" "$VENV"
  : > "$STAMP"   # made here: a failed install below is redone next time
  "$UV" pip install --quiet --python "$VENV/bin/python" --require-hashes --only-binary :all: -r "$HERE/requirements.txt"
  printf '%s\n' "$want" > "$STAMP"
  "$UV" cache clean --quiet 2>/dev/null || true   # the installed copies stay; frees the downloaded wheels
fi
export AGENT_LIVE2D_UV="$UV"
exec "$VENV/bin/python" "$HERE/setup.py" "$@"
