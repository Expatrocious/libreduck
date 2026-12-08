#!/usr/bin/env python3
"""Rebrands LibreDuck's copy of LibreWolf's browser files. Called by install.sh.

It never changes the LibreWolf install. It reads LibreWolf's browser/omni.ja, renames the product
in the interface text (LibreWolf -> LibreDuck), swaps in the duck artwork, and writes the result,
plus the window icons and the distribution settings, into LibreDuck's own copy.

usage: rebrand.py --librewolf /usr/lib/librewolf --out ~/.local/lib/libreduck.new --icons icons/
"""
import argparse
import base64
import json
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

TEXT_TYPES = {".ftl", ".properties", ".dtd", ".xhtml"}
OLD, NEW = b"LibreWolf", b"LibreDuck"
REPO = "https://github.com/Expatrocious/libreduck"
WORDMARK = ('<svg xmlns="http://www.w3.org/2000/svg" width="336" height="48" viewBox="0 0 336 48">'
            '<text x="0" y="36" font-family="sans-serif" font-size="36" font-weight="700" '
            'fill="context-fill">LibreDuck</text></svg>\n')


def png_size(path):
    with open(path, "rb") as f:
        head = f.read(24)
    if head[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    return struct.unpack(">II", head[16:24])


def duck_png(icons, width, height, scratch):
    """The duck artwork for a width x height slot."""
    exact = icons / (f"libreduck-{width}.png" if width == height else f"about-{width}x{height}.png")
    if exact.exists():
        return exact
    biggest = icons / "libreduck-512.png"
    magick = shutil.which("magick") or shutil.which("convert")
    if magick:  # a size LibreWolf added later: render it
        out = scratch / f"duck-{width}x{height}.png"
        subprocess.run([magick, str(biggest), "-resize", f"{width}x{height}", "-background", "none",
                        "-gravity", "center", "-extent", f"{width}x{height}", f"PNG32:{out}"], check=True)
        return out
    sizes = sorted(int(p.stem.split("-")[1]) for p in icons.glob("libreduck-*.png"))
    for size in sizes:
        if size >= max(width, height):
            return icons / f"libreduck-{size}.png"
    return biggest


def duck_svg(png, size):
    data = base64.b64encode(png.read_bytes()).decode()
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" viewBox="0 0 {size} {size}">'
            f'<image width="{size}" height="{size}" href="data:image/png;base64,{data}"/></svg>\n')


def must_replace(text, old, new, label):
    if old not in text:
        sys.exit(f"rebrand: expected anchor missing while patching {label}")
    return text.replace(old, new, 1)


