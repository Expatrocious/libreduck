#!/usr/bin/env bash
# LibreDuck installer: builds LibreDuck from the LibreWolf already installed on this computer.
# Everything goes in your home folder. Nothing under /usr changes and no sudo is needed.
#   ./install.sh            dark websites (LibreWolf's fingerprint resistance off)
#   ./install.sh --strict   keep LibreWolf's fingerprint resistance on (websites stay light)
# Run it again after a LibreWolf update. Your profile (history, logins, add-ons) is kept.
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
STRICT=0
for arg in "$@"; do
  case "$arg" in
    --strict) STRICT=1 ;;
    -h|--help) sed -n '2,6p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "Unknown option: $arg (try --help)" >&2; exit 2 ;;
  esac
done

DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
CONF="${XDG_CONFIG_HOME:-$HOME/.config}/libreduck"
APPDIR="$HOME/.local/lib/libreduck"
BIN="$HOME/.local/bin/libreduck"
PROFILE="$CONF/profile"
EXT="$CONF/extension"
DESKTOP="$DATA/applications/LibreDuck.desktop"

say() { printf '\033[1m%s\033[0m\n' "$*"; }
die() { printf 'LibreDuck: %s\n' "$*" >&2; exit 1; }

find_librewolf() {
  local dir
  for dir in "${LIBREWOLF_DIR:-}" /usr/lib/librewolf /usr/lib64/librewolf /usr/share/librewolf /opt/librewolf; do
    if [ -n "$dir" ] && [ -x "$dir/librewolf" ] && [ -f "$dir/browser/omni.ja" ] && [ -e "$dir/libxul.so" ]; then
      echo "$dir"
      return 0
    fi
  done
  return 1
}

