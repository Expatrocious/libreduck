"use strict";
// Fire Windows: a normal-looking window with its own separate cookie jar (a temporary container).
// Nothing is shared with your other windows, and everything it saved is burned when it closes.
// Like DuckDuckGo's, a Fire Window never survives quitting the browser: if the browser brings one
// back when it restarts, it is closed and burned straight away.

const FIRE_WINDOW_NAME = "Fire Window";
const fireWindows = new Map(); // windowId -> { store, urls:Set } for Fire Windows open right now
const liveStores = new Set(); // containers of Fire Windows open right now
const openedThisSession = new Set(); // containers of Fire Windows opened since the browser started

// Every Fire Window container not yet burned, with the pages it visited, kept on disk so a quit or
// crash cannot leave one behind: { [cookieStoreId]: [url, ...] }
let pendingStores = null;
async function loadPending() {
  if (!pendingStores) {
    const { fireStores = {} } = await browser.storage.local.get("fireStores");
    pendingStores = fireStores;
  }
  return pendingStores;
}
async function savePending() {
  await browser.storage.local.set({ fireStores: pendingStores || {} });
}
// Containers already burned; a tab that still shows up in one is closed as well.
const burnedStores = new Set();
async function rememberStore(store) {
  await loadPending();
  if (!pendingStores[store]) pendingStores[store] = [];
  await savePending();
}
async function rememberUrl(store, url) {
  await loadPending();
  const list = pendingStores[store] || (pendingStores[store] = []);
  if (!list.includes(url) && list.length < 2000) {
    list.push(url);
    await savePending();
  }
}

async function openFireWindow() {
  const ci = await browser.contextualIdentities.create({ name: FIRE_WINDOW_NAME, color: "orange", icon: "circle" });
  liveStores.add(ci.cookieStoreId);
  openedThisSession.add(ci.cookieStoreId);
  await rememberStore(ci.cookieStoreId);
  const w = await browser.windows.create({ cookieStoreId: ci.cookieStoreId, url: "https://duckduckgo.com/" });
  fireWindows.set(w.id, { store: ci.cookieStoreId, urls: new Set() });
  paintIcon(w.id);
  return w.id;
}

function fireWindowOf(windowId) {
  return fireWindows.get(windowId);
}

async function burnFireStore(store, urls) {
  liveStores.delete(store);
  for (const type of ["cookies", "localStorage", "indexedDB", "serviceWorkers", "cache"]) {
    await safely("fire window " + type, () => browser.browsingData.remove({ cookieStoreId: store }, { [type]: true }));
  }
  await safely("remove container", () => browser.contextualIdentities.remove(store));
  // Fire Windows leave no history behind.
  await loadPending();
  const all = new Set([...(urls || []), ...(pendingStores[store] || [])]);
  for (const url of all) await safely("history", () => browser.history.deleteUrl({ url }));
  delete pendingStores[store];
  await savePending();
  burnedStores.add(store);
}

browser.windows.onRemoved.addListener(async (windowId) => {
  const fw = fireWindows.get(windowId);
  if (!fw) return;
  fireWindows.delete(windowId);
  await burnFireStore(fw.store, fw.urls);
  await forgetClosed(false);
});

// Remember what a Fire Window visited, so its history can be removed afterwards.
browser.tabs.onUpdated.addListener((tabId, info, tab) => {
  const fw = fireWindows.get(tab.windowId);
  if (fw && info.url && /^https?:/.test(info.url)) {
    fw.urls.add(info.url);
    rememberUrl(fw.store, info.url);
  }
});

