# LibreDuck

A private browser for Linux with a fire button, bangs that never reach the search engine, and a page assistant that runs on your own computer. Built on [LibreWolf](https://librewolf.net).

![The LibreDuck start page](docs/start-page.png)

## Why it exists

DuckDuckGo's browser runs on Mac, Windows, iPhone and Android, but not on Linux. LibreDuck brings the parts worth having to Linux, on top of LibreWolf, a privacy-hardened version of Firefox.

## Features

- **Fire button.** Click the flame, then Burn: private windows close, and cookies, cache, history, downloads, form data and site storage are wiped. "Close all tabs too" is on by default. Saved passwords and bookmarks stay. Closing the browser keeps your history and sign-ins; only the fire button wipes them.
- **Bangs, resolved on your computer.** `!yt cats`, `cats !yt` and `yt! cats` all go straight to YouTube. LibreDuck catches the search before it's sent, so the search engine never sees it. Works from the address bar and the start page (tested with DuckDuckGo and Google; Bing, Brave Search and Mojeek are handled the same way).
  Bangs: `!a` Amazon, `!aur` AUR, `!aw` Arch Wiki, `!ddg` DuckDuckGo, `!g` Google, `!gh` GitHub, `!gi` Google Images, `!imdb` IMDb, `!map` Google Maps, `!nf` Netflix, `!r` Reddit, `!so` Stack Overflow, `!w` Wikipedia, `!wa` Wolfram Alpha, `!x` or `!tw` X, `!yt` YouTube.
- **Ask about any page, privately.** Ctrl+Shift+L opens a sidebar that summarizes the page you're on or answers questions about it, with an AI model running on your computer through [Ollama](https://ollama.com). The page text goes to 127.0.0.1 and nowhere else. Select some text first to ask about just that part. With no local model, it says so and offers Duck.ai as a button you choose to press.
- **A dark start page** that searches with the engine you pick in Settings > Search (DuckDuckGo out of the box), plus a dark browser and dark websites.
- **LibreWolf underneath:** telemetry off and locked, uBlock Origin, HTTPS-only mode, DuckDuckGo as the default search engine (the no-AI version, in LibreWolf 158).
- **Leaves LibreWolf alone.** LibreDuck builds its own copy in your home folder from the LibreWolf you have installed. No sudo, nothing under /usr changes, and your normal LibreWolf keeps working.
- **Tested end to end:** `tests/run_tests.py` installs LibreDuck into a throwaway home folder, starts it headless and runs 31 checks: the rebrand, bangs never reaching the search engine, the fire button wiping cookies, history, site storage and private windows, and Ask answering from a page with a local model while websites still can't use that model.

| Fire button | Ask (local AI) |
| --- | --- |
| ![The fire button](docs/fire.png) | ![Ask summarizing a page](docs/ask.png) |

## Is it more private than DuckDuckGo's browser?

There's no fair head-to-head, because DuckDuckGo's browser doesn't run on Linux. What can be said:

- **The AI part stays on your computer.** Duck.ai anonymizes chats, but they still travel through DuckDuckGo to an AI provider ([DuckDuckGo's help page](https://duckduckgo.com/duckduckgo-help-pages/duckai/ai-chat-privacy)). LibreDuck's Ask sends the page to the model on your own machine.
- **Bangs don't reach any search engine.** They're resolved inside the browser.
- **The rest is LibreWolf's** well-known hardening: telemetry disabled and locked, uBlock Origin, HTTPS-only.

The trade-offs, plainly:

- LibreDuck turns off LibreWolf's fingerprint resistance (`privacy.resistFingerprinting`), because it forces every website into light mode. Install with `./install.sh --strict` to keep it on.
- LibreDuck keeps cookies and site data (so you stay signed in) until you press the fire button. Stock LibreWolf deletes them every time it closes.
- LibreDuck's own add-on isn't signed by Mozilla, so the LibreDuck profile allows unsigned add-ons. Only install add-ons you trust.

## Requirements

- Linux with [LibreWolf](https://librewolf.net/installation/) installed as a regular package (tested on Arch / Omarchy with LibreWolf 158). Flatpak, Snap and AppImage builds can't be used.
- `zip`, `unzip` and `python3` (Arch: `sudo pacman -S --needed zip unzip python`).
- Optional, for Ask: [Ollama](https://ollama.com) with a model, for example `ollama pull qwen3:8b` (about 5 GB; smaller models such as `qwen3:4b` work too).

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

- `install.sh` makes `~/.local/lib/libreduck`: links to your LibreWolf's files, plus real copies of the launcher and the interface bundle (`browser/omni.ja`), which `tools/rebrand.py` renames to LibreDuck and gives the duck artwork. Firefox-based browsers read their name and artwork from the folder their launcher sits in, so this rebrands LibreDuck without touching LibreWolf.
- The profile lives in `~/.config/libreduck/profile`; `profile/user.js` holds LibreDuck's settings.
- `extension/` is the LibreDuck add-on: `bangs.js` and `background.js` (bangs, the fire button, the local AI bridge and the start page), `home.*` (start page), `fire.*` (the fire button's panel) and `sidebar.*` (Ask).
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