EXTENSIONS_PANEL_JS = r"""
  _widgetIdForAddonId(addonId) {
    const policy = WebExtensionPolicy.getByID(addonId);
    const ba = policy ? this.browserActionFor(policy) : null;
    if (ba?.id) {
      return ba.id;
    }
    const base = addonId.toLowerCase().replace(/[^a-z0-9_-]/g, "_");
    return `${base}-browser-action`;
  },

  _refreshLibreDuckExtensionsIfOpen() {
    if (this._listView && this.isPanelOpen()) {
      this.renderLibreDuckExtensionsList(this._listView);
    }
  },

  onEnabled() {
    this._refreshLibreDuckExtensionsIfOpen();
  },

  onDisabled() {
    this._refreshLibreDuckExtensionsIfOpen();
  },

  onInstalled() {
    this._refreshLibreDuckExtensionsIfOpen();
  },

  onUninstalled() {
    this._refreshLibreDuckExtensionsIfOpen();
  },

  onWidgetRemoved(aWidgetId) {
    if (CustomizableUI.isWebExtensionWidget(aWidgetId)) {
      this.updateAttention();
      this._refreshLibreDuckExtensionsIfOpen();
    }
  },

  async renderLibreDuckExtensionsList(panelview) {
    const container = panelview?.querySelector("#libreduck-extensions-list");
    if (!container) {
      return;
    }
    const token = (this._ldRenderToken = (this._ldRenderToken || 0) + 1);
    const allAddons = await AddonManager.getAddonsByTypes(["extension"]);
    if (token !== this._ldRenderToken) {
      return;
    }

    const addons = allAddons.filter(a => !a.hidden && !a.isSystem && !a.isBuiltin);
    addons.sort((a, b) => a.name.localeCompare(b.name));

    panelview.toggleAttribute("data-ld-has-extensions", addons.length > 0);
    if (addons.length > 0) {
      this._updateEmptyStateBox({ panelview, hidden: true });
    }

    const htmlNS = "http://www.w3.org/1999/xhtml";
    const svgNS = "http://www.w3.org/2000/svg";
    const html = tag => document.createElementNS(htmlNS, tag);

    const rows = [];
    for (const addon of addons) {
      const isOn = !addon.userDisabled;
      const policy = WebExtensionPolicy.getByID(addon.id);
      const inPrivateBlocked =
        PrivateBrowsingUtils.isWindowPrivate(window) &&
        isOn &&
        Boolean(policy && !policy.canAccessWindow(window));
      const ba = policy ? this.browserActionFor(policy) : null;
      const widgetId = this._widgetIdForAddonId(addon.id);
      const placement = CustomizableUI.getPlacementOfWidget(widgetId);
      const canPin = Boolean(ba?.widget || placement);
      const isPinned = Boolean(
        placement && placement.area === CustomizableUI.AREA_NAVBAR
      );
      const canTogglePower = Boolean(
        addon.permissions &
          (isOn ? AddonManager.PERM_CAN_DISABLE : AddonManager.PERM_CAN_ENABLE)
      );

      const row = html("div");
      row.className = "ld-ext-row" + (isOn ? "" : " is-off");
      row.dataset.extensionId = addon.id;
      row.setAttribute("closemenu", "none");

      const mainBtn = html("button");
      mainBtn.type = "button";
      mainBtn.className = "ld-ext-main";
      mainBtn.setAttribute("closemenu", "none");
      const canActivate = Boolean(
        isOn && !inPrivateBlocked && (ba || addon.optionsURL)
      );
      mainBtn.disabled = !canActivate;
      if (canActivate) {
        mainBtn.title = ba ? `Open ${addon.name}` : `${addon.name} options`;
      }

      const icon = html("img");
      icon.className = "ld-ext-icon";
      icon.alt = "";
      icon.src =
        AddonManager.getPreferredIconURL(addon, 32, window) ||
        "chrome://mozapps/skin/extensions/extensionGeneric.svg";

      const textWrap = html("span");
      textWrap.className = "ld-ext-text";
      const nameEl = html("span");
      nameEl.className = "ld-ext-name";
      nameEl.textContent = addon.name;
      textWrap.appendChild(nameEl);

      if (!isOn || inPrivateBlocked) {
        const subEl = html("span");
        subEl.className = "ld-ext-sub";
        subEl.textContent = !isOn ? "Off" : "Not active in private windows";
        textWrap.appendChild(subEl);
      }

      mainBtn.append(icon, textWrap);
      mainBtn.addEventListener("click", async event => {
        event.preventDefault();
        event.stopPropagation();
        if (!isOn || inPrivateBlocked) {
          return;
        }
        const livePolicy = WebExtensionPolicy.getByID(addon.id);
        const liveBa = livePolicy ? this.browserActionFor(livePolicy) : null;
        if (liveBa) {
          await PanelMultiView.hidePopup(this.panel);
          liveBa.triggerAction(window);
        } else if (addon.optionsURL) {
          await PanelMultiView.hidePopup(this.panel);
          openTrustedLinkIn(addon.optionsURL, "tab");
        }
      });

      const pinBtn = html("button");
      pinBtn.type = "button";
      pinBtn.className = "ld-ext-pin" + (isPinned ? " is-pinned" : "");
      pinBtn.dataset.extensionId = addon.id;
      pinBtn.setAttribute("closemenu", "none");
      pinBtn.setAttribute("aria-pressed", String(isPinned));
      pinBtn.disabled = !canPin;
      pinBtn.title = !canPin
        ? "No toolbar button"
        : isPinned
          ? "Unpin from toolbar"
          : "Pin to toolbar";

      const pinSvg = document.createElementNS(svgNS, "svg");
      pinSvg.setAttribute("width", "15");
      pinSvg.setAttribute("height", "15");
      pinSvg.setAttribute("viewBox", "0 0 16 16");
      pinSvg.setAttribute("aria-hidden", "true");
      const pinPath = document.createElementNS(svgNS, "path");
      pinPath.setAttribute("fill", "currentColor");
      pinPath.setAttribute(
        "d",
        "M9.828.722a.5.5 0 0 1 .354.146l4.95 4.95a.5.5 0 0 1 0 .707c-.48.48-1.072.588-1.503.588-.177 0-.335-.018-.46-.039l-3.134 3.134a6 6 0 0 1 .16 1.013c.046.702-.032 1.687-.72 2.375a.5.5 0 0 1-.707 0l-2.829-2.828-3.182 3.182a.5.5 0 1 1-.707-.708l3.182-3.182L2.398 7.232a.5.5 0 0 1 0-.707c.688-.688 1.673-.767 2.375-.72a6 6 0 0 1 1.013.16l3.134-3.133a3 3 0 0 1-.04-.461c0-.43.109-1.022.589-1.503a.5.5 0 0 1 .353-.146z"
      );
      pinSvg.appendChild(pinPath);
      pinBtn.appendChild(pinSvg);

      pinBtn.addEventListener("click", event => {
        event.preventDefault();
        event.stopPropagation();
        const curWidgetId = this._widgetIdForAddonId(addon.id);
        const curPlacement = CustomizableUI.getPlacementOfWidget(curWidgetId);
        const livePolicy = WebExtensionPolicy.getByID(addon.id);
        const liveBa = livePolicy ? this.browserActionFor(livePolicy) : null;
        if (!liveBa?.widget && !curPlacement) {
          return;
        }
        const nextPin = !(
          curPlacement && curPlacement.area === CustomizableUI.AREA_NAVBAR
        );
        if (nextPin) {
          this._maybeMoveWidgetNodeBack(curWidgetId);
        }
        this.pinToToolbar(curWidgetId, nextPin);
        this.renderLibreDuckExtensionsList(panelview);
      });

      const toggleBtn = html("button");
      toggleBtn.type = "button";
      toggleBtn.className = "ld-ext-toggle" + (isOn ? " is-on" : "");
      toggleBtn.dataset.extensionId = addon.id;
      toggleBtn.setAttribute("closemenu", "none");
      toggleBtn.setAttribute("role", "switch");
      toggleBtn.setAttribute("aria-checked", String(isOn));
      toggleBtn.disabled = !canTogglePower;
      toggleBtn.title = isOn ? "Turn off extension" : "Turn on extension";
      const knob = html("span");
      knob.className = "ld-ext-toggle-knob";
      toggleBtn.appendChild(knob);

      toggleBtn.addEventListener("click", async event => {
        event.preventDefault();
        event.stopPropagation();
        if (!canTogglePower) {
          return;
        }
        toggleBtn.disabled = true;
        try {
          if (addon.userDisabled) {
            await addon.enable();
          } else {
            await addon.disable();
          }
        } finally {
          this.renderLibreDuckExtensionsList(panelview);
          setTimeout(() => this._refreshLibreDuckExtensionsIfOpen(), 120);
          setTimeout(() => this._refreshLibreDuckExtensionsIfOpen(), 400);
        }
      });

      row.append(mainBtn, pinBtn, toggleBtn);
      rows.push(row);
    }

    container.replaceChildren(...rows);
  },
"""

