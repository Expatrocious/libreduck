"use strict";
// LibreDuck background: local bangs, local AI Ollama bridge, Fire Button, Fire Windows,
// Duck Player, link protection, toolbar icon painter, and start page routing.

// 1. Bangs: catch searches before they leave the browser and redirect locally.
browser.webRequest.onBeforeRequest.addListener(
  (details) => {
    const query = libreduckSearchQuery(details.url);
    const site = query === null ? "" : libreduckBang(query);
    return site ? { redirectUrl: site } : {};
  },
  { urls: LIBREDUCK_SEARCH_URLS, types: ["main_frame"] },
  ["blocking"]
);

// 2. Local AI bridge: Ollama refuses requests carrying a browser-extension Origin header (HTTP 403).
// Remove Origin strictly for LibreDuck's own extension requests to 127.0.0.1:11434 / localhost:11434.
// Regular websites remain blocked by Ollama and LibreWolf's local-network controls.
const OWN_HOST = new URL(browser.runtime.getURL("")).hostname;
browser.declarativeNetRequest.updateSessionRules({
  removeRuleIds: [1, 2],
  addRules: ["|http://127.0.0.1:11434/", "|http://localhost:11434/"].map((urlFilter, i) => ({
    id: i + 1,
    priority: 1,
    action: { type: "modifyHeaders", requestHeaders: [{ header: "origin", operation: "remove" }] },
    condition: { urlFilter, initiatorDomains: [OWN_HOST], resourceTypes: ["xmlhttprequest"] }
  }))
}).catch((e) => console.error("LibreDuck: couldn't set up the local AI bridge", e));

// 3. Start page: redirect about:home and about:newtab to LibreDuck's start page.
const START_PAGE = browser.runtime.getURL("newtab.html");
function showStartPage(tab) {
  if (tab && !tab.incognito && (tab.url === "about:home" || tab.url === "about:newtab")) {
    browser.tabs.update(tab.id, { url: START_PAGE, loadReplace: true }).catch(() => {});
  }
}
browser.tabs.onUpdated.addListener((tabId, change, tab) => {
  if (change.url) showStartPage(tab);
});
browser.tabs.query({}).then((tabs) => tabs.forEach(showStartPage));

// 4. Message router: Fire Button, Fire Windows, Fireproof sites, settings, and Duck Player.
let lastBurn = null;

browser.runtime.onMessage.addListener(async (msg, sender) => {
  if (msg.type && msg.type.startsWith("dp-")) return duckPlayerMessage(msg, sender);
  switch (msg.type) {
    case "burn": {
      let extraHosts = [];
      if (!msg.private && msg.scope === "everything" && (await getFireproof()).length) {
        extraHosts = await historyHosts();
      }
      let job;
      if (msg.private) job = burnPrivate(msg.windowId);
      else if (msg.scope === "fire-window") job = browser.windows.remove(msg.windowId);
      else job = burnNormal(msg.scope, msg.windowId);
      const done = job.then(async (r) => {
        if (extraHosts.length) {
          const fireproof = await getFireproof();
          await removeStorageForHosts(extraHosts.filter((h) => !isFireproof(h, fireproof)));
        }
        return r;
      });
      lastBurn = done;
      await done;
      return { ok: true };
    }
    case "burn-status":
      if (lastBurn) await safely("wait", () => lastBurn);
      return { done: true };
    case "burn-finished": {
      const tab = sender.tab;
      if (tab) {
        if (tab.incognito) {
          // Incognito burn: once the fire animation finishes, close all incognito tabs and the whole incognito window.
          const privateWins = (await browser.windows.getAll()).filter((w) => w.incognito);
          for (const pw of privateWins) {
            await safely("close private window", () => browser.windows.remove(pw.id));
          }
          await forgetClosed(true);
        } else {
          // Normal window: replace the animation tab with a normal new tab.
          const others = (await browser.tabs.query({ windowId: tab.windowId })).filter((t) => t.id !== tab.id);
          if (!others.some((t) => !t.pinned)) await browser.tabs.create({ windowId: tab.windowId, active: true });
          await safely("close burn tab", () => browser.tabs.remove(tab.id));
          await forgetClosed(false);
        }
      }
      return { ok: true };
    }
    case "open-fire-window":
      return openFireWindow();
    case "is-fire-window":
      return !!fireWindowOf(msg.windowId);
    case "get-settings":
      return settings();
    case "set-settings":
      return saveSettings(msg.patch || {});
    case "get-fireproof":
      return getFireproof();
    case "toggle-fireproof": {
      const site = siteOf(msg.host);
      if (!site) return getFireproof();
      let list = await getFireproof();
      list = list.includes(site) ? list.filter((s) => s !== site) : [...list, site].sort();
      await browser.storage.local.set({ fireproof: list });
      return list;
    }
    case "remove-fireproof": {
      const list = (await getFireproof()).filter((s) => s !== msg.site);
      await browser.storage.local.set({ fireproof: list });
      return list;
    }
    case "site-of":
      return siteOf(hostOf(msg.url));
  }
});

browser.commands.onCommand.addListener((name) => {
  if (name === "new-fire-window") openFireWindow();
});

// 5. Toolbar icon: orange flame in normal/Fire Windows, purple flame in private windows.
async function paintIcon(windowId) {
  const w = await safely("windows.get", () => browser.windows.get(windowId));
  if (!w) return;
  let path = "icons/fire.svg";
  let title = "Fire Button (Alt+Shift+F)";
  if (w.incognito) {
    path = "icons/fire-private.svg";
    title = "Private Fire Button (Alt+Shift+F)";
  } else if (fireWindowOf(windowId)) {
    title = "Fire Window: burn it (Alt+Shift+F)";
  }
  await safely("setIcon", () => browser.browserAction.setIcon({ windowId, path }));
  await safely("setTitle", () => browser.browserAction.setTitle({ windowId, title }));
}
browser.windows.onCreated.addListener((w) => paintIcon(w.id));
browser.windows.getAll().then((ws) => ws.forEach((w) => paintIcon(w.id)));

// 6. Startup: clean leftover Fire Windows, and burn everything if "Clear data on start" is enabled.
browser.runtime.onStartup.addListener(async () => {
  await queueFireCleanup(true);
  // Session restore can still be bringing tabs back; check again shortly.
  setTimeout(() => queueFireCleanup(true), 8000);
  const s = await loadSettings();
  if (!s.clearOnStart) return;
  // Give session restore a moment so the restored tabs are closed too.
  await new Promise((r) => setTimeout(r, 2500));
  const w = await safely("current window", () => browser.windows.getLastFocused({ windowTypes: ["normal"] }));
  if (w && !w.incognito) {
    lastBurn = burnNormal("everything", w.id);
    await safely("startup burn", () => lastBurn);
  }
});
queueFireCleanup(false);
