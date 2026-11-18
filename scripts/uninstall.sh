#!/usr/bin/env bash
# Removes the skill symlink. Deletes user canvases ONLY when PURGE_DATA=1.
set -e
SKILL_DST="$HOME/.kiro/crew/skills/canvas-author"
[ -L "$SKILL_DST" ] && rm -f "$SKILL_DST"
if [ "${PURGE_DATA:-0}" = "1" ]; then
  rm -rf "$HOME/.kiro/crew/apps/canvas/data/canvases"
  echo "canvas app: skill unlinked, canvases purged"
else
  echo "canvas app: skill unlinked, canvases kept"
fi
