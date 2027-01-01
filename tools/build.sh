#!/usr/bin/env bash
# Builds every release file into dist/. Linux x86_64 only, needs curl, unzip and zip.
# Godot, its export templates and the AppImage tools are downloaded once to ~/.cache/tmm-build.
set -euo pipefail
cd "$(dirname "$0")/.."

GODOT=4.8
cache=${XDG_CACHE_HOME:-$HOME/.cache}/tmm-build
templates=${XDG_DATA_HOME:-$HOME/.local/share}/godot/export_templates/$GODOT.stable
mkdir -p "$cache" "$templates"

fetch() {  # url, sha256, file
  [ -f "$3" ] && return
  curl -fL --retry 5 -C - -o "$3.part" "$1"
  echo "$2  $3.part" | sha256sum -c -
  mv "$3.part" "$3"
}

releases=https://github.com/godotengine/godot/releases/download/$GODOT-stable
godot=$cache/Godot_v$GODOT-stable_linux.x86_64
if [ ! -x "$godot" ]; then
  fetch "$releases/Godot_v$GODOT-stable_linux.x86_64.zip" \
    df6cc1aa1dab73ae61bfe9607a4cbcd8e9d8312f1c2792bc7234c2c3bb3b8893 "$cache/godot.zip"
  unzip -qo "$cache/godot.zip" -d "$cache"
  rm "$cache/godot.zip"
fi
if [ ! -f "$templates/web_nothreads_release.zip" ]; then
  fetch "$releases/Godot_v$GODOT-stable_export_templates.tpz" \
    b8469c093e25fab3b78c8e3e12474cd962550116ba363eac7bb83adc9c730c78 "$cache/templates.tpz"
  # Only these of the 1.3 GB are needed. The web one goes last, as it marks the set complete.
  unzip -qoj "$cache/templates.tpz" templates/linux_release.x86_64 \
    'templates/windows_release_x86_64*' templates/version.txt -d "$templates"
  unzip -qoj "$cache/templates.tpz" templates/web_nothreads_release.zip -d "$templates"
  rm "$cache/templates.tpz"
fi
fetch https://github.com/AppImage/appimagetool/releases/download/1.9.1/appimagetool-x86_64.AppImage \
  ed4ce84f0d9caff66f50bcca6ff6f35aae54ce8135408b3fa33abfc3cb384eb0 "$cache/appimagetool"
fetch https://github.com/AppImage/type2-runtime/releases/download/20251108/runtime-x86_64 \
  2fca8b443c92510f1483a883f60061ad09b46b978b2631c807cd873a47ec260d "$cache/appimage-runtime"
chmod +x "$cache/appimagetool"

version=$(sed -n 's/^config\/version="\(.*\)"/\1/p' client/project.godot)
rm -rf build dist
mkdir -p build/web dist

run_godot() {  # Godot can report an error and still exit with 0
  "$godot" --headless "$@" 2>&1 | tee build/godot.log
  if grep -qE 'SCRIPT ERROR|Parse Error|^ERROR' build/godot.log; then
    echo "Godot reported errors" >&2
    exit 1
  fi
}
run_godot --path client --import
run_godot --path client --export-release Linux
run_godot --path client --export-release Windows
run_godot --path client --export-release Web
# A third of the size. The server sends these on as they are.
gzip -9n build/web/index.{wasm,pck,js}
build/echsactlytherightamountofmana.x86_64 --headless --quit-after 30 2>&1 | tee build/godot.log
if grep -qE 'SCRIPT ERROR|^ERROR' build/godot.log; then exit 1; fi

name=echsactlytherightamountofmana-$version
(cd build && zip -q "../dist/$name-windows.zip" echsactlytherightamountofmana.exe)
tar -C build -czf "dist/$name-linux.tar.gz" echsactlytherightamountofmana.x86_64
(cd server && zip -q "../dist/$name-server.zip" server.py websocket.py rules.py cards.json)
(cd build && zip -qr "../dist/$name-server.zip" web)

app=build/AppDir
install -Dm755 build/echsactlytherightamountofmana.x86_64 $app/usr/bin/echsactlytherightamountofmana
install -Dm644 packaging/echsactlytherightamountofmana.desktop $app/echsactlytherightamountofmana.desktop
install -Dm644 client/icon.png $app/echsactlytherightamountofmana.png
ln -s echsactlytherightamountofmana.png $app/.DirIcon
ln -s usr/bin/echsactlytherightamountofmana $app/AppRun
ARCH=x86_64 "$cache/appimagetool" --appimage-extract-and-run --no-appstream \
  --runtime-file "$cache/appimage-runtime" $app "dist/$name-x86_64.AppImage"

(cd dist && sha256sum -- * > SHA256SUMS)
ls -l dist
