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

echo "Staging ${APP_NAME}..."
cp -R "${APP_SRC}" "${STAGE_DIR}/${APP_NAME}"
ln -s /Applications "${STAGE_DIR}/Applications"

cat > "${STAGE_DIR}/Install Instructions.txt" <<'EOF'
Career Agent Studio — macOS Installation
========================================

1. Drag "Career Agent Studio" onto the "Applications" folder in this window.
2. Open Launchpad or /Applications and launch "Career Agent Studio".
   - If macOS shows an unidentified developer warning the first time:
     Right-click (Control-click) "Career Agent Studio" -> Open -> Open.
3. On first launch from /Applications, if prompted, select the downloaded
   Career Agent Studio folder (containing launch_app.py) so the app knows
   where your local workspace lives.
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
