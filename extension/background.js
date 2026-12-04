// LibreDuck background: bangs, the fire button, and the bridge to the local AI model.

// 1. Bangs. Catch the search before it is sent and go straight to the site.
browser.webRequest.onBeforeRequest.addListener(
  (details) => {
    const query = libreduckSearchQuery(details.url);
    const site = query === null ? "" : libreduckBang(query);
    return site ? { redirectUrl: site } : {};
  },
  { urls: LIBREDUCK_SEARCH_URLS, types: ["main_frame"] },
  ["blocking"]
);

// 2. Fire. Always close private windows. Wipe browsing data. Optionally close normal tabs too.
// Saved passwords and bookmarks stay. Closing the browser never wipes anything; only this does.
async function burn(options) {
  const scope = (options && options.scope) || (options && options.closeAll === false ? "window" : "everything");
  const windows = await browser.windows.getAll({ windowTypes: ["normal"], populate: true });
  const privateWindows = windows.filter((w) => w.incognito);
  const current = windows.find((w) => w.focused) || windows.find((w) => !w.incognito);
  let keep = null;
  if (scope === "everything") {
    const home = windows.find((w) => !w.incognito && w.focused) || windows.find((w) => !w.incognito);
    keep = home
      ? (await browser.tabs.create({ windowId: home.id, active: true })).id
      : (await browser.windows.create({ incognito: false })).tabs[0].id;
    const doomed = (await browser.tabs.query({}))
      .filter((tab) => tab.id !== keep && !tab.incognito)
      .map((tab) => tab.id);
    if (doomed.length) await browser.tabs.remove(doomed);
  } else if (current && !current.incognito) {
    const tabs = scope === "tab"
      ? (current.tabs || []).filter((t) => t.active)
      : (current.tabs || []).filter((t) => !t.pinned);
    const ids = tabs.map((t) => t.id);
    if (ids.length) await browser.tabs.remove(ids);
  }
  for (const win of privateWindows) {
    try { await browser.windows.remove(win.id); } catch (e) {}
  }

  if (scope === "everything") {
    await browser.browsingData.remove({ since: 0 }, {
      cache: true,
      cookies: true,
      downloads: true,
      formData: true,
      history: true,
      indexedDB: true,
      localStorage: true,
      serviceWorkers: true
    });
  }

  // The "recently closed" list would still name the burned tabs.
  try {
    for (const item of await browser.sessions.getRecentlyClosed()) {
      if (item.tab) await browser.sessions.forgetClosedTab(item.tab.windowId, item.tab.sessionId);
      else if (item.window) await browser.sessions.forgetClosedWindow(item.window.sessionId);
    }
  } catch (e) {
    // Older browsers can't forget closed tabs; the data itself is already gone.
  }
  return { closedPrivateWindows: privateWindows.length, scope };
}

browser.runtime.onMessage.addListener((message) => {
  if (message && message.fire) return burn(message.fire === true ? {} : message.fire);
  return undefined;
});

// 3. Local AI bridge. Ollama turns away requests that carry a browser-extension Origin header
// (HTTP 403). A session rule removes that header from LibreDuck's own requests to the model on
// this computer, and from nothing else: other pages and add-ons are refused as before.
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

// 4. Start page. The browser's own home page (about:home) becomes the LibreDuck start page, at
// startup and when you press the Home button. New tabs open it already (see manifest.json).
const START_PAGE = browser.runtime.getURL("home.html");
function showStartPage(tab) {
  if (tab && !tab.incognito && (tab.url === "about:home" || tab.url === "about:newtab")) {
    browser.tabs.update(tab.id, { url: START_PAGE, loadReplace: true }).catch(() => {});
  }
}
browser.tabs.onUpdated.addListener((tabId, change, tab) => {
  if (change.url) showStartPage(tab);
});
browser.tabs.query({}).then((tabs) => tabs.forEach(showStartPage));
