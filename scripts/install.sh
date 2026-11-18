#!/usr/bin/env bash
# Optional accelerator — the app works without it. Symlinks the skill and
# ensures the canvas data dir exists.
set -e
# Registry setup runs against the source package before its safe-copy install.
# Prepare only this app's local export tooling; no global npm install or daemon.
SOURCE_DIR="$(cd "$(dirname "$0")/.." && pwd)"
if command -v node >/dev/null 2>&1 && command -v npm >/dev/null 2>&1; then
  npm ci --omit=dev --ignore-scripts --prefix "$SOURCE_DIR"
  node "$SOURCE_DIR/scripts/prepare-export.mjs"
else
  echo "canvas app: HTML export needs Node.js 20+ and npm; canvas viewing remains available"
fi
APP_DIR="$HOME/.kiro/crew/apps/canvas"
SKILL_SRC="$APP_DIR/skills/canvas-author"
SKILL_DST="$HOME/.kiro/crew/skills/canvas-author"
if [ -d "$SKILL_SRC" ] && [ ! -e "$SKILL_DST" ]; then
  ln -sfn "$SKILL_SRC" "$SKILL_DST"
fi
mkdir -p "$APP_DIR/data/canvases"
echo "canvas app: skill linked, data dir ready"
