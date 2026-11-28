#!/usr/bin/env bash
set -euo pipefail

project_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$project_root"

if [[ "$(uname -s)" != "Linux" ]]; then
  echo "Build this package on Linux; PyInstaller does not cross-compile." >&2
  exit 2
fi

python3 -m pip install -r requirements-dev.txt
mkdir -p build
python3 -m PyInstaller --noconfirm --clean packaging/ImageDesk.spec

for tool in linuxdeploy; do
  command -v "$tool" >/dev/null || { echo "Missing $tool; install linuxdeploy and ensure it is on PATH." >&2; exit 2; }
done
if [[ -z "${APPIMAGETOOL:-}" && ! -x "$(command -v appimagetool || true)" ]]; then
  echo "Install appimagetool or set APPIMAGETOOL to its executable path." >&2
  exit 2
fi
if [[ -z "${APPIMAGETOOL:-}" ]]; then
  export APPIMAGETOOL="$(command -v appimagetool)"
fi
export APPIMAGE_EXTRACT_AND_RUN=1

version="$(python3 -c 'from imagedesk import __version__; print(__version__)')"
appdir="$project_root/build/appimage/ImageDesk.AppDir"
release_dir="$project_root/dist/release"
rm -rf "$appdir"
mkdir -p "$appdir" "$release_dir"
cp -a dist/ImageDesk/. "$appdir/"
cp packaging/linux/imagedesk.desktop "$appdir/ImageDesk.desktop"
cp packaging/assets/icon.png "$appdir/imagedesk.png"
cat > "$appdir/AppRun" <<'APPRUN'
#!/usr/bin/env sh
HERE="$(dirname "$(readlink -f "$0")")"
exec "$HERE/ImageDesk" "$@"
APPRUN
chmod 755 "$appdir/AppRun" "$appdir/ImageDesk"

linuxdeploy --appdir "$appdir" \
  --executable "$appdir/ImageDesk" \
  --desktop-file "$appdir/ImageDesk.desktop" \
  --icon-file "$appdir/imagedesk.png" \
  --output appimage

image="$(find "$project_root" -maxdepth 1 -type f -name 'ImageDesk*.AppImage' -print -quit)"
if [[ -z "$image" ]]; then
  echo "linuxdeploy completed without producing an AppImage." >&2
  exit 1
fi
mv "$image" "$release_dir/ImageDesk.AppImage"
chmod 755 "$release_dir/ImageDesk.AppImage"
echo "Build complete: dist/release/ImageDesk.AppImage (version $version)"
