#!/usr/bin/env bash
# Renames LibreWolf to LibreDuck inside the installed browser (menus, window titles, About window,
# Settings) and swaps in the LibreDuck logo. Runs as root. Safe to run again: it always starts from
# whatever is installed and ends with the same result. A pacman hook runs it after every LibreWolf
# update. To undo everything: sudo pacman -S librewolf
set -euo pipefail
LW="${LW:-/usr/lib/librewolf}"
HERE="$(dirname "$(readlink -f "$0")")"
SVG="$HERE/branding/libreduck.svg"
SMALL="$HERE/branding/libreduck-small.svg"   # bolder lines, for 16 and 32 px icons
WORDMARK="$HERE/branding/wordmark.svg"
OMNI="$LW/browser/omni.ja"
[ -f "$OMNI" ] || { echo "LibreWolf not found at $LW"; exit 1; }
[ -f "$SVG" ] || { echo "Logo not found at $SVG"; exit 1; }
[ -f "$SMALL" ] || SMALL="$SVG"
logo_for() { if [ "$1" -le 32 ]; then echo "$SMALL"; else echo "$SVG"; fi; }

T="$(mktemp -d)"
trap 'rm -rf "$T"' EXIT
mkdir "$T/x"
cd "$T/x"
unzip -q "$OMNI" 2>/dev/null || true   # omni.ja has a non-standard header; unzip warns but extracts
[ -f localization/en-US/branding/brand.ftl ] || { echo "Could not unpack omni.ja; nothing changed"; exit 1; }

# Names: every translation file (pure text, so this cannot break code)
# (on a second run nothing matches, so the pipeline is allowed to "fail")
find localization chrome \( -name "*.ftl" -o -name "*.properties" -o -name "*.dtd" \) -print0 \
  | xargs -0 grep -lZ "LibreWolf" 2>/dev/null | xargs -0r sed -i 's/LibreWolf/LibreDuck/g' || true

# About window: the big title and the one-line description
sed -i 's|<label id="wordmark">LibreWolf</label>|<label id="wordmark">LibreDuck</label>|' \
  chrome/browser/content/browser/aboutDialog.xhtml
sed -i 's|^about-librewolf = .*|about-librewolf = LibreDuck is a privacy-first web browser that works like the DuckDuckGo browser: Fire Button, Fire Windows, Duck Player and more.|' \
  localization/en-US/browser/aboutDialog.ftl
# About window: LibreDuck colours instead of LibreWolf blue, and no LibreWolf website link
sed -i 's/#00acff/#646c6e/Ig' chrome/browser/content/browser/aboutDialog.css
sed -i 's|<label id="websiteLink" is="text-link" href="https://librewolf.net/">|<label id="websiteLink" hidden="true" is="text-link" href="https://librewolf.net/">|' \
  chrome/browser/content/browser/aboutDialog.xhtml

# Logo
B=chrome/browser/content/branding
for s in 16 32 48 64 128; do rsvg-convert -w $s -h $s "$(logo_for $s)" -o "$B/icon$s.png"; done
rsvg-convert -w 192 -h 192 "$SVG" -o "$B/about-logo.png"
rsvg-convert -w 384 -h 384 "$SVG" -o "$B/about-logo@2x.png"
cp "$B/about-logo.png" "$B/about-logo-private.png"
cp "$B/about-logo@2x.png" "$B/about-logo-private@2x.png"
rsvg-convert -w 300 -h 300 "$SVG" -o "$B/about.png"
cp "$SVG" "$B/about-logo.svg"
cp "$WORDMARK" "$B/about-wordmark.svg"
cp "$WORDMARK" "$B/firefox-wordmark.svg"

# LibreWolf also draws its wolf directly in a few places: the About window (embedded in its
# stylesheet), the LibreWolf section icon in Settings, and two developer-tools pages
sed -i -E 's#background-image: url\("data:image/svg\+xml;base64,[^"]*"\);#background-image: url("chrome://branding/content/about-logo.svg");#' \
  chrome/browser/content/browser/aboutDialog.css
cp "$SVG" chrome/browser/skin/classic/browser/preferences/category-librewolf.svg
for f in chrome/devtools/skin/images/aboutdebugging-firefox-librewolf.svg chrome/devtools/skin/images/aboutdebugging-firefox-logo.svg; do
  [ -f "$f" ] && cp "$SVG" "$f"
done

# Repack uncompressed, like the original, and swap it in
zip -qr0 -X -D "$T/omni.ja" .
install -m644 "$T/omni.ja" "$OMNI"

# ---------- toolkit archive (omni.ja): error messages, Troubleshooting Information, build page ----------
mkdir "$T/tk"
cd "$T/tk"
unzip -q "$LW/omni.ja" 2>/dev/null || true
[ -f modules/Troubleshoot.sys.mjs ] || { echo "Could not unpack the toolkit omni.ja; stopping"; exit 1; }
find localization chrome \( -name "*.ftl" -o -name "*.properties" -o -name "*.dtd" \) -print0 \
  | xargs -0 grep -lZ "LibreWolf" 2>/dev/null | xargs -0r sed -i 's/LibreWolf/LibreDuck/g' || true
sed -i 's/LibreWolf/LibreDuck/g' chrome/toolkit/content/global/buildconfig.html
sed -i 's/^      name: Services.appinfo.name,$/      name: "LibreDuck",/' modules/Troubleshoot.sys.mjs
zip -qr0 -X -D "$T/tk.ja" .
install -m644 "$T/tk.ja" "$LW/omni.ja"
cd /

# The lines under the version number in the About window and in Troubleshooting Information
DIST="$LW/distribution/distribution.ini"
if [ -f "$DIST" ]; then
  sed -i -e 's/^about=.*/about=LibreDuck/' -e 's/^id=.*/id=libreduck/' -e 's/"LibreWolf Community"/"LibreDuck"/' "$DIST"
fi

# Window icons used by X11 apps
for s in 16 32 48 64 128; do
  f="$LW/browser/chrome/icons/default/default$s.png"
  [ -f "$f" ] && rsvg-convert -w $s -h $s "$(logo_for $s)" -o "$f"
done
echo "LibreDuck name and logo applied to $LW"