EXTENSIONS_PANEL_CSS = """
/* LibreDuck Chrome-style Extensions popup */
#unified-extensions-view {
  min-width: 360px;
}

#unified-extensions-view[data-ld-has-extensions] :is(
  #overflowed-extensions-list,
  #unified-extensions-area,
  .unified-extensions-list,
  #unified-extensions-empty-state
) {
  height: 0 !important;
  min-height: 0 !important;
  max-height: 0 !important;
  overflow: hidden !important;
  opacity: 0 !important;
  pointer-events: none !important;
  margin: 0 !important;
  padding: 0 !important;
}

#libreduck-extensions-list {
  display: flex;
  flex-direction: column;
  gap: 3px;
  padding: 4px 6px 6px;
}

.ld-ext-row {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 4px 6px;
  border-radius: 10px;
}

.ld-ext-row:hover {
  background: color-mix(in srgb, currentColor 8%, transparent);
}

.ld-ext-main {
  appearance: none;
  border: 0;
  background: transparent;
  color: inherit;
  display: flex;
  align-items: center;
  gap: 10px;
  flex: 1;
  min-width: 0;
  padding: 4px;
  border-radius: 8px;
  text-align: left;
  cursor: pointer;
  font: inherit;
}

.ld-ext-main:disabled,
.ld-ext-row.is-off .ld-ext-main {
  cursor: default;
}

.ld-ext-icon {
  width: 22px;
  height: 22px;
  flex-shrink: 0;
  object-fit: contain;
}

.ld-ext-row.is-off .ld-ext-icon {
  opacity: 0.42;
  filter: grayscale(1);
}

.ld-ext-text {
  display: flex;
  flex-direction: column;
  min-width: 0;
  flex: 1;
}

.ld-ext-name {
  font-size: 13px;
  font-weight: 500;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.ld-ext-row.is-off .ld-ext-name {
  opacity: 0.58;
}

.ld-ext-sub {
  font-size: 11px;
  opacity: 0.56;
  line-height: 1.2;
}

.ld-ext-pin {
  appearance: none;
  width: 30px;
  height: 30px;
  border-radius: 8px;
  border: 1px solid transparent;
  background: transparent;
  color: color-mix(in srgb, currentColor 60%, transparent);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  cursor: pointer;
  padding: 0;
}

.ld-ext-pin:hover:not(:disabled) {
  background: color-mix(in srgb, currentColor 12%, transparent);
  color: inherit;
}

.ld-ext-pin.is-pinned {
  color: #de5833;
  background: rgba(222, 88, 51, 0.14);
  border-color: rgba(222, 88, 51, 0.34);
}

.ld-ext-pin:disabled {
  opacity: 0.25;
  cursor: default;
}

.ld-ext-toggle {
  appearance: none;
  position: relative;
  width: 36px;
  height: 20px;
  border-radius: 999px;
  border: 1px solid color-mix(in srgb, currentColor 24%, transparent);
  background: color-mix(in srgb, currentColor 18%, transparent);
  padding: 0;
  flex-shrink: 0;
  cursor: pointer;
}

.ld-ext-toggle.is-on {
  background: #de5833;
  border-color: #de5833;
}

.ld-ext-toggle:disabled {
  opacity: 0.4;
  cursor: default;
}

.ld-ext-toggle-knob {
  position: absolute;
  top: 2px;
  left: 2px;
  width: 14px;
  height: 14px;
  border-radius: 50%;
  background: #ffffff;
  box-shadow: 0 1px 2px rgba(0, 0, 0, 0.35);
  transition: transform 140ms ease;
  pointer-events: none;
}

.ld-ext-toggle.is-on .ld-ext-toggle-knob {
  transform: translateX(16px);
}
"""


