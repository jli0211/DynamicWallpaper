#!/bin/bash
# Sets up a Python venv, installs dependencies, and registers a launchd
# agent that regenerates the wallpaper daily at 9:00 AM (and at login).
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV_DIR="$REPO_DIR/.venv"
LOG_DIR="$HOME/Library/Logs/DynamicWallpaper"
LAUNCH_AGENTS_DIR="$HOME/Library/LaunchAgents"
PLIST_NAME="com.jacquelineli.dynamicwallpaper.plist"
PLIST_DEST="$LAUNCH_AGENTS_DIR/$PLIST_NAME"

echo "Setting up virtual environment..."
python3 -m venv "$VENV_DIR"
"$VENV_DIR/bin/pip" install --quiet --upgrade pip
"$VENV_DIR/bin/pip" install --quiet -r "$REPO_DIR/requirements.txt"

mkdir -p "$LOG_DIR" "$LAUNCH_AGENTS_DIR"

echo "Generating launchd agent..."
sed \
  -e "s#__PYTHON__#$VENV_DIR/bin/python3#g" \
  -e "s#__SCRIPT__#$REPO_DIR/wallpaper_quote.py#g" \
  -e "s#__LOG_DIR__#$LOG_DIR#g" \
  "$REPO_DIR/scripts/com.jacquelineli.dynamicwallpaper.plist.template" > "$PLIST_DEST"

echo "Loading launchd agent..."
launchctl unload "$PLIST_DEST" 2>/dev/null || true
launchctl load "$PLIST_DEST"

echo ""
echo "Done. The wallpaper will regenerate daily at 9:00 AM and at login."
echo "It also ran once just now, so check your desktop."
echo ""
echo "Useful commands:"
echo "  Run manually:   $VENV_DIR/bin/python3 $REPO_DIR/wallpaper_quote.py"
echo "  Preview only:   $VENV_DIR/bin/python3 $REPO_DIR/wallpaper_quote.py --no-set"
echo "  Uninstall:      launchctl unload $PLIST_DEST && rm $PLIST_DEST"
