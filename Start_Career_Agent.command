#!/usr/bin/env bash
# macOS double-clickable launcher for Career Agent Studio
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin:$PATH"
cd "$(dirname "$0")"
python3 launch_app.py open
