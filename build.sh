#!/bin/bash
# Builds StrataBridge2.0.app and a self-signed (ad-hoc) .dmg installer.
# Requires only base macOS tooling: osacompile, PlistBuddy, codesign, hdiutil.
# Never touches the v1 StrataBridge build.
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
DIST="$HERE/dist"
APP="$DIST/StrataBridge2.0.app"
mkdir -p "$DIST"

echo "==> Compiling applet"
rm -rf "$APP"
/usr/bin/osacompile -o "$APP" "$HERE/main.applescript"

echo "==> Bundling engine + icon"
cp "$HERE/engine.sh" "$APP/Contents/Resources/engine.sh"
chmod +x "$APP/Contents/Resources/engine.sh"
if [ -f "/Applications/Strata.app/Contents/Resources/Strata.icns" ]; then
	cp "/Applications/Strata.app/Contents/Resources/Strata.icns" "$APP/Contents/Resources/applet.icns"
fi

PLIST="$APP/Contents/Info.plist"
set_plist() { # key type value
	/usr/libexec/PlistBuddy -c "Set :$1 $3" "$PLIST" 2>/dev/null || \
		/usr/libexec/PlistBuddy -c "Add :$1 $2 $3" "$PLIST" 2>/dev/null || true
}
set_plist CFBundleName string "StrataBridge 2.0"
set_plist CFBundleIdentifier string "ai.strata.bridge2"
set_plist CFBundleIconFile string "applet"
set_plist CFBundleShortVersionString string "2.0"
set_plist LSMinimumSystemVersion string "13.0"

echo "==> Ad-hoc signing"
/usr/bin/codesign --force --sign - "$APP"
/usr/bin/codesign --verify --verbose "$APP" 2>&1 | tail -1

echo "==> Building .dmg"
STAGE="$DIST/dmg-stage"
rm -rf "$STAGE" "$DIST/StrataBridge2.0.dmg"
mkdir -p "$STAGE"
cp -R "$APP" "$STAGE/"
ln -s /Applications "$STAGE/Applications"
/usr/bin/hdiutil create -volname "StrataBridge 2.0" -srcfolder "$STAGE" -ov -format UDZO "$DIST/StrataBridge2.0.dmg" -quiet
rm -rf "$STAGE"

echo "==> Done"
echo "App: $APP"
echo "DMG: $DIST/StrataBridge2.0.dmg"
