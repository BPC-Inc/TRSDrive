#!/bin/bash
# By Steve Brown of 80retro.com with a solid assist from Claude.
# Makes dist/TRSDrive.dmg on a Mac. Needs Python 3.8 or later from python.org: bash mac/build.sh
# With that Python, which is for both kinds of processor, the program is too. PYTHON can name another one.
set -euo pipefail
cd "$(dirname "$0")/.."
top=$PWD
python=${PYTHON:-python3}

"$python" -m venv build/venv
build/venv/bin/pip install --quiet pyinstaller==6.22.3
arch=$(uname -m)
if [ "$(lipo -archs "$("$python" -c 'import sys; print(sys.executable)')" | wc -w)" -gt 1 ]; then arch=universal2; fi
build/venv/bin/python -m PyInstaller --noconfirm --clean --windowed --name TRSDrive --icon "$top/mac/TRSDrive.icns" \
    --target-arch "$arch" --osx-bundle-identifier local.trsdrive.app --paths . --paths windows --exclude-module tray \
    --add-data "$top/trs80:trs80" --specpath build windows/app.py

version=$("$python" -c "import trsdrive; print(trsdrive.VERSION)")
info=dist/TRSDrive.app/Contents/Info.plist
set_info() { plutil -replace "$1" "-$2" "$3" "$info"; }
set_info CFBundleShortVersionString string "$version"
set_info CFBundleVersion string "$version"
set_info LSApplicationCategoryType string public.app-category.utilities
# The TRS-80 has to get its answers while the window is closed too
set_info LSAppNapIsDisabled bool YES
set_info NSAppSleepDisabled bool YES
# What macOS shows when it asks for permission
why="TRSDrive gives the TRS-80 the files in the folder that you choose."
for place in FileProviderDomain DocumentsFolder DesktopFolder DownloadsFolder NetworkVolumes RemovableVolumes; do
    set_info "NS${place}UsageDescription" string "$why"
done
set_info NSLocalNetworkUsageDescription string "The TRS-80 is on your home network."
# Not a real signature, which takes a paid account at Apple. But without any, it doesn't run on Apple silicon
codesign --force --deep --sign - dist/TRSDrive.app
codesign --verify --deep --strict dist/TRSDrive.app

rm -rf build/dmg dist/TRSDrive.dmg
mkdir build/dmg
cp -R dist/TRSDrive.app build/dmg/
ln -s /Applications build/dmg/Applications
for try in 1 2 3; do # it's busy now and then
    hdiutil create -quiet -volname TRSDrive -srcfolder build/dmg -ov -format UDZO dist/TRSDrive.dmg && break
    [ $try -lt 3 ] && sleep 5
done
echo "dist/TRSDrive.dmg: version $version, for $(lipo -archs dist/TRSDrive.app/Contents/MacOS/TRSDrive)"
