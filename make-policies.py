#!/usr/bin/env python3
"""Merge LibreWolf's shipped policies with the DuckDuckGo-style changes. Prints the result."""
import json, os, sys
shipped = "/usr/lib/librewolf/distribution/policies.json"
xpi = os.path.expanduser("~/.local/share/librewolf-duck/libreduck.xpi")
data = json.load(open(shipped))
p = data["policies"]
p.pop("SupportMenu", None)
star = p.get("ExtensionSettings", {}).get("*", {})
if "blocked_install_message" in star:
    star["blocked_install_message"] = star["blocked_install_message"].replace("LibreWolf", "LibreDuck")   # LibreWolf's "LibreWolf Issue Tracker" Help-menu item
p.setdefault("AIControls", {})["SidebarChatbot"] = {"Value": "available"}
p.setdefault("FirefoxHome", {})["TopSites"] = True   # shortcut tiles on the new tab page, like DuckDuckGo favorites
p.setdefault("ExtensionSettings", {})["fire-button@librewolf-duck.local"] = {
    "install_url": "file://" + xpi,
    "installation_mode": "normal_installed",
    "private_browsing": True,
    "default_area": "navbar",
}
# DuckDuckGo's own add-on: Email Protection (@duck.com addresses), Privacy Dashboard, link-tracking protection
p["ExtensionSettings"]["jid1-ZAdIEUB7XOzOJw@jetpack"] = {
    "install_url": "https://addons.mozilla.org/firefox/downloads/latest/jid1-ZAdIEUB7XOzOJw@jetpack/latest.xpi",
    "installation_mode": "normal_installed",
    "private_browsing": True,
    "default_area": "navbar",
}
json.dump(data, sys.stdout, indent=2)
