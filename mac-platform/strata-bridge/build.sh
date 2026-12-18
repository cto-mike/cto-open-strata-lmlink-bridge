#!/bin/bash
# Builds StrataBridge.app and a self-signed (ad-hoc) .dmg installer.
# Requires only base macOS tooling: osacompile, PlistBuddy, codesign, hdiutil.
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
DIST="$HERE/dist"
APP="$DIST/StrataBridge.app"
mkdir -p "$DIST"

echo "==> Compiling applet"
rm -rf "$APP"
/usr/bin/osacompile -o "$APP" "$HERE/main.applescript"

echo "==> Bundling engine + bridge package + icon"
cp "$HERE/engine.sh" "$APP/Contents/Resources/engine.sh"
chmod +x "$APP/Contents/Resources/engine.sh"
# Engine mode (Strata as the inference engine) runs the repo's bridge package
# through Strata's bundled Python. Bundle it so the app is self-contained:
# engine.sh finds bridge/ next to itself and the installer writes its launcher
# against this copy.
BRIDGE_SRC="$(cd "$HERE/../.." && pwd)/bridge"
if [ -d "$BRIDGE_SRC" ]; then
	rm -rf "$APP/Contents/Resources/bridge"
	cp -R "$BRIDGE_SRC" "$APP/Contents/Resources/bridge"
	find "$APP/Contents/Resources/bridge" -name '__pycache__' -type d -exec rm -rf {} + 2>/dev/null || true
	echo "    bundled bridge package from $BRIDGE_SRC"
else
	echo "    WARNING: $BRIDGE_SRC not found - engine mode will not work in this build" >&2
fi
if [ -f "/Applications/Strata.app/Contents/Resources/Strata.icns" ]; then
	cp "/Applications/Strata.app/Contents/Resources/Strata.icns" "$APP/Contents/Resources/applet.icns"
fi

PLIST="$APP/Contents/Info.plist"
set_plist() { # key type value
	/usr/libexec/PlistBuddy -c "Set :$1 $3" "$PLIST" 2>/dev/null || \
		/usr/libexec/PlistBuddy -c "Add :$1 $2 $3" "$PLIST" 2>/dev/null || true
}
set_plist CFBundleName string "Strata Bridge"
set_plist CFBundleIdentifier string "ai.strata.bridge"
set_plist CFBundleIconFile string "applet"
set_plist CFBundleShortVersionString string "2.0"
set_plist LSMinimumSystemVersion string "13.0"

echo "==> Ad-hoc signing"
/usr/bin/codesign --force --sign - "$APP"
/usr/bin/codesign --verify --verbose "$APP" 2>&1 | tail -1

echo "==> Building .dmg"
STAGE="$DIST/dmg-stage"
rm -rf "$STAGE" "$DIST/StrataBridge.dmg"
mkdir -p "$STAGE"
cp -R "$APP" "$STAGE/"
ln -s /Applications "$STAGE/Applications"
/usr/bin/hdiutil create -volname "Strata Bridge" -srcfolder "$STAGE" -ov -format UDZO "$DIST/StrataBridge.dmg" -quiet
rm -rf "$STAGE"

echo "==> Done"
echo "App: $APP"
echo "DMG: $DIST/StrataBridge.dmg"