LW="$(find_librewolf)" || die "LibreWolf isn't installed, or isn't in a place LibreDuck knows.
Install it first: https://librewolf.net/installation/
If it lives somewhere else: LIBREWOLF_DIR=/path/to/librewolf ./install.sh
(Flatpak, Snap and AppImage builds of LibreWolf can't be used.)"
for tool in zip unzip python3; do
  command -v "$tool" >/dev/null || die "needs $tool. On Arch: sudo pacman -S --needed zip unzip python"
done
VERSION="$(sed -n 's/^Version=//p' "$LW/application.ini" | head -n 1)"
say "Building LibreDuck from LibreWolf ${VERSION:-?} ($LW)"

# 1. LibreDuck's own copy of the browser. Most files are links to LibreWolf's, so a LibreWolf
#    update still brings its fixes. The small launcher and the interface files are real copies:
#    the browser loads its name and artwork from the folder its launcher sits in.
NEW="$APPDIR.new"
rm -rf "$NEW"
mkdir -p "$NEW/browser" "$NEW/distribution"
for path in "$LW"/*; do
  name="$(basename "$path")"
  case "$name" in browser|distribution|librewolf) ;; *) ln -s "$path" "$NEW/$name" ;; esac
done
cp "$LW/librewolf" "$NEW/librewolf"
for path in "$LW"/browser/*; do
  name="$(basename "$path")"
  case "$name" in omni.ja|chrome) ;; *) ln -s "$path" "$NEW/browser/$name" ;; esac
done
python3 -I "$HERE/tools/rebrand.py" --librewolf "$LW" --out "$NEW" --icons "$HERE/icons"
"$NEW/librewolf" --version >/dev/null 2>&1 || die "the rebuilt browser doesn't start; nothing was replaced"
rm -rf "$APPDIR.old"
if [ -e "$APPDIR" ]; then mv "$APPDIR" "$APPDIR.old"; fi
mv "$NEW" "$APPDIR"
rm -rf "$APPDIR.old"
# The browser keeps compiled copies of its interface in the profile's startup cache, and only
# throws them away when the LibreWolf version changes. A LibreDuck update on the same LibreWolf
# would keep running the old interface, so ask for a fresh cache on the next start (the browser
# deletes this flag file once it has done that).
touch "$APPDIR/browser/.purgecaches"

# 2. The LibreDuck add-on: fire button, bangs, start page, Ask sidebar.
rm -rf "$EXT"
mkdir -p "$EXT"
cp -r "$HERE/extension/." "$EXT/"

# 3. The profile. History, logins and add-ons in it are kept; LibreDuck's settings are rewritten.
mkdir -p "$PROFILE/extensions" "$PROFILE/chrome"
printf '%s\n' "$EXT" > "$PROFILE/extensions/libreduck@local"
RFP=false
WEBGL_PROMPT=false
if [ "$STRICT" = 1 ]; then RFP=true; WEBGL_PROMPT=true; fi
sed -e "s|@HOMEPAGE@|about:home|" -e "s|@RFP@|$RFP|" -e "s|@WEBGL_PROMPT@|$WEBGL_PROMPT|" \
  "$HERE/profile/user.js" > "$PROFILE/user.js"
if [ -f "$PROFILE/user-overrides.js" ]; then
  { printf '\n// From user-overrides.js\n'; cat "$PROFILE/user-overrides.js"; } >> "$PROFILE/user.js"
fi
cp "$HERE/profile/userChrome.css" "$HERE/profile/userContent.css" "$PROFILE/chrome/"

# 4. Launcher, app menu entry and icons.
mkdir -p "$(dirname "$BIN")" "$(dirname "$DESKTOP")"
cat > "$BIN" <<'LAUNCHER'
#!/bin/sh
# LibreDuck launcher, written by libreduck/install.sh
APP="$HOME/.local/lib/libreduck/librewolf"
PROFILE="${XDG_CONFIG_HOME:-$HOME/.config}/libreduck/profile"
if [ ! -x "$APP" ]; then
  echo "LibreDuck isn't built. Run install.sh from the libreduck folder." >&2
  exit 1
fi
mkdir -p "$PROFILE"
export MOZ_APP_LAUNCHER="${XDG_DATA_HOME:-$HOME/.local/share}/applications/LibreDuck.desktop"
exec "$APP" --profile "$PROFILE" --name LibreDuck "$@"
LAUNCHER
chmod +x "$BIN"

for size in 16 22 24 32 48 64 96 128 192 256 384 512; do
  mkdir -p "$DATA/icons/hicolor/${size}x${size}/apps"
  cp "$HERE/icons/libreduck-$size.png" "$DATA/icons/hicolor/${size}x${size}/apps/libreduck.png"
done
rm -f "$DATA/icons/hicolor/scalable/apps/libreduck.svg"   # an outdated icon from early builds
ICON="$DATA/icons/hicolor/512x512/apps/libreduck.png"
cat > "$DESKTOP" <<DESKTOPFILE
[Desktop Entry]
Version=1.0
Type=Application
Name=LibreDuck
GenericName=Web Browser
Comment=Private browser with a fire button, bangs and a local AI sidebar
Exec="$BIN" %u
Icon=$ICON
Terminal=false
Categories=Network;WebBrowser;
StartupNotify=true
StartupWMClass=LibreDuck
MimeType=text/html;text/xml;application/xhtml+xml;x-scheme-handler/http;x-scheme-handler/https;
Actions=new-window;new-fire-window;new-private-window;

[Desktop Action new-window]
Name=New Window
Exec="$BIN" --new-window %u

[Desktop Action new-fire-window]
Name=New Fire Window
Exec="$BIN" https://new-fire-window.libreduck.invalid/

[Desktop Action new-private-window]
Name=New Private Window
Exec="$BIN" --private-window %u
DESKTOPFILE
command -v gtk-update-icon-cache >/dev/null && gtk-update-icon-cache -q -f -t "$DATA/icons/hicolor" 2>/dev/null || true
command -v update-desktop-database >/dev/null && update-desktop-database -q "$DATA/applications" 2>/dev/null || true

say "LibreDuck is ready."
echo "Open it from your app menu, or run: $BIN"
if pgrep -f "$APPDIR/librewolf" >/dev/null 2>&1; then
  echo "LibreDuck is running: close it and open it again to use this build."
fi
if [ "$STRICT" = 1 ]; then
  echo "Strict mode: LibreWolf's fingerprint resistance stays on, so websites stay light,"
  echo "and sites ask before using 3D graphics (WebGL)."
fi
if ! curl -s -m 2 http://127.0.0.1:11434/api/tags >/dev/null 2>&1; then
  echo "For Ask (Ctrl+Shift+L), install Ollama (https://ollama.com) and run: ollama pull qwen3:8b"
fi
