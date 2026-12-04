# LibreDuck

LibreWolf, turned into a DuckDuckGo-style browser called LibreDuck.

## What you get
- **Fire Button** (Alt+Shift+F): close tabs and clear data for this tab, this window or everything. Fireproof the sites you want to stay signed in to.
- **Private Fire Button**: a separate, purple button in private windows that erases only the private session.
- **Fire Windows** (Alt+Shift+N): a window with its own cookies, erased when it closes. Fire Windows never come back after a restart.
- **Duck Player**: watch YouTube in a private player with no personalised ads.
- **Link protection**: opens the real page instead of Google AMP copies and strips tracking tags (utm_, fbclid, gclid and more).
- **DuckDuckGo's own add-on** (Email Protection, Privacy Dashboard) and uBlock Origin.
- **AI chatbot sidebar** (Claude by default; ChatGPT, Gemini and others can be picked).
- **No automatic wipe on close**: your history and logins stay until you press the Fire Button. Optional "clear data every time LibreDuck starts".
- **LibreDuck branding everywhere**: name, logo, About window, app launcher, dock and process name. Bigger toolbar buttons.

## Requirements
- An Arch-based Linux system (it installs the `librewolf` package with pacman). Built and tested on Omarchy (Hyprland).
- `zip`, `unzip`, `python3` and `rsvg-convert` (librsvg).

## Install
```sh
git clone <this repository> ~/.local/share/librewolf-duck
~/.local/share/librewolf-duck/install.sh
```
The folder must be `~/.local/share/librewolf-duck`. The installer asks for your password (it changes files of the installed LibreWolf), closes nothing by itself (quit LibreWolf with Ctrl+Q first) and opens LibreDuck at the end with your existing profile. LibreWolf updates re-apply the LibreDuck changes automatically (a pacman hook). Run the installer again any time.

## Undo
```sh
sudo pacman -S librewolf
sudo rm -rf /usr/local/bin/libreduck /usr/local/bin/librewolf /usr/local/lib/libreduck /etc/pacman.d/hooks/libreduck.hook /etc/librewolf/policies/policies.json
rm -f ~/.local/bin/libreduck ~/.local/share/applications/libreduck.desktop ~/.local/share/applications/librewolf.desktop
```

## Notes
- The LibreDuck add-on is not signed by Mozilla, so the settings allow unsigned add-ons.
- LibreDuck is a personal customization of LibreWolf (MPL 2.0) and is not affiliated with LibreWolf or DuckDuckGo.
