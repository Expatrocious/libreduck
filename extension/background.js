"use strict";
// LibreDuck background: local bangs, local AI Ollama bridge, Fire Button, Fire Windows,
// Duck Player, link protection, toolbar icon painter, start page routing, and the AI sidebar.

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

// Answer only the messages handled here, so other LibreDuck pages (the sidebar) can answer theirs.
const ROUTED = new Set(["burn", "burn-status", "burn-finished", "open-fire-window", "is-fire-window", "get-settings",
  "set-settings", "get-fireproof", "toggle-fireproof", "remove-fireproof", "site-of",
  "ai-mode", "ai-where", "ai-page", "ai-shot", "ai-bar-test"]);
browser.runtime.onMessage.addListener((msg, sender) => {
  if (!msg || typeof msg.type !== "string") return undefined;
  if (msg.type.startsWith("dp-") || ROUTED.has(msg.type)) return route(msg, sender);
  return undefined;
});

async function route(msg, sender) {
  if (msg.type.startsWith("dp-")) return duckPlayerMessage(msg, sender);
  switch (msg.type) {
    case "burn": {
      let extraHosts = [];
      if (!msg.private && msg.scope === "everything" && !msg.since && (await getFireproof()).length) {
        extraHosts = await historyHosts();
      }
      let job;
      if (msg.private) job = burnPrivate(msg.windowId);
      else if (msg.scope === "fire-window") job = browser.windows.remove(msg.windowId);
      else job = burnNormal(msg.scope, msg.windowId, msg.since || 0);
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
    case "ai-mode":
      return setAiMode(msg.mode);
    case "ai-where":
      // Duck.ai's LibreDuck bar shows only in the sidebar, which isn't a tab.
      return { sidebar: !sender.tab, duck: await duckMark() };
    case "ai-page":
      try {
        return { page: await readTab(await aiTab()) };
      } catch (e) {
        return { error: e.message };
      }
    case "ai-shot":
      try {
        const win = await aiWindow();
        return { dataUrl: await browser.tabs.captureVisibleTab(win.id, { format: "jpeg", quality: 85 }) };
      } catch (e) {
        return { error: "LibreDuck can't take a picture of this tab." };
      }
    case "ai-bar-test":
      if (!sender.url || !sender.url.startsWith(browser.runtime.getURL(""))) return null;
      return pressAiBar(msg.press, msg.fill);
  }
}

// ---------- AI sidebar ----------
// Duck.ai opens as the sidebar's own page, so it runs as itself (as in a tab); duckai-sidebar.js adds
// LibreDuck's bar to it. The AI on this PC and Claude live on LibreDuck's sidebar.html.
const AI_MODES = ["duckai", "local", "claude"];
const DUCK_AI_PANEL = "https://duck.ai/";
async function setAiMode(mode) {
  if (!AI_MODES.includes(mode)) mode = "duckai";
  await browser.storage.local.set({ aiMode: mode });
  await browser.sidebarAction.setPanel({
    panel: mode === "duckai" ? DUCK_AI_PANEL : browser.runtime.getURL("sidebar.html")
  });
  return { mode };
}
browser.storage.local.get("aiMode").then(({ aiMode }) => setAiMode(aiMode || "duckai"));

// The window whose sidebar is asking: the focused one if its sidebar is open, else any with it open.
async function aiWindow() {
  const focused = await safely("last focused", () => browser.windows.getLastFocused({ windowTypes: ["normal"] }));
  if (focused && (await safely("isOpen", () => browser.sidebarAction.isOpen({ windowId: focused.id })))) return focused;
  for (const w of await browser.windows.getAll({ windowTypes: ["normal"] })) {
    if (await safely("isOpen", () => browser.sidebarAction.isOpen({ windowId: w.id }))) return w;
  }
  return focused;
}
async function aiTab() {
  const win = await aiWindow();
  if (!win) return null;
  const [tab] = await browser.tabs.query({ active: true, windowId: win.id });
  return tab || null;
}

let duckMarkUrl = "";
async function duckMark() {
  if (!duckMarkUrl) {
    const blob = await (await fetch(browser.runtime.getURL("icons/duck-48.png"))).blob();
    duckMarkUrl = await new Promise((resolve) => {
      const reader = new FileReader();
      reader.onload = () => resolve(reader.result);
      reader.onerror = () => resolve("");
      reader.readAsDataURL(blob);
    });
  }
  return duckMarkUrl;
}

// Duck.ai's bar keeps a line open to here, so the end-to-end tests can press its buttons.
const aiBars = new Set();
browser.runtime.onConnect.addListener((port) => {
  if (port.name !== "ai-bar" || port.sender.tab) return;
  aiBars.add(port);
  port.onDisconnect.addListener(() => aiBars.delete(port));
});
let barCalls = 0;
function pressAiBar(press, fill) {
  const [port] = [...aiBars].slice(-1);
  if (!port) return Promise.resolve({ ok: false, error: "no Duck.ai bar" });
  const id = ++barCalls;
  return new Promise((resolve) => {
    const done = (reply) => {
      if (reply.id !== id) return;
      port.onMessage.removeListener(done);
      resolve(reply);
    };
    port.onMessage.addListener(done);
    // Switching to another AI replaces Duck.ai in the sidebar, so the bar goes before it can answer.
    port.onDisconnect.addListener(() => resolve({ ok: true, left: true }));
    port.postMessage({ id, press, fill });
    setTimeout(() => resolve({ ok: false, error: "the Duck.ai bar didn't answer" }), 40000);
  });
}

// 4b. The duck in the address bar opens and closes the AI sidebar, like the Duck.ai button in
// DuckDuckGo's browser. It shows on web pages by itself; the start page needs it switched on.
browser.pageAction.onClicked.addListener(() => {
  browser.sidebarAction.toggle();
});
function showAskButton(tab) {
  if (tab && tab.url && tab.url.startsWith(START_PAGE)) {
    browser.pageAction.show(tab.id).catch(() => {});
  }
}
browser.tabs.onUpdated.addListener((tabId, change, tab) => {
  if (change.url || change.status === "complete") showAskButton(tab);
});
browser.tabs.query({}).then((tabs) => tabs.forEach(showAskButton));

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