def patch_extensions_panel(tree):
    """Turn the toolbar Extensions button into a Chrome-style dropdown with in-place Pin and On/Off toggles."""
    xhtml_path = tree / "chrome/browser/content/browser/browser.xhtml"
    xhtml = xhtml_path.read_text()
    xhtml = must_replace(
        xhtml,
        '<html:div id="unified-extensions-messages-container">\n'
        '            <!-- messages will be inserted here -->\n'
        '          </html:div>',
        '<html:div id="unified-extensions-messages-container">\n'
        '            <!-- messages will be inserted here -->\n'
        '          </html:div>\n\n'
        '          <html:div id="libreduck-extensions-list" closemenu="none"></html:div>',
        "browser.xhtml unified-extensions-view",
    )
    xhtml_path.write_text(xhtml)

    addons_path = tree / "chrome/browser/content/browser/browser-addons.js"
    js = addons_path.read_text()
    js = must_replace(
        js,
        "    AddonManager.addManagerListener(this);",
        "    AddonManager.addManagerListener(this);\n    AddonManager.addAddonListener(this);",
        "browser-addons.js init()",
    )
    js = must_replace(
        js,
        "    AddonManager.removeManagerListener(this);",
        "    AddonManager.removeManagerListener(this);\n    AddonManager.removeAddonListener(this);",
        "browser-addons.js uninit()",
    )
    js = must_replace(
        js,
        "      container.removeChild(this._messageBarQuarantinedDomain);\n"
        "      this._messageBarQuarantinedDomain = null;\n"
        "    }\n"
        "  },\n\n"
        "  onPanelViewHiding(panelview) {",
        "      container.removeChild(this._messageBarQuarantinedDomain);\n"
        "      this._messageBarQuarantinedDomain = null;\n"
        "    }\n\n"
        "    this.renderLibreDuckExtensionsList(panelview);\n"
        "  },\n\n"
        "  onPanelViewHiding(panelview) {",
        "browser-addons.js onPanelViewShowing()",
    )
    js = must_replace(
        js,
        "        // The button should directly open `about:addons` when the user does not\n"
        "        // have any active extensions listed in the unified extensions panel,\n"
        "        // and no alternative content is available for display in the panel.\n"
        "        const policies = this.getActivePolicies();\n"
        "        if (\n"
        "          policies.length &&\n"
        "          !this.hasExtensionsInPanel(policies) &&\n"
        "          !this.isPrivateWindowMissingExtensionsWithoutPBMAccess() &&\n"
        "          !(await this.getDisabledExtensionsInfo()).isAnyDisabled\n"
        "        ) {\n"
        "          // This may happen if the user has pinned all of their extensions.\n"
        "          // In that case, the extensions panel is empty.\n"
        '          await BrowserAddonUI.openAddonsMgr("addons://list/extension");\n'
        "          return;\n"
        "        }",
        "        // LibreDuck: always open the Chrome-style extensions dropdown in place.",
        "browser-addons.js togglePanel()",
    )
    js = must_replace(
        js,
        "  onWidgetAdded(aWidgetId, aArea) {\n"
        "    if (CustomizableUI.isWebExtensionWidget(aWidgetId)) {\n"
        "      this.updateAttention();\n"
        "    }",
        "  onWidgetAdded(aWidgetId, aArea) {\n"
        "    if (CustomizableUI.isWebExtensionWidget(aWidgetId)) {\n"
        "      this.updateAttention();\n"
        "      this._refreshLibreDuckExtensionsIfOpen();\n"
        "    }",
        "browser-addons.js onWidgetAdded()",
    )
    js = must_replace(
        js,
        "  onWidgetMoved(aWidgetId) {\n"
        "    if (CustomizableUI.isWebExtensionWidget(aWidgetId)) {\n"
        "      this.updateAttention();\n"
        "    }\n"
        "  },",
        "  onWidgetMoved(aWidgetId) {\n"
        "    if (CustomizableUI.isWebExtensionWidget(aWidgetId)) {\n"
        "      this.updateAttention();\n"
        "      this._refreshLibreDuckExtensionsIfOpen();\n"
        "    }\n"
        "  },",
        "browser-addons.js onWidgetMoved()",
    )
    js = must_replace(
        js,
        "  showExtensionsButtonInToolbar() {",
        EXTENSIONS_PANEL_JS + "\n  showExtensionsButtonInToolbar() {",
        "browser-addons.js renderLibreDuckExtensionsList()",
    )
    addons_path.write_text(js)

    css_path = tree / "chrome/browser/skin/classic/browser/addons/unified-extensions.css"
    css_path.write_text(css_path.read_text() + "\n" + EXTENSIONS_PANEL_CSS)


