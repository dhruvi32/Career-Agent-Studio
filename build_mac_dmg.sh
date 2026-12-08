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
TMP_DMG="$(mktemp "${TMPDIR:-/tmp}/career-agent-rw.XXXXXX").dmg"
MOUNT_POINT=""
cleanup() {
    if [[ -n "${MOUNT_POINT}" && -d "${MOUNT_POINT}" ]]; then
        hdiutil detach "${MOUNT_POINT}" -quiet -force >/dev/null 2>&1 || true
    fi
    rm -rf "${STAGE_DIR}" "${TMP_DMG}"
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

# Generate a clean 600x360 white background with a centered arrow for Finder icon view
mkdir -p "${STAGE_DIR}/.background"
python3 - "${STAGE_DIR}/.background/background.png" <<'PY'
import math, struct, sys, zlib

W, H = 600, 360
out_path = sys.argv[1]

# RGB buffer initialized to crisp white (#FFFFFF)
buf = bytearray([255, 255, 255] * (W * H))

def blend_px(x: int, y: int, r: int, g: int, b: int, alpha: float) -> None:
    if 0 <= x < W and 0 <= y < H and alpha > 0:
        idx = (y * W + x) * 3
        inv = 1.0 - alpha
        buf[idx] = int(buf[idx] * inv + r * alpha)
        buf[idx + 1] = int(buf[idx + 1] * inv + g * alpha)
        buf[idx + 2] = int(buf[idx + 2] * inv + b * alpha)

def dist_seg(px: float, py: float, x1: float, y1: float, x2: float, y2: float) -> float:
    dx, dy = x2 - x1, y2 - y1
    l2 = dx * dx + dy * dy
    if l2 == 0:
        return math.hypot(px - x1, py - y1)
    t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / l2))
    return math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))

def draw_thick_line(x1: float, y1: float, x2: float, y2: float, radius: float, color) -> None:
    r, g, b = color
    min_x = max(0, int(min(x1, x2) - radius - 2))
    max_x = min(W - 1, int(max(x1, x2) + radius + 2))
    min_y = max(0, int(min(y1, y2) - radius - 2))
    max_y = min(H - 1, int(max(y1, y2) + radius + 2))
    for y in range(min_y, max_y + 1):
        for x in range(min_x, max_x + 1):
            d = dist_seg(x + 0.5, y + 0.5, x1, y1, x2, y2)
            if d < radius + 1.0:
                alpha = max(0.0, min(1.0, radius + 0.5 - d))
                blend_px(x, y, r, g, b, alpha)

# Draw centered indigo arrow (->) between the two icons (x: 266 -> 334, y: 170)
arrow_color = (91, 95, 239)
cy = 170.0
draw_thick_line(268.0, cy, 330.0, cy, 3.2, arrow_color)
draw_thick_line(312.0, cy - 16.0, 330.0, cy, 3.2, arrow_color)
draw_thick_line(312.0, cy + 16.0, 330.0, cy, 3.2, arrow_color)

raw = b"".join(b"\x00" + bytes(buf[y * W * 3:(y + 1) * W * 3]) for y in range(H))

def chunk(tag: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

png = (
    b"\x89PNG\r\n\x1a\n"
    + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
    + chunk(b"IDAT", zlib.compress(raw, 9))
    + chunk(b"IEND", b"")
)
with open(out_path, "wb") as f:
    f.write(png)
PY

echo "Creating read-write DMG for Finder layout..."
rm -f "${TMP_DMG}" "${DMG_OUT}"
hdiutil create \
    -volname "${VOL_NAME}" \
    -srcfolder "${STAGE_DIR}" \
    -ov \
    -format UDRW \
    -fs HFS+ \
    "${TMP_DMG}" >/dev/null

MOUNT_INFO="$(hdiutil attach -readwrite -noverify -noautoopen "${TMP_DMG}")"
MOUNT_POINT="$(echo "${MOUNT_INFO}" | awk -F'\t' '/\/Volumes\//{print $NF; exit}')"

if [[ -n "${MOUNT_POINT}" ]]; then
    DISK_NAME="$(basename "${MOUNT_POINT}")"
    BG_POSIX="${MOUNT_POINT}/.background/background.png"
    echo "Styling Finder window on ${DISK_NAME}..."
    osascript <<APPLESCRIPT
tell application "Finder"
    tell disk "${DISK_NAME}"
        open
        set current view of container window to icon view
        set toolbar visible of container window to false
        set statusbar visible of container window to false
        set the bounds of container window to {200, 120, 800, 480}
        set viewOptions to the icon view options of container window
        set arrangement of viewOptions to not arranged
        set icon size of viewOptions to 128
        set position of item "${APP_NAME}" of container window to {155, 170}
        set position of item "Applications" of container window to {445, 170}
        try
            set background picture of viewOptions to POSIX file "${BG_POSIX}"
        end try
        update without registering applications
        delay 2
        close
        open
        delay 2
    end tell
end tell
APPLESCRIPT
    if command -v bless >/dev/null 2>&1; then
        bless --folder "${MOUNT_POINT}" --openfolder "${MOUNT_POINT}" >/dev/null 2>&1 || true
    fi
    sync
    hdiutil detach "${MOUNT_POINT}" -quiet || hdiutil detach "${MOUNT_POINT}" -force -quiet
    MOUNT_POINT=""
fi

echo "Compressing final ${DMG_OUT}..."
hdiutil convert "${TMP_DMG}" -format UDZO -imagekey zlib-level=9 -o "${DMG_OUT}" >/dev/null

echo "Built ${DMG_OUT} successfully."
ls -lh "${DMG_OUT}"
