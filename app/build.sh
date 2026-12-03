#!/bin/bash
# Rebuild /Applications/Hearken.app from Hearken.swift, with its icon.
set -e
cd "$(dirname "$0")"
APP=/Applications/Hearken.app
swiftc -O -parse-as-library -o /tmp/Hearken.bin Hearken.swift
pkill -x Hearken 2>/dev/null || true
rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
mv /tmp/Hearken.bin "$APP/Contents/MacOS/Hearken"
cp icon/Hearken.icns "$APP/Contents/Resources/Hearken.icns"
cat > "$APP/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleName</key><string>Hearken</string>
  <key>CFBundleDisplayName</key><string>Hearken</string>
  <key>CFBundleIdentifier</key><string>org.hearken.app</string>
  <key>CFBundleExecutable</key><string>Hearken</string>
  <key>CFBundleIconFile</key><string>Hearken</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>1.0</string>
  <key>CFBundleVersion</key><string>1</string>
  <key>LSMinimumSystemVersion</key><string>13.0</string>
  <key>NSHighResolutionCapable</key><true/>
  <key>CFBundleDocumentTypes</key><array><dict>
    <key>CFBundleTypeName</key><string>Document</string>
    <key>CFBundleTypeRole</key><string>Viewer</string>
    <key>LSHandlerRank</key><string>Alternate</string>
    <key>LSItemContentTypes</key><array><string>com.adobe.pdf</string><string>org.openxmlformats.wordprocessingml.document</string><string>com.microsoft.word.doc</string><string>public.rtf</string><string>public.plain-text</string></array>
  </dict></array>
</dict></plist>
PLIST
codesign --force --deep -s - "$APP" 2>/dev/null
touch "$APP"
echo "Built $APP"
