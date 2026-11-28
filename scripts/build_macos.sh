#!/usr/bin/env bash
set -euo pipefail

project_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$project_root"

if [[ "$(uname -s)" != "Darwin" ]]; then
  echo "Build this package on macOS; PyInstaller does not cross-compile." >&2
  exit 2
fi

iconset="$project_root/build/macos/ImageDesk.iconset"
mkdir -p "$iconset" "$project_root/dist/release"
for size in 16 32 128 256 512; do
  sips -z "$size" "$size" packaging/assets/icon.png --out "$iconset/icon_${size}x${size}.png" >/dev/null
  doubled=$((size * 2))
  sips -z "$doubled" "$doubled" packaging/assets/icon.png --out "$iconset/icon_${size}x${size}@2x.png" >/dev/null
done
iconutil -c icns "$iconset" -o packaging/assets/icon.icns

python3 -m pip install -r requirements-dev.txt
mkdir -p build
python3 -m PyInstaller --noconfirm --clean packaging/ImageDesk.spec

app="$project_root/dist/ImageDesk.app"
[[ -d "$app" ]] || { echo "PyInstaller did not create dist/ImageDesk.app." >&2; exit 1; }
if [[ -n "${CODE_SIGN_IDENTITY:-}" ]]; then
  codesign --force --deep --options runtime --timestamp --sign "$CODE_SIGN_IDENTITY" "$app"
fi

rm -f "$project_root/dist/release/ImageDesk.dmg"
hdiutil create -volname ImageDesk -srcfolder "$app" -ov -format UDZO \
  "$project_root/dist/release/ImageDesk.dmg"
if [[ -n "${CODE_SIGN_IDENTITY:-}" ]]; then
  codesign --force --timestamp --sign "$CODE_SIGN_IDENTITY" "$project_root/dist/release/ImageDesk.dmg"
fi
echo "Build complete: dist/release/ImageDesk.dmg"
