#!/usr/bin/env bash
# Removes LibreDuck. Your profile (history, logins) is kept unless you add --purge.
# LibreWolf itself is never touched.
set -euo pipefail

PURGE=0
case "${1:-}" in
  --purge) PURGE=1 ;;
  "") ;;
  *) echo "usage: ./uninstall.sh [--purge]" >&2; exit 2 ;;
esac

DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
CONF="${XDG_CONFIG_HOME:-$HOME/.config}/libreduck"

rm -rf "$HOME/.local/lib/libreduck" "$HOME/.local/lib/libreduck.new" "$HOME/.local/lib/libreduck.old"
rm -f "$HOME/.local/bin/libreduck" "$DATA/applications/LibreDuck.desktop"
for size in 16 22 24 32 48 64 96 128 192 256 384 512; do
  rm -f "$DATA/icons/hicolor/${size}x${size}/apps/libreduck.png"
done
rm -f "$DATA/icons/hicolor/scalable/apps/libreduck.svg"
rm -rf "$CONF/extension"
command -v gtk-update-icon-cache >/dev/null && gtk-update-icon-cache -q -f -t "$DATA/icons/hicolor" 2>/dev/null || true
command -v update-desktop-database >/dev/null && update-desktop-database -q "$DATA/applications" 2>/dev/null || true

if [ "$PURGE" = 1 ]; then
  rm -rf "$CONF"
  echo "LibreDuck and its profile are gone."
else
  echo "LibreDuck is removed. Your profile is still in $CONF/profile (./uninstall.sh --purge deletes it)."
fi
