#!/usr/bin/env bash
set -euo pipefail

# Build Career-Agent-Studio-Mac.dmg ("Drag to Applications" macOS installer)
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_NAME="Career Agent Studio.app"
APP_SRC="${SCRIPT_DIR}/${APP_NAME}"
DMG_OUT="${SCRIPT_DIR}/Career-Agent-Studio-Mac.dmg"
VOL_NAME="Career Agent Studio"

if [[ ! -d "${APP_SRC}" ]]; then
    echo "Error: ${APP_SRC} not found." >&2
    exit 1
fi

STAGE_DIR="$(mktemp -d "${TMPDIR:-/tmp}/career-agent-dmg.XXXXXX")"
cleanup() {
    rm -rf "${STAGE_DIR}"
}
trap cleanup EXIT

echo "Staging standalone ${APP_NAME}..."
cp -R "${APP_SRC}" "${STAGE_DIR}/${APP_NAME}"
STUDIO_DEST="${STAGE_DIR}/${APP_NAME}/Contents/Resources/studio"
mkdir -p "${STUDIO_DEST}"

for item in launch_app.py server.py quickstart.py runner.py tracker.py \
            alumni config data linkedin matcher parsers prep resume scrapers ui; do
    if [[ -e "${SCRIPT_DIR}/${item}" ]]; then
        rsync -a \
            --exclude='__pycache__' \
            --exclude='*.pyc' \
            --exclude='.DS_Store' \
            --exclude='profile.json' \
            --exclude='criteria.json' \
            --exclude='*.db' \
            --exclude='*.csv' \
            --exclude='*.log' \
            --exclude='*.pid' \
            --exclude='applications.json' \
            "${SCRIPT_DIR}/${item}" "${STUDIO_DEST}/"
    fi
done

if command -v codesign >/dev/null 2>&1; then
    codesign --force --deep --sign - "${STAGE_DIR}/${APP_NAME}" >/dev/null 2>&1 || true
fi

ln -s /Applications "${STAGE_DIR}/Applications"

cat > "${STAGE_DIR}/Install Instructions.txt" <<'EOF'
Career Agent Studio — Standalone macOS Installation
===================================================

1. Drag "Career Agent Studio" onto the "Applications" folder in this window.
   (Everything needed to run the app is bundled inside — no separate repo download required!)
2. Open Launchpad or /Applications and launch "Career Agent Studio".
   - Requires Python 3.9+ (included via Xcode Command Line Tools or python.org).
   - If macOS shows "Career Agent Studio Not Opened":
     Click "Done", then open System Settings -> Privacy & Security -> "Open Anyway"
     (or run: xattr -cr "/Applications/Career Agent Studio.app" in Terminal).
3. Your profile, preferences, and job vault are stored safely in:
   ~/Library/Application Support/Career Agent Studio/
EOF

rm -f "${DMG_OUT}"
echo "Creating ${DMG_OUT}..."
hdiutil create \
    -volname "${VOL_NAME}" \
    -srcfolder "${STAGE_DIR}" \
    -ov \
    -format UDZO \
    "${DMG_OUT}"

echo "Built ${DMG_OUT} successfully."
ls -lh "${DMG_OUT}"
