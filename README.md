# LibreDuck

A private browser for Linux with a fire button, bangs that never reach the search engine, and an AI sidebar with Duck.ai, a model on your own computer, or Claude. Built on [LibreWolf](https://librewolf.net).

![The LibreDuck start page](docs/start-page.png)

## Why it exists

DuckDuckGo's browser runs on Mac, Windows, iPhone and Android, but not on Linux. LibreDuck brings the parts worth having to Linux, on top of LibreWolf, a privacy-hardened version of Firefox.

## Features

- **Fire button (Alt+Shift+F).** Click the flame, choose **This tab**, **This window**, or **Everything**, and hit Burn (with a flame animation). Like DuckDuckGo's, Everything can be limited to **the last hour, 24 hours, 7 days or 4 weeks**: that period's history, downloads, form data and cookies go, and so do the cookies and site storage of the sites you opened in it; older history stays. LibreDuck remembers the range you picked. **Fireproof sites** keep their cookies and site storage so you stay signed in. Burning Everything also closes every private window. In private windows, clicking the **purple Fire Button** plays the purple flame animation, erases the private session, and closes all private tabs and the entire private window without touching normal windows. Saved passwords and bookmarks stay, and closing the browser keeps your tabs and sign-ins (optional "Clear data on start" in Settings).
- **Chrome-style Extensions menu.** Click the Extensions button on the top bar to pin/unpin extensions on the toolbar and toggle extensions on or off right inside the dropdown without navigating away to `about:addons`. The switches slide and the pins fill in place (rows are updated, never rebuilt).
- **Fire Windows (Alt+Shift+N).** Ephemeral container-isolated windows with their own cookies, burned automatically when closed and never restored after a restart.
- **Duck Player & Link protection.** Watch YouTube in a private player with no personalized ads (Ask / Always / Never in Settings), open real pages instead of Google AMP copies, and automatically strip tracking parameters (`utm_`, `fbclid`, `gclid`, and more).
- **Bangs, resolved on your computer.** `!yt cats`, `cats !yt` and `yt! cats` all go straight to YouTube. LibreDuck catches the search before it's sent, so the search engine never sees it. Works from the address bar and the start page (tested with DuckDuckGo and Google; Bing, Brave Search and Mojeek are handled the same way).
  Bangs: `!a` Amazon, `!aur` AUR, `!aw` Arch Wiki, `!ddg` DuckDuckGo, `!g` Google, `!gh` GitHub, `!gi` Google Images, `!imdb` IMDb, `!map` Google Maps, `!nf` Netflix, `!r` Reddit, `!so` Stack Overflow, `!w` Wikipedia, `!wa` Wolfram Alpha, `!x` or `!tw` X, `!yt` YouTube.
- **AI sidebar, like DuckDuckGo's.** The orange **Ask AI** button on the toolbar, right after the address bar (or `Ctrl+Shift+L`), opens **Ask LibreDuck** in a sidebar on the right; the button stays lit while it's open. Vertical tabs stay on the left, so the tabs and the AI each get their own side. With vertical tabs on, the sidebar button at the far left of the toolbar (or `Ctrl+Alt+Z`) collapses them to a strip of site icons and back, like Chrome, and LibreDuck remembers which you chose. Pick one of three:
  - **Duck.ai** (the default): DuckDuckGo's private AI chat, right in the sidebar, with LibreDuck's bar on it: **Summarize this page**, **Ask about this page** (the page goes into the question box) and **Screenshot** (a picture of the tab is attached, and goes only when you send it). Or just chat.
  - **This PC**: a local [Ollama](https://ollama.com) model on `127.0.0.1`, or a server of your own that answers like Ollama on port 11436 (both are listed when both run). A real chat about the open page (or, with **Use this page** off, about anything); nothing leaves your computer. Models that can see pictures also take a screenshot.
  - **Claude**: claude.ai with your own account, in a narrow window beside this one, with the page copied to paste in.

  If you select text first, the AI gets your selection instead of the whole page. The built-in Firefox chatbot sidebar (`Ctrl+Alt+X`, Claude by default) is also enabled.
- **Private new tab page & bigger toolbar.** Neutral dark UI, gray-duck start page with Favorites, frequently visited tiles, Duck.ai / Email Protection / New Fire Window chips, default-engine search + local bangs, and 40 px toolbar buttons with 22 px icons. Rounded popups and menus, LibreDuck-orange focus rings, short entrance and press animations everywhere (all switched off when the system asks for reduced motion).
- **LibreWolf + DuckDuckGo Privacy Essentials underneath:** telemetry off and locked, uBlock Origin, DuckDuckGo Privacy Essentials (Email Protection & Privacy Dashboard), HTTPS-only mode, automatic cookie-banner rejection, Global Privacy Control, and DuckDuckGo No-AI as the default search engine.
- **Leaves LibreWolf alone.** LibreDuck builds its own copy in your home folder from the LibreWolf you have installed. No sudo, nothing under `/usr` or `/etc` changes, and your normal LibreWolf keeps working.
- **Tested end to end:** `tests/run_tests.py` installs LibreDuck into a throwaway home folder, starts it headless and verifies the rebrand, start page, local bangs, Fire Button scopes and time ranges, Fireproof sites, private-window burning, Fire Windows, link-tracking cleanup, options, the interface (no dark squares behind icons, popups with nothing painted behind them, Extensions switches that slide in place, a restart that restores tabs without adding a blank one), and the AI sidebar: the Ask AI button, the right-hand sidebar beside left-hand vertical tabs, collapsing vertical tabs to icons (and still collapsed after a restart), Duck.ai with Summarize / Ask about this page / Screenshot, switching between the three AIs, and a chat with the local model (while websites remain blocked from `127.0.0.1:11434`).

| Fire button | Ask LibreDuck (AI on this PC) |
| --- | --- |
| ![The fire button](docs/fire.png) | ![Ask summarizing a page](docs/ask.png) |

## Is it more private than DuckDuckGo's browser?

There's no fair head-to-head, because DuckDuckGo's browser doesn't run on Linux. What can be said:

- **The AI can stay on your computer.** Duck.ai anonymizes chats, but they still travel through DuckDuckGo to an AI provider ([DuckDuckGo's help page](https://duckduckgo.com/duckduckgo-help-pages/duckai/ai-chat-privacy)). LibreDuck offers Duck.ai too, and in every mode the page or a screenshot is sent only when you press a button; choose **This PC** and nothing leaves your machine.
- **Bangs don't reach any search engine.** They're resolved inside the browser.
- **The rest is LibreWolf's** well-known hardening: telemetry disabled and locked, uBlock Origin, HTTPS-only.

The trade-offs, plainly:

- LibreDuck turns off LibreWolf's fingerprint resistance (`privacy.resistFingerprinting`), because it forces every website into light mode. Install with `./install.sh --strict` to keep it on.
- LibreDuck lets websites use 3D graphics (WebGL) without asking, so web games like YouTube Playables and Google's Pillowfort work. LibreWolf blocks WebGL behind a per-site prompt it keeps hidden, so games simply fail there. Websites still see a generic graphics card, not yours. `./install.sh --strict` keeps LibreWolf's prompt.
- LibreDuck keeps cookies and site data (so you stay signed in) until you press the fire button. Stock LibreWolf deletes them every time it closes.
- LibreDuck's own add-on isn't signed by Mozilla, so the LibreDuck profile allows unsigned add-ons. Only install add-ons you trust.

## Requirements

- Linux with [LibreWolf](https://librewolf.net/installation/) installed as a regular package (tested on Arch / Omarchy with LibreWolf 158). Flatpak, Snap and AppImage builds can't be used.
- `zip`, `unzip` and `python3` (Arch: `sudo pacman -S --needed zip unzip python`).
- Optional, for the AI on this PC: [Ollama](https://ollama.com) with a model, for example `ollama pull qwen3:8b` (about 5 GB; smaller models such as `qwen3:4b` work too; `gemma3:4b` can also read screenshots). Duck.ai and Claude need nothing installed.

## Install

```bash
git clone https://github.com/Expatrocious/libreduck
cd libreduck
./install.sh            # or: ./install.sh --strict
```

Open LibreDuck from your app menu, or run `libreduck`. If LibreWolf lives somewhere unusual: `LIBREWOLF_DIR=/path/to/librewolf ./install.sh`.

**After a LibreWolf update,** run `./install.sh` again. LibreDuck's copy of the interface files doesn't update by itself; the script rebuilds it in a few seconds and keeps your history, logins and add-ons.

Your own settings go in `~/.config/libreduck/profile/user-overrides.js` (same format as `user.js`). `install.sh` adds them every time it runs.

If you have a `librewolf.overrides.cfg` (`~/.config/librewolf/librewolf/` in LibreWolf 158), it applies to LibreDuck too, because LibreDuck runs your LibreWolf. LibreWolf also keeps a cached copy of it in each profile (`failover.jsc`) and uses that when the file is gone, so after removing a setting from the file, delete `~/.config/libreduck/profile/failover.jsc` as well.

## Uninstall

```bash
./uninstall.sh            # keeps your profile
./uninstall.sh --purge    # deletes it too
```

## How it works

- `install.sh` makes `~/.local/lib/libreduck`: links to your LibreWolf's files, plus real copies of the launcher and the interface bundle (`browser/omni.ja`), which `tools/rebrand.py` renames to LibreDuck and gives the duck artwork, the Chrome-style Extensions menu and the Ask AI toolbar button (`modules/LibreDuckAskButton.sys.mjs`, placed after the address bar once, then wherever you move it). The same module puts Firefox's sidebar button, which LibreWolf leaves off, at the far left once; `userChrome.css` hides it unless vertical tabs are on. It also patches the sidebar so its panel (Ask AI, history, bookmarks) opens on the right while the launcher and vertical tabs stay on the left; ticking "Show sidebar on the right" in the sidebar's settings puts both on the right, and `libreduck.sidebar.panelEnd` = false in `about:config` keeps the panel beside the launcher. Firefox-based browsers read their name and artwork from the folder their launcher sits in, so this rebrands LibreDuck without touching LibreWolf.
- The browser keeps a compiled copy of its interface in the profile and only throws it away when the LibreWolf version changes, so a LibreDuck update on the same LibreWolf would keep showing the old interface. `install.sh` leaves a `browser/.purgecaches` flag, and the next start rebuilds that cache (and deletes the flag).
- The profile lives in `~/.config/libreduck/profile`; `profile/user.js` holds LibreDuck's settings.
- `profile/userChrome.css` styles the browser around the pages. Its colors sit on `:root:not(svg)`, never a bare `:root`: every icon the interface draws is a little SVG document of its own, and a bare `:root` painted a dark square behind each one. Popups get their color through `--panel-background-color` (only their rounded content box is painted), not a background on the panel itself.
- LibreWolf turns on the browser's new built-in Fire button; `user.js` turns it off (`browser.fireButton.enabled`), since LibreDuck's Fire Button does the same job with Fireproof sites and Fire Windows, and two flames side by side was confusing.
- The add-on doesn't set the home page: that made every start add an empty tab after the restored ones. `about:home` and `about:newtab` are sent to the start page by `background.js` instead.
- `user.js` has the browser check the profile's add-ons at every start (`extensions.startupScanScopes`). Otherwise, after an update, it started the old add-on, swapped in the new one mid-startup, and a start page that was selected at shutdown came back loading forever (or not at all).
- `extension/` is the LibreDuck add-on: `bangs.js` (local bangs), `fire.js` / `popup.*` / `burn.*` (Fire Button, scopes, Fireproof sites, flame animation), `firewindow.js` (Fire Windows), `duckplayer*` / `yt-prompt.*` (Duck Player), `linkprotect.js` / `amp.js` (link & AMP protection), `newtab.*` (start page), `options.*` (settings), `sidebar.*` (Ask LibreDuck: the AI on this PC and Claude), `duckai-sidebar.js` (LibreDuck's bar on Duck.ai, only when Duck.ai is open in the sidebar), `page.js` (what the AI is given about the open page), and `background.js`. Duck.ai is loaded as the sidebar's own page rather than in a frame, so it runs exactly as it does in a tab.
- Ollama refuses requests from browser add-ons by default. Instead of asking you to change Ollama's settings, LibreDuck adds a session rule that removes the add-on's `Origin` header from its own requests to `127.0.0.1:11434`, and from nothing else.

## Run the tests

```bash
python3 tests/run_tests.py            # add --strict to test a strict install
```

They need LibreWolf and an internet connection. The Ask checks run when Ollama is serving a model and are skipped otherwise. Nothing appears on screen and your own LibreDuck isn't touched.

## Not affiliated

LibreDuck is an independent project, not made by or affiliated with DuckDuckGo or LibreWolf. DuckDuckGo is a trademark of Duck Duck Go, Inc. LibreDuck includes no LibreWolf files: it rebrands your local copy when you install it. The duck icon is original art.

## License

MIT, see [LICENSE](LICENSE). LibreWolf (MPL-2.0) and uBlock Origin (GPLv3) are separate projects that LibreDuck uses but doesn't include.

---

More self-hosted builds that replace paid apps: [expatrocious.github.io](https://expatrocious.github.io)