// A tab that belongs to an old Fire Window (brought back by session restore after a quit or crash)
// is closed, and its container is burned once none of its tabs are left.
const burnTimers = new Map();
function scheduleStaleBurn(store) {
  clearTimeout(burnTimers.get(store));
  burnTimers.set(
    store,
    setTimeout(async () => {
      burnTimers.delete(store);
      if (liveStores.has(store)) return;
      const left = await browser.tabs.query({ cookieStoreId: store });
      if (left.length) await safely("close old fire tabs", () => browser.tabs.remove(left.map((t) => t.id)));
      await burnFireStore(store);
      await forgetClosed(false);
    }, 1500)
  );
}
browser.tabs.onCreated.addListener(async (tab) => {
  const store = tab.cookieStoreId;
  if (!store || !store.startsWith("firefox-container-") || liveStores.has(store)) return;
  await loadPending();
  if (!(store in pendingStores) && !burnedStores.has(store)) return;
  await safely("close old fire tab", () => browser.tabs.remove(tab.id));
  scheduleStaleBurn(store);
});

// Anything that loads in a Fire Window outside its container (a new tab, the address bar from
// the new tab page) is reopened inside the container so it cannot see your normal cookies.
browser.webRequest.onBeforeRequest.addListener(
  async (d) => {
    if (d.tabId < 0 || fireWindows.size === 0) return {};
    const tab = await safely("tabs.get", () => browser.tabs.get(d.tabId));
    if (!tab) return {};
    const fw = fireWindows.get(tab.windowId);
    if (!fw || d.cookieStoreId === fw.store) return {};
    await browser.tabs.create({ windowId: tab.windowId, cookieStoreId: fw.store, url: d.url, index: tab.index, active: tab.active });
    safely("tabs.remove", () => browser.tabs.remove(d.tabId));
    return { cancel: true };
  },
  { urls: ["http://*/*", "https://*/*"], types: ["main_frame"] },
  ["blocking"]
);

// "New Fire Window" in the dock and app-launcher menu opens this made-up address
// (.invalid never exists on the internet); LibreDuck catches it and opens a Fire Window instead.
browser.webRequest.onBeforeRequest.addListener(
  async (d) => {
    await safely("open fire window", () => openFireWindow());
    if (d.tabId >= 0) {
      const tab = await safely("tabs.get", () => browser.tabs.get(d.tabId));
      if (tab) {
        const others = (await browser.tabs.query({ windowId: tab.windowId })).filter((t) => t.id !== tab.id);
        if (others.length === 0) safely("close helper window", () => browser.windows.remove(tab.windowId));
        else safely("close helper tab", () => browser.tabs.remove(tab.id));
      }
    }
    return { cancel: true };
  },
  { urls: ["*://new-fire-window.libreduck.invalid/*"], types: ["main_frame"] },
  ["blocking"]
);

// Clean-ups run one after another, never at the same time.
let cleanupChain = Promise.resolve();
function queueFireCleanup(browserStarting) {
  cleanupChain = cleanupChain.then(() => cleanupStaleFireWindows(browserStarting)).catch((e) => console.warn("LibreDuck: cleanup", e));
  return cleanupChain;
}

// Old Fire Window containers: at browser start every one is closed and burned. When only the
// add-on restarts (an update), Fire Windows that are still open are kept and looked after again.
async function cleanupStaleFireWindows(browserStarting) {
  await loadPending();
  const named = (await safely("list containers", () => browser.contextualIdentities.query({ name: FIRE_WINDOW_NAME }))) || [];
  const stores = new Set([...Object.keys(pendingStores), ...named.map((ci) => ci.cookieStoreId)]);
  for (const store of stores) {
    if (openedThisSession.has(store) && liveStores.has(store)) continue; // opened just now: keep
    const tabs = await browser.tabs.query({ cookieStoreId: store });
    if (tabs.length && !browserStarting) {
      liveStores.add(store);
      for (const t of tabs) {
        if (!fireWindows.has(t.windowId)) fireWindows.set(t.windowId, { store, urls: new Set() });
        paintIcon(t.windowId);
      }
      continue;
    }
    for (const [wid, fw] of fireWindows) if (fw.store === store) fireWindows.delete(wid);
    liveStores.delete(store);
    if (tabs.length) await safely("close old fire tabs", () => browser.tabs.remove(tabs.map((t) => t.id)));
    await burnFireStore(store);
  }
}
