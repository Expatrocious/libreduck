# Work computer branch

This branch is LibreDuck as it is built on the work computer on 2026-12-04. It was made separately from `main`, so the two share no code: every file here replaces `main`'s. Nothing on `main` changed.

Compare the two and copy over what you want. Things the work computer's version has that `main` does not:

- Fire Button with choices (this tab, this window, everything), fireproofed sites, and a separate purple Fire Button for private windows
- Fire Windows: a window with its own cookies, erased when it closes
- Duck Player: YouTube in a private player
- Link protection: real pages instead of AMP copies, tracking tags removed
- DuckDuckGo's own add-on (Email Protection, Privacy Dashboard)
- An AI chatbot sidebar (Claude by default, others can be picked)
- Its own popup, options page and new tab page
- Rebranding the app itself (`rebrand.sh`, `branding/`, `desktop/`) and a pacman hook (`libreduck.hook`) that rebuilds it after a LibreWolf update
- Policies built by `make-policies.py`

Things only `main` has: the page assistant that runs on a local AI model through Ollama, bangs resolved inside the browser, the tests, and an install that stays in the home folder. The work computer's install uses sudo and writes to `/usr/local` and `/etc`.
