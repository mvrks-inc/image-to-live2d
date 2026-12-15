#!/bin/sh
# Install image-to-live2d as a skill without the plugin marketplace (Claude Code, Codex, any folder).
#
#   ./install.sh               install for every agent found (Claude Code, Codex)
#   ./install.sh --claude      Claude Code only (~/.claude/skills/image-to-live2d)
#   ./install.sh --codex       Codex only (~/.codex/skills/image-to-live2d)
#   ./install.sh --dest DIR    install into any skills folder (e.g. a project's .claude/skills)
#   ./install.sh --link        link instead of copying (updates from git pull take effect)
#   ./install.sh --force       replace an existing installation
#   ./install.sh --uninstall   remove the installed skill
set -eu

# Use the filesystem's spelling even when the shell preserves an alias such as SKILLS.
physical_dir() { CDPATH= cd -P "$1" && env pwd -P; }

NAME="image-to-live2d"
SRC=$(physical_dir "$(dirname "$0")/skills/$NAME")
CLAUDE_DIR="${CLAUDE_CONFIG_DIR:-$HOME/.claude}/skills"
CODEX_DIR="${CODEX_HOME:-$HOME/.codex}/skills"

mode=copy
force=0
uninstall=0

usage() { sed -n '2,10p' "$0" | sed 's/^# \{0,1\}//'; }
die() { echo "$1" >&2; exit 1; }
exists() { [ -e "$1" ] || [ -L "$1" ]; }

# Append each folder as one argument after the remaining options.
left=$#
while [ "$left" -gt 0 ]; do
  option=$1; shift
  left=$((left - 1))
  case "$option" in
    --claude) set -- "$@" "$CLAUDE_DIR" ;;
    --codex) set -- "$@" "$CODEX_DIR" ;;
    --dest) [ "$left" -gt 0 ] && [ -n "$1" ] || { echo "--dest needs a folder" >&2; exit 2; }
            dir=$1; shift
            left=$((left - 1))
            set -- "$@" "$dir" ;;
    --link) mode=link ;;
    --force) force=1 ;;
    --uninstall) uninstall=1 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown option: $option" >&2; usage >&2; exit 2 ;;
  esac
done

[ -f "$SRC/SKILL.md" ] || die "The skill was not found: $SRC"

if [ $# -eq 0 ]; then
  [ -d "${CLAUDE_CONFIG_DIR:-$HOME/.claude}" ] && set -- "$@" "$CLAUDE_DIR"
  [ -d "${CODEX_HOME:-$HOME/.codex}" ] && set -- "$@" "$CODEX_DIR"
  [ $# -gt 0 ] || die "Neither Claude Code (~/.claude) nor Codex (~/.codex) was found. Choose where to install with --claude, --codex or --dest."
fi

# Prepare the replacement on the same filesystem. Restore the old skill if the final move fails.
install_skill() (
  tmp=$(mktemp -d "$dir/.$NAME.XXXXXX")
  cleanup() {
    if exists "$tmp/old" && ! exists "$dest"; then
      mv "$tmp/old" "$dest" || return 1
    fi
    rm -rf "$tmp"
  }
  trap cleanup EXIT
  if [ "$mode" = link ]; then
    ln -s "$SRC" "$tmp/new"
  else
    cp -R "$SRC" "$tmp/new"
    find "$tmp/new" -name '__pycache__' -type d -prune -exec rm -rf {} + 2>/dev/null || true
  fi
  if exists "$dest"; then mv "$dest" "$tmp/old"; fi
  mv "$tmp/new" "$dest"
)

for dir do
  case "$dir" in /*) ;; *) dir="$PWD/$dir" ;; esac
  dest="$dir/$NAME"
  if exists "$dest"; then
    if [ "$uninstall" -eq 0 ] && [ "$force" -eq 0 ]; then
      die "Already exists: $dest (use --force to replace it)"
    fi
    # A link left behind by a moved or deleted clone points nowhere and can go.
    { [ -L "$dest" ] && [ ! -e "$dest" ]; } ||
      { [ -f "$dest/scripts/setup.sh" ] && grep -qx "name: $NAME" "$dest/SKILL.md"; } ||
      die "Not an installation of $NAME: $dest"
  elif [ "$uninstall" -eq 1 ]; then
    echo "Not installed: $dest"
    continue
  fi
  mkdir -p "$dir"
  target=$(physical_dir "$dir")/$NAME
  case "$target/" in "$SRC/"*) die "Cannot modify the source: $dest" ;; esac
  case "$SRC/" in "$target/"*) die "Cannot replace a folder containing the source: $dest" ;; esac
  if [ "$uninstall" -eq 1 ]; then
    rm -rf "$dest"
    echo "Removed: $dest"
    continue
  fi
  install_skill
  echo "Installed: ${dest}"
  last="${dest}"
done

[ "${uninstall}" -eq 1 ] && exit 0

cat <<EOF

Next steps
  1. Download the Cubism SDK for Native zip from https://www.live2d.com/en/sdk/download/native/
     (you accept Live2D's license there) and leave it in ~/Downloads.
  2. Run the setup once, or let your agent run it. It downloads Python and ffmpeg into $(sh "${last}/scripts/setup.sh" --print-home)
     and builds libpng and Cairo with your C/C++ compiler (Xcode Command Line Tools on macOS, build-essential on Linux):
       sh "${last}/scripts/setup.sh"
  3. Restart your agent, give it an illustration and ask: "Use the ${NAME} skill to turn this illustration into a Live2D model"
     (you can also call it with /${NAME} in Claude Code or \$${NAME} in Codex; docs/getting-started.en.md)
EOF
