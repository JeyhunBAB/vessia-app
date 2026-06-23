#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
APP_DIR="${1:-$HOME/Applications}"

command -v cc >/dev/null 2>&1 || {
  printf 'A C compiler is required to create native macOS launchers. Install Apple Command Line Tools, then rerun make macos-app.\n' >&2
  exit 1
}

c_quote() {
  printf '%s' "$1" | sed 's/\\/\\\\/g; s/"/\\"/g'
}

write_app() {
  local app_name="$1"
  local executable_name="$2"
  local target_script="$3"
  local bundle_id="$4"
  local keep_alive="${5:-0}"
  local app_path="$APP_DIR/${app_name}.app"
  local contents_dir="$app_path/Contents"
  local macos_dir="$contents_dir/MacOS"
  local source_path

  source_path="$(mktemp "${TMPDIR:-/tmp}/vessia-native-launcher.XXXXXX")"
  mv "$source_path" "$source_path.c"
  source_path="$source_path.c"

  rm -rf "$app_path"
  mkdir -p "$macos_dir"

  cat > "$contents_dir/Info.plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleDevelopmentRegion</key>
  <string>en</string>
  <key>CFBundleExecutable</key>
  <string>$executable_name</string>
  <key>CFBundleIdentifier</key>
  <string>$bundle_id</string>
  <key>CFBundleInfoDictionaryVersion</key>
  <string>6.0</string>
  <key>CFBundleName</key>
  <string>$app_name</string>
  <key>CFBundlePackageType</key>
  <string>APPL</string>
  <key>CFBundleShortVersionString</key>
  <string>0.1.0</string>
  <key>CFBundleVersion</key>
  <string>1</string>
  <key>LSUIElement</key>
  <true/>
</dict>
</plist>
EOF

  cat > "$source_path" <<EOF
#include <unistd.h>
#include <stdlib.h>

int main(void) {
  setenv("VESSIA_REPO_ROOT", "$(c_quote "$ROOT")", 1);
  setenv("VESSIA_KEEP_ALIVE", "$(c_quote "$keep_alive")", 1);
  execl("/bin/bash", "bash", "$(c_quote "$target_script")", (char *)0);
  return 127;
}
EOF

  cc -Wall -Wextra -Os -o "$macos_dir/$executable_name" "$source_path"
  rm -f "$source_path"
  codesign --force --sign - "$app_path" >/dev/null 2>&1 || true
}

mkdir -p "$APP_DIR"
write_app "Vessia" "vessia-launch" "$ROOT/scripts/launch_vessia.sh" "local.vessia.launcher" "1"
write_app "Quit Vessia" "vessia-stop" "$ROOT/scripts/stop_vessia.sh" "local.vessia.stop" "0"

printf 'Installed Vessia apps in %s\n' "$APP_DIR"
printf 'Open "Vessia" to start the local app, and "Quit Vessia" to stop it.\n'