def rebrand_jar(src, dest, icons, scratch):
    tree = scratch / "omni"
    tree.mkdir()
    # LibreWolf's jar starts with a preload header, so unzip warns (exit code 1 or 2) but extracts fine.
    run = subprocess.run(["unzip", "-q", "-o", str(src), "-d", str(tree)], capture_output=True)
    if run.returncode not in (0, 1, 2) or not (tree / "chrome/en-US/locale/branding/brand.properties").exists():
        sys.exit(f"rebrand: couldn't unpack {src}: {run.stderr.decode(errors='replace')[:300]}")

    texts = 0
    for path in tree.rglob("*"):
        if path.suffix in TEXT_TYPES and path.is_file():
            data = path.read_bytes()
            if OLD in data:
                path.write_bytes(data.replace(OLD, NEW))
                texts += 1

    images = 0
    branding = tree / "chrome/browser/content/branding"
    for path in sorted(branding.glob("*.png")):
        size = png_size(path)
        if size:
            shutil.copyfile(duck_png(icons, *size, scratch), path)
            images += 1
    for path in sorted(branding.glob("*.svg")):
        path.write_text(WORDMARK if "wordmark" in path.name else duck_svg(icons / "libreduck-256.png", 256))
        images += 1
    for path in tree.glob("chrome/browser/skin/classic/browser/preferences/category-librewolf.svg"):
        path.write_text(duck_svg(icons / "libreduck-64.png", 64))
        images += 1

    patch_extensions_panel(tree)

    jar = scratch / "omni.ja"
    subprocess.run(["zip", "-q", "-0", "-r", "-X", "-D", str(jar), "."], cwd=tree, check=True)
    check = subprocess.run(["unzip", "-p", str(jar), "chrome/en-US/locale/branding/brand.properties"],
                           capture_output=True)
    if b"brandShortName=LibreDuck" not in check.stdout:
        sys.exit("rebrand: the rebuilt omni.ja doesn't carry the LibreDuck name")
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(jar, dest)
    shutil.rmtree(tree)
    return texts, images


