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

  _ldRowState(addon) {
    const isOn = !addon.userDisabled;
    const policy = WebExtensionPolicy.getByID(addon.id);
    const inPrivateBlocked =
      PrivateBrowsingUtils.isWindowPrivate(window) &&
      isOn &&
      Boolean(policy && !policy.canAccessWindow(window));
    const ba = policy ? this.browserActionFor(policy) : null;
    const placement = CustomizableUI.getPlacementOfWidget(
      this._widgetIdForAddonId(addon.id)
    );
    return {
      isOn,
      inPrivateBlocked,
      hasAction: Boolean(ba),
      canActivate: Boolean(isOn && !inPrivateBlocked && (ba || addon.optionsURL)),
      canPin: Boolean(ba?.widget || placement),
      isPinned: Boolean(placement && placement.area === CustomizableUI.AREA_NAVBAR),
      canTogglePower: Boolean(
        addon.permissions &
          (isOn ? AddonManager.PERM_CAN_DISABLE : AddonManager.PERM_CAN_ENABLE)
      ),
    };
  },

  // One row per extension. Rows are kept and updated in place (never rebuilt), so the switch
  // and the pin animate from their old state to the new one.
  _ldCreateRow(addonId, panelview) {
    const htmlNS = "http://www.w3.org/1999/xhtml";
    const svgNS = "http://www.w3.org/2000/svg";
    const html = (tag, className) => {
      const el = document.createElementNS(htmlNS, tag);
      if (className) {
        el.className = className;
      }
      return el;
    };

    const row = html("div", "ld-ext-row");
    row.dataset.extensionId = addonId;
    row.setAttribute("closemenu", "none");

    const mainBtn = html("button", "ld-ext-main");
    mainBtn.type = "button";
    mainBtn.setAttribute("closemenu", "none");
    const icon = html("img", "ld-ext-icon");
    icon.alt = "";
    const textWrap = html("span", "ld-ext-text");
    const nameEl = html("span", "ld-ext-name");
    const subEl = html("span", "ld-ext-sub");
    textWrap.append(nameEl, subEl);
    mainBtn.append(icon, textWrap);

    const pinBtn = html("button", "ld-ext-pin");
    pinBtn.type = "button";
    pinBtn.dataset.extensionId = addonId;
    pinBtn.setAttribute("closemenu", "none");
    const pinSvg = document.createElementNS(svgNS, "svg");
    pinSvg.setAttribute("width", "16");
    pinSvg.setAttribute("height", "16");
    pinSvg.setAttribute("viewBox", "0 0 16 16");
    pinSvg.setAttribute("aria-hidden", "true");
    const pinHead = document.createElementNS(svgNS, "path");
    pinHead.setAttribute("class", "ld-pin-head");
    pinHead.setAttribute("d", "M5.6 1.9h4.8M6.4 1.9v3.6L4 8.4v1.2h8V8.4L9.6 5.5V1.9z");
    const pinNeedle = document.createElementNS(svgNS, "path");
    pinNeedle.setAttribute("class", "ld-pin-needle");
    pinNeedle.setAttribute("d", "M8 9.6v4.5");
    pinSvg.append(pinHead, pinNeedle);
    pinBtn.appendChild(pinSvg);

    const toggleBtn = html("button", "ld-ext-toggle");
    toggleBtn.type = "button";
    toggleBtn.dataset.extensionId = addonId;
    toggleBtn.setAttribute("closemenu", "none");
    toggleBtn.setAttribute("role", "switch");
    toggleBtn.appendChild(html("span", "ld-ext-toggle-knob"));

    row.append(mainBtn, pinBtn, toggleBtn);
    row._ld = { mainBtn, icon, nameEl, subEl, pinBtn, toggleBtn };

    mainBtn.addEventListener("click", async event => {
      event.preventDefault();
      event.stopPropagation();
      const addon = row._ldAddon;
      if (!addon || !row._ldState?.canActivate) {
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

    pinBtn.addEventListener("click", event => {
      event.preventDefault();
      event.stopPropagation();
      const curWidgetId = this._widgetIdForAddonId(addonId);
      const curPlacement = CustomizableUI.getPlacementOfWidget(curWidgetId);
      const livePolicy = WebExtensionPolicy.getByID(addonId);
      const liveBa = livePolicy ? this.browserActionFor(livePolicy) : null;
      if (!liveBa?.widget && !curPlacement) {
        return;
      }
      const nextPin = !(
        curPlacement && curPlacement.area === CustomizableUI.AREA_NAVBAR
      );
      pinBtn.classList.toggle("is-pinned", nextPin);
      pinBtn.setAttribute("aria-pressed", String(nextPin));
      if (nextPin) {
        this._maybeMoveWidgetNodeBack(curWidgetId);
      }
      this.pinToToolbar(curWidgetId, nextPin);
      this.renderLibreDuckExtensionsList(panelview);
    });

    toggleBtn.addEventListener("click", event => {
      event.preventDefault();
      event.stopPropagation();
      if (!row._ldAddon || !row._ldState?.canTogglePower) {
        return;
      }
      // Show the new state at once so the switch slides; the add-on catches up. Quick repeated
      // clicks queue up in order, each one flipping from where the switch is now.
      const turnOn = !toggleBtn.classList.contains("is-on");
      toggleBtn.classList.toggle("is-on", turnOn);
      toggleBtn.setAttribute("aria-checked", String(turnOn));
      row.classList.toggle("is-off", !turnOn);
      row._ldPending = (row._ldPending || 0) + 1;
      row._ldChain = (row._ldChain || Promise.resolve())
        .then(() => (turnOn ? row._ldAddon.enable() : row._ldAddon.disable()))
        .catch(e => console.error("LibreDuck: couldn't switch", addonId, e))
        .finally(() => {
          row._ldPending--;
          if (!row._ldPending) {
            this.renderLibreDuckExtensionsList(panelview);
            setTimeout(() => this._refreshLibreDuckExtensionsIfOpen(), 400);
          }
        });
    });

    return row;
  },

  _ldUpdateRow(row, addon) {
    const st = this._ldRowState(addon);
    const { mainBtn, icon, nameEl, subEl, pinBtn, toggleBtn } = row._ld;
    row._ldAddon = addon;
    row._ldState = st;
    if (row._ldPending) {
      return; // a switch is in flight: keep showing where it is heading
    }
    row.classList.toggle("is-off", !st.isOn);

    mainBtn.disabled = !st.canActivate;
    mainBtn.title = st.canActivate
      ? st.hasAction
        ? `Open ${addon.name}`
        : `${addon.name} options`
      : "";
    const iconURL =
      AddonManager.getPreferredIconURL(addon, 32, window) ||
      "chrome://mozapps/skin/extensions/extensionGeneric.svg";
    if (icon.getAttribute("src") !== iconURL) {
      icon.setAttribute("src", iconURL);
    }
    if (nameEl.textContent !== addon.name) {
      nameEl.textContent = addon.name;
    }
    const sub = !st.isOn ? "Off" : st.inPrivateBlocked ? "Not active in private windows" : "";
    subEl.textContent = sub;
    subEl.hidden = !sub;

    pinBtn.classList.toggle("is-pinned", st.isPinned);
    pinBtn.setAttribute("aria-pressed", String(st.isPinned));
    pinBtn.disabled = !st.canPin;
    pinBtn.title = !st.canPin
      ? "No toolbar button"
      : st.isPinned
        ? "Unpin from toolbar"
        : "Pin to toolbar";

    toggleBtn.classList.toggle("is-on", st.isOn);
    toggleBtn.setAttribute("aria-checked", String(st.isOn));
    toggleBtn.disabled = !st.canTogglePower;
    toggleBtn.title = st.isOn ? "Turn off" : "Turn on";
  },

  async renderLibreDuckExtensionsList(panelview, animate = false) {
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

    const existing = new Map();
    for (const row of container.children) {
      existing.set(row.dataset.extensionId, row);
    }
    const rows = addons.map((addon, i) => {
      const row = existing.get(addon.id) || this._ldCreateRow(addon.id, panelview);
      this._ldUpdateRow(row, addon);
      row.style.setProperty("--ld-i", String(i));
      return row;
    });
    const unchanged =
      rows.length === container.children.length &&
      rows.every((row, i) => container.children[i] === row);
    if (!unchanged) {
      container.replaceChildren(...rows);
    }

    if (animate && !window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      container.classList.remove("ld-enter");
      container.getBoundingClientRect(); // restart the entrance animation
      container.classList.add("ld-enter");
      clearTimeout(this._ldEnterTimer);
      this._ldEnterTimer = setTimeout(() => container.classList.remove("ld-enter"), 260 + rows.length * 18);
    }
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
  gap: 2px;
  padding: 4px 6px 6px;
  --ld-accent: #de5833;
  --ld-ease: cubic-bezier(0.2, 0, 0, 1);
  --ld-spring: cubic-bezier(0.3, 1.35, 0.55, 1);
}

@keyframes ld-row-in {
  from {
    opacity: 0;
    transform: translateY(3px);
  }
}

#libreduck-extensions-list.ld-enter > .ld-ext-row {
  animation: ld-row-in 200ms var(--ld-ease) both;
  animation-delay: calc(var(--ld-i, 0) * 18ms);
}

.ld-ext-row {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 3px 6px 3px 3px;
  border-radius: 10px;
  transition: background-color 120ms var(--ld-ease);
}

.ld-ext-row:hover {
  background: color-mix(in srgb, currentColor 7%, transparent);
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
  padding: 5px 6px;
  border-radius: 8px;
  text-align: left;
  cursor: pointer;
  font: inherit;
  transition: background-color 120ms var(--ld-ease);
}

.ld-ext-main:not(:disabled):hover {
  background: color-mix(in srgb, currentColor 6%, transparent);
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
  transition: opacity 180ms var(--ld-ease), filter 180ms var(--ld-ease), transform 140ms var(--ld-ease);
}

.ld-ext-main:not(:disabled):active .ld-ext-icon {
  transform: scale(0.9);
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
  transition: opacity 180ms var(--ld-ease);
}

.ld-ext-row.is-off .ld-ext-name {
  opacity: 0.58;
}

.ld-ext-sub {
  font-size: 11px;
  opacity: 0.56;
  line-height: 1.2;
}

.ld-ext-sub[hidden] {
  display: none;
}

.ld-ext-pin {
  appearance: none;
  width: 30px;
  height: 30px;
  border-radius: 8px;
  border: 0;
  background: transparent;
  color: color-mix(in srgb, currentColor 55%, transparent);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  cursor: pointer;
  padding: 0;
  transition: background-color 120ms var(--ld-ease), color 160ms var(--ld-ease);
}

.ld-ext-pin svg {
  overflow: visible;
  transition: transform 220ms var(--ld-spring);
}

.ld-ext-pin .ld-pin-head,
.ld-ext-pin .ld-pin-needle {
  fill: transparent;
  stroke: currentColor;
  stroke-width: 1.35;
  stroke-linecap: round;
  stroke-linejoin: round;
  transition: fill 160ms var(--ld-ease);
}

.ld-ext-pin:hover:not(:disabled) {
  background: color-mix(in srgb, currentColor 12%, transparent);
  color: inherit;
}

.ld-ext-pin:active:not(:disabled) svg {
  transform: scale(0.85);
}

.ld-ext-pin.is-pinned {
  color: var(--ld-accent);
}

.ld-ext-pin.is-pinned:hover:not(:disabled) {
  background: rgba(222, 88, 51, 0.16);
  color: var(--ld-accent);
}

.ld-ext-pin.is-pinned .ld-pin-head {
  fill: currentColor;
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
  border: 1px solid color-mix(in srgb, currentColor 22%, transparent);
  background: color-mix(in srgb, currentColor 16%, transparent);
  padding: 0;
  flex-shrink: 0;
  cursor: pointer;
  transition: background-color 180ms var(--ld-ease), border-color 180ms var(--ld-ease);
}

.ld-ext-toggle:hover:not(:disabled) {
  background: color-mix(in srgb, currentColor 24%, transparent);
}

.ld-ext-toggle.is-on {
  background: var(--ld-accent);
  border-color: var(--ld-accent);
}

.ld-ext-toggle.is-on:hover:not(:disabled) {
  background: #e7683f;
  border-color: #e7683f;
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
  border-radius: 999px;
  background: #ffffff;
  box-shadow: 0 1px 2px rgba(0, 0, 0, 0.35);
  transition: transform 220ms var(--ld-spring), width 140ms var(--ld-ease);
  pointer-events: none;
}

.ld-ext-toggle.is-on .ld-ext-toggle-knob {
  transform: translateX(16px);
}

/* Pressing stretches the knob a little, like a phone switch. */
.ld-ext-toggle:active:not(:disabled) .ld-ext-toggle-knob {
  width: 18px;
}

.ld-ext-toggle.is-on:active:not(:disabled) .ld-ext-toggle-knob {
  transform: translateX(12px);
}

:is(.ld-ext-main, .ld-ext-pin, .ld-ext-toggle):focus-visible {
  outline: 2px solid var(--ld-accent);
  outline-offset: 1px;
}

@media (prefers-reduced-motion: reduce) {
  #libreduck-extensions-list,
  #libreduck-extensions-list * {
    transition-duration: 0s !important;
    animation: none !important;
  }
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
        "    this.renderLibreDuckExtensionsList(panelview, true);\n"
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


# The Ask AI button: a toolbar button right after the address bar, like the Duck.ai button in
# DuckDuckGo's browser. It opens and closes LibreDuck's AI sidebar (the add-on's sidebar_action),
# and looks pressed while that sidebar is open. A module, so it is made once for the whole browser
# and keeps no window alive; every window's startup asks for it.
ASK_BUTTON_MODULE = r"""/* LibreDuck: the Ask AI button (written by tools/rebrand.py). */
import { CustomizableUI } from "moz-src:///browser/components/customizableui/CustomizableUI.sys.mjs";

const ID = "libreduck-ask-button";
const SIDEBAR = "libreduck_local-sidebar-action";
const PLACED = "libreduck.askButton.placed";
const PANEL_END = "libreduck.sidebar.panelEnd";
const SIDEBAR_BUTTON_PLACED = "libreduck.sidebarButton.placed";
let made = false;

function isAskOpen(win) {
  const sidebar = win.SidebarController;
  return Boolean(sidebar && sidebar.isOpen && sidebar.currentID === SIDEBAR);
}

function show(node, open) {
  node.toggleAttribute("checked", open);
  node.setAttribute("aria-pressed", String(open));
}

export const LibreDuckAskButton = {
  init() {
    if (made) {
      return;
    }
    made = true;
    // The panel's side (see patch_sidebar_sides in tools/rebrand.py) follows this pref live.
    Services.prefs.addObserver(PANEL_END, () => {
      for (const win of Services.wm.getEnumerator("navigator:browser")) {
        win.SidebarController?.setPosition();
      }
    });
    CustomizableUI.createWidget({
      id: ID,
      type: "button",
      label: "Ask AI",
      tooltiptext: "Ask AI: Duck.ai, the AI on this PC, or Claude (Ctrl+Shift+L)",
      defaultArea: CustomizableUI.AREA_NAVBAR,
      onCommand(event) {
        // (ownerGlobal reads undefined from this module; the document's window doesn't.)
        const win = event.target.ownerDocument.defaultView;
        win.SidebarController?.toggle(SIDEBAR);
      },
      onCreated(node) {
        const win = node.ownerDocument.defaultView;
        const box = node.ownerDocument.getElementById("sidebar-box");
        box?.addEventListener("sidebar-show", (e) => show(node, e.detail?.viewId === SIDEBAR));
        box?.addEventListener("sidebar-hide", () => show(node, false));
        try {
          show(node, isAskOpen(win));
        } catch (e) {
          show(node, false);
        }
      },
    });
  },

  // Once, when a window has finished starting (its toolbar is laid out by then): move the button
  // from the end of the toolbar, where a new button goes, to right after the address bar. After
  // that it stays wherever the user moves it, or off the toolbar if they remove it.
  place() {
    this.placeSidebarButton();
    if (Services.prefs.getBoolPref(PLACED, false)) {
      return;
    }
    const urlbar = CustomizableUI.getPlacementOfWidget("urlbar-container");
    if (!urlbar || urlbar.area !== CustomizableUI.AREA_NAVBAR) {
      return;
    }
    const ask = CustomizableUI.getPlacementOfWidget(ID);
    if (!ask || ask.area === CustomizableUI.AREA_NAVBAR) {
      CustomizableUI.addWidgetToArea(ID, CustomizableUI.AREA_NAVBAR, urlbar.position + 1);
    }
    Services.prefs.setBoolPref(PLACED, true);
  },

  // Once: Firefox's sidebar button, which LibreWolf leaves off the toolbar, goes at the far end
  // above the vertical tabs (the left, or the right if the tabs are there). With vertical tabs it
  // collapses them to icons and back, like Chrome; userChrome.css hides it with horizontal tabs.
  // After that it stays wherever the user moves it, or off the toolbar if they remove it.
  placeSidebarButton() {
    if (Services.prefs.getBoolPref(SIDEBAR_BUTTON_PLACED, false)) {
      return;
    }
    if (!CustomizableUI.getPlacementOfWidget("sidebar-button")) {
      const start = Services.prefs.getBoolPref("sidebar.position_start", true);
      CustomizableUI.addWidgetToArea("sidebar-button", CustomizableUI.AREA_NAVBAR, start ? 0 : undefined);
    }
    Services.prefs.setBoolPref(SIDEBAR_BUTTON_PLACED, true);
  },
};
"""


def patch_ask_button(tree):
    """Add the Ask AI toolbar button (see ASK_BUTTON_MODULE) and its icon."""
    (tree / "modules/LibreDuckAskButton.sys.mjs").write_text(ASK_BUTTON_MODULE)
    icon = Path(__file__).resolve().parent.parent / "extension/icons/ask.svg"
    shutil.copyfile(icon, tree / "chrome/browser/skin/classic/browser/libreduck-ask.svg")
    init_path = tree / "chrome/browser/content/browser/browser-init.js"
    js = init_path.read_text()
    js = must_replace(
        js,
        "  onBeforeInitialXULLayout() {\n",
        "  onBeforeInitialXULLayout() {\n"
        "    // LibreDuck: the Ask AI button on the toolbar (made once, before the first window draws).\n"
        "    try {\n"
        "      ChromeUtils.importESModule(\"resource:///modules/LibreDuckAskButton.sys.mjs\").LibreDuckAskButton.init();\n"
        "    } catch (e) {\n"
        "      console.error(\"LibreDuck Ask AI button\", e);\n"
        "    }\n",
        "browser-init.js onBeforeInitialXULLayout()",
    )
    js = must_replace(
        js,
        "    this._handleURIToLoad();\n",
        "    this._handleURIToLoad();\n\n"
        "    // LibreDuck: the first time, move the Ask AI button to right after the address bar and\n"
        "    // put the sidebar button (collapse vertical tabs) at the far left.\n"
        "    try {\n"
        "      ChromeUtils.importESModule(\"resource:///modules/LibreDuckAskButton.sys.mjs\").LibreDuckAskButton.place();\n"
        "    } catch (e) {\n"
        "      console.error(\"LibreDuck Ask AI button\", e);\n"
        "    }\n",
        "browser-init.js _delayedStartup()",
    )
    init_path.write_text(js)


def patch_sidebar_sides(tree):
    """Vertical tabs on the left, the AI sidebar on the right. Firefox keeps the sidebar launcher
    (with vertical tabs) and its panel (Ask AI, history, bookmarks) on one side, set by
    sidebar.position_start. With the launcher on the left (the default), LibreDuck moves the panel
    to the other side of the page, like DuckDuckGo's Duck.ai sidebar. With "Show sidebar on the
    right" ticked, both go right as in Firefox. libreduck.sidebar.panelEnd = false turns this off."""
    path = tree / "chrome/browser/content/browser/sidebar/browser-sidebar.js"
    js = must_replace(
        path.read_text(),
        "    this.hideSwitcherPanel();\n\n    let content = SidebarController.browser.contentWindow;\n",
        "    // LibreDuck: the panel opens on the other side of the page from the launcher.\n"
        "    const panelEnd =\n"
        "      this._positionStart &&\n"
        "      this.sidebarRevampEnabled &&\n"
        "      Services.prefs.getBoolPref(\"libreduck.sidebar.panelEnd\", true);\n"
        "    contentArea.toggleAttribute(\"libreduck-panel-end\", panelEnd);\n"
        "    if (panelEnd) {\n"
        "      const last = browser.children.length;\n"
        "      document.getElementById(\"sidebar-splitter\").style.order = last + 1;\n"
        "      this._box.style.order = last + 2;\n"
        "      this._box.toggleAttribute(\"sidebar-positionend\", true);\n"
        "    }\n\n"
        "    this.hideSwitcherPanel();\n\n    let content = SidebarController.browser.contentWindow;\n",
        "browser-sidebar.js setPosition()",
    )
    path.write_text(js)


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
    patch_ask_button(tree)
    patch_sidebar_sides(tree)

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
        "[Global]\nid=libreduck\nversion=2.5\nabout=LibreDuck\n\n"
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
