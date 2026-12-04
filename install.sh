#!/usr/bin/env bash
# Turns LibreWolf into LibreDuck: its own name, logo, app identity ("libreduck" in the dock,
# launcher and task list), bigger toolbar buttons, and the DuckDuckGo-style add-ons.
# Safe to run again any time. After this, LibreWolf updates re-apply the name, logo and
# policies by themselves (pacman hook). To undo the system part: sudo pacman -S librewolf
set -euo pipefail
HERE="$HOME/.local/share/librewolf-duck"
SYS=/usr/local/lib/libreduck
PROFILES="$HOME/.config/librewolf/librewolf"

say() { printf '\n\033[1;38;5;208m==> %s\033[0m\n' "$*"; }
running() { pgrep -x librewolf >/dev/null || pgrep -x libreduck >/dev/null; }

# The browser's files and app name change, so it has to be closed first.
if running; then
  say "Please quit LibreWolf with Ctrl+Q (all your windows and tabs come back afterwards)."
  echo "    Waiting for it to close..."
  while running; do sleep 1; done
fi

say "Installing LibreWolf if needed (asks for your password)"
sudo pacman -S --needed --noconfirm librewolf

say "Building the LibreDuck add-on"
rm -f "$HERE/libreduck.xpi" "$HERE/fire-button.xpi"
(cd "$HERE/libreduck-addon" && zip -qr -X "$HERE/libreduck.xpi" .)

say "Settings and bigger toolbar buttons"
mkdir -p "$PROFILES"
ln -sf "$HERE/librewolf.overrides.cfg" "$PROFILES/librewolf.overrides.cfg"
for prof in "$PROFILES"/*/; do
  [ -f "$prof/prefs.js" ] || [ -f "$prof/times.json" ] || continue
  mkdir -p "$prof/chrome"
  ln -sf "$HERE/chrome/userChrome.css" "$prof/chrome/userChrome.css"
done

say "System part: LibreDuck name and logo, policies, update hook, libreduck command"
python3 "$HERE/make-policies.py" > "$HERE/policies.json"
sudo install -Dm644 "$HERE/policies.json" /etc/librewolf/policies/policies.json
sudo install -Dm644 "$HERE/policies.json" "$SYS/policies.json"
sudo install -Dm755 "$HERE/rebrand.sh" "$SYS/rebrand.sh"
sudo install -Dm755 "$HERE/bin/after-update.sh" "$SYS/after-update.sh"
sudo install -Dm644 "$HERE/branding/libreduck.svg" "$SYS/branding/libreduck.svg"
sudo install -Dm644 "$HERE/branding/libreduck-small.svg" "$SYS/branding/libreduck-small.svg"
sudo install -Dm644 "$HERE/branding/wordmark.svg" "$SYS/branding/wordmark.svg"
sudo ln -sfn /usr/lib/librewolf/librewolf "$SYS/libreduck"
sudo install -Dm755 "$HERE/bin/libreduck" /usr/local/bin/libreduck
sudo install -Dm755 "$HERE/bin/libreduck" /usr/local/bin/librewolf
sudo install -Dm644 "$HERE/libreduck.hook" /etc/pacman.d/hooks/libreduck.hook
sudo "$SYS/rebrand.sh"

say "App launcher entry, dock icon and the libreduck command"
mkdir -p "$HERE/run"
ln -sfn /usr/lib/librewolf/librewolf "$HERE/run/libreduck"   # the process is named after this link
install -Dm755 "$HERE/bin/libreduck" "$HOME/.local/bin/libreduck"
ICONS="$HOME/.local/share/icons/hicolor"
for name in libreduck librewolf; do   # "librewolf" too, so any leftover reference shows the duck
  install -Dm644 "$HERE/branding/libreduck.svg" "$ICONS/scalable/apps/$name.svg"
  for s in 16 22 24 32 48 64 128 256 512; do
    logo="$HERE/branding/libreduck.svg"; [ $s -le 32 ] && logo="$HERE/branding/libreduck-small.svg"
    mkdir -p "$ICONS/${s}x${s}/apps"
    rsvg-convert -w $s -h $s "$logo" -o "$ICONS/${s}x${s}/apps/$name.png"
  done
done
gtk-update-icon-cache -q -t -f "$ICONS" 2>/dev/null || true
mkdir -p "$HOME/.local/share/applications"
for name in libreduck librewolf; do   # librewolf.desktop hides the old LibreWolf entry
  sed "s#@LIBREDUCK@#$HOME/.local/bin/libreduck#g" "$HERE/desktop/$name.desktop" > "$HOME/.local/share/applications/$name.desktop"
done
update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true

say "Clearing the start-up cache so the new name and logo show"
find "$HOME/.cache/librewolf" -type d -name startupCache -prune -exec rm -rf {} + 2>/dev/null || true

say "Opening LibreDuck"
hyprctl dispatch "hl.dsp.exec_cmd(\"$HOME/.local/bin/libreduck\")" >/dev/null 2>&1 \
  || setsid -f "$HOME/.local/bin/libreduck" >/dev/null 2>&1 </dev/null || true
echo
echo "Done. LibreDuck is open with your tabs. From now on, start it as \"LibreDuck\" in the app launcher."