def write_distribution(librewolf, out):
    dist = out / "distribution"
    dist.mkdir(parents=True, exist_ok=True)
    source = librewolf / "distribution/policies.json"
    data = json.loads(source.read_text()) if source.exists() else {}
    policies = data.setdefault("policies", {})
    settings = policies.setdefault("ExtensionSettings", {})
    every = settings.get("*")
    if isinstance(every, dict) and isinstance(every.get("blocked_install_message"), str):
        every["blocked_install_message"] = every["blocked_install_message"].replace("LibreWolf", "LibreDuck")
    # The fire button closes private windows and runs a purple button inside them, so allow private browsing.
    settings["libreduck@local"] = {
        "installation_mode": "allowed",
        "private_browsing": True,
        "default_area": "navbar",
    }
    # DuckDuckGo Privacy Essentials: Email Protection (@duck.com), Privacy Dashboard, tracker blocking.
    settings["jid1-ZAdIEUB7XOzOJw@jetpack"] = {
        "install_url": "https://addons.mozilla.org/firefox/downloads/latest/jid1-ZAdIEUB7XOzOJw@jetpack/latest.xpi",
        "installation_mode": "normal_installed",
        "private_browsing": True,
        "default_area": "navbar",
    }
    policies.setdefault("AIControls", {})["SidebarChatbot"] = {"Value": "available"}
    policies.setdefault("FirefoxHome", {})["TopSites"] = True
    # Help > LibreDuck issues go to LibreDuck, not to LibreWolf's tracker.
    policies["SupportMenu"] = {"Title": "LibreDuck on GitHub", "URL": REPO + "/issues", "AccessKey": "L"}
    (dist / "policies.json").write_text(json.dumps(data, indent=2) + "\n")
    (dist / "distribution.ini").write_text(
        "[Global]\nid=libreduck\nversion=2.3\nabout=LibreDuck\n\n"
        "[Preferences]\napp.distributor=\"LibreDuck\"\napp.distributor.channel=libreduck\n"
        "app.partner.libreduck=libreduck\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--librewolf", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--icons", required=True, type=Path)
    args = ap.parse_args()

    with tempfile.TemporaryDirectory(prefix="libreduck-") as tmp:
        scratch = Path(tmp)
        texts, images = rebrand_jar(args.librewolf / "browser/omni.ja", args.out / "browser/omni.ja",
                                    args.icons, scratch)
        window_icons = 0
        for icon in sorted((args.librewolf / "browser/chrome/icons/default").glob("*.png")):
            size = png_size(icon)
            if size:
                target = args.out / "browser/chrome/icons/default" / icon.name
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(duck_png(args.icons, *size, scratch), target)
                window_icons += 1
    write_distribution(args.librewolf, args.out)
    print(f"renamed the product in {texts} interface files, replaced {images} logos and {window_icons} window icons")


if __name__ == "__main__":
    main()
