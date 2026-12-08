"use strict";
// Fire Button: close tabs and burn browsing data. Normal and private windows never touch each other's data.

async function getFireproof() {
  const { fireproof = [] } = await browser.storage.local.get("fireproof");
  return fireproof;
}

function isFireproof(host, fireproof) {
  if (!host) return false;
  host = host.replace(/^\./, "").replace(/:\d+$/, "").replace(/^www\./, "");
  return fireproof.some((fp) => host === fp || host.endsWith("." + fp));
}

async function normalStoreIds() {
  const stores = await browser.cookies.getAllCookieStores();
  const ids = stores.map((s) => s.id).filter((id) => id !== PRIVATE_STORE);
  if (!ids.includes("firefox-default")) ids.push("firefox-default");
  return ids;
}

async function allCookies(storeId) {
  return (
    (await safely("cookies.getAll", () =>
      browser.cookies.getAll({ storeId, firstPartyDomain: null, partitionKey: {} })
    )) || []
  );
}

function removeCookie(c) {
  const domain = c.domain.replace(/^\./, "");
  const details = {
    url: (c.secure ? "https://" : "http://") + domain + c.path,
    name: c.name,
    storeId: c.storeId,
  };
  if (c.firstPartyDomain !== undefined) details.firstPartyDomain = c.firstPartyDomain;
  if (c.partitionKey !== undefined) details.partitionKey = c.partitionKey;
  return safely("cookies.remove", () => browser.cookies.remove(details));
}

// Remove cookies in normal stores. matchHost(host) decides which go.
async function removeNormalCookies(matchHost) {
  for (const storeId of await normalStoreIds()) {
    const cookies = await allCookies(storeId);
    await Promise.all(cookies.filter((c) => matchHost(c.domain.replace(/^\./, ""))).map(removeCookie));
  }
}

// Remove site storage (localStorage, IndexedDB, service workers) for a list of hosts.
async function removeStorageForHosts(hosts) {
  if (!hosts.length) return;
  const expanded = new Set();
  for (const h of hosts) {
    expanded.add(h);
    const bare = h.replace(/:\d+$/, "");
    expanded.add(bare);
    if (bare !== "localhost" && !/^\d+(\.\d+){3}$/.test(bare) && !bare.includes(":")) expanded.add("www." + h);
  }
  const hostnames = [...expanded];
  for (const type of ["localStorage", "indexedDB", "serviceWorkers", "cookies"]) {
    await safely("storage " + type, () => browser.browsingData.remove({ hostnames }, { [type]: true }));
  }
}

async function removeHistoryForHosts(hosts) {
  if (!hosts.length) return;
  const items = await browser.history.search({ text: "", startTime: 0, maxResults: 1000000 });
  const wanted = new Set(hosts.map(siteOf));
  await Promise.all(
    items
      .filter((i) => wanted.has(siteOf(hostOf(i.url))))
      .map((i) => safely("history.deleteUrl", () => browser.history.deleteUrl({ url: i.url })))
  );
}

// Forget recently closed tabs and windows (only those closed after `since`, when given).
async function forgetClosed(privateOnly, since = 0) {
  const closed = (await safely("sessions", () => browser.sessions.getRecentlyClosed())) || [];
  for (const s of closed) {
    if (since && (s.lastModified || 0) < since) continue;
    if (s.tab && !!s.tab.incognito === privateOnly) {
      await safely("forgetClosedTab", () => browser.sessions.forgetClosedTab(s.tab.windowId, s.tab.sessionId));
    } else if (s.window && !!s.window.incognito === privateOnly) {
      await safely("forgetClosedWindow", () => browser.sessions.forgetClosedWindow(s.window.sessionId));
    }
  }
}

async function openBurnTab(windowId) {
  return browser.tabs.create({ windowId, url: browser.runtime.getURL("burn.html"), active: true });
}

// ---------- normal-window fire ----------
// scope: "tab", "window" or "everything". since (ms, optional): with "everything", clear only the
// time since then, like DuckDuckGo's "Last hour" ... "Last 4 weeks".
async function burnNormal(scope, windowId, since = 0) {
  const fireproof = await getFireproof();
  if (scope !== "everything") since = 0;
  // The sites opened in the time range, read before their history goes.
  const recentHosts = since
    ? [...new Set((await browser.history.search({ text: "", startTime: since, maxResults: 1000000 }))
        .map((i) => hostPortOf(i.url)).filter(Boolean))]
    : [];
  const win = await browser.windows.get(windowId, { populate: true });
  const everyWin = await browser.windows.getAll({ populate: true });
  const allWins = everyWin.filter((w) => !w.incognito);
  const privateWins = everyWin.filter((w) => w.incognito);

  let tabsToClose;
  if (scope === "tab") tabsToClose = win.tabs.filter((t) => t.active);
  else if (scope === "window") tabsToClose = win.tabs.filter((t) => !t.pinned);
  else tabsToClose = allWins.flatMap((w) => w.tabs.filter((t) => !t.pinned));

  const tabHosts = [...new Set(tabsToClose.map((t) => hostOf(t.url)).filter(Boolean))];
  const tabHostPorts = [...new Set(tabsToClose.map((t) => hostPortOf(t.url)).filter(Boolean))];

  // Keep the window alive and show the fire animation.
  const burnTab = await openBurnTab(windowId);

  // Close tabs (and other normal windows + all private windows for "everything").
  if (scope === "everything") {
    for (const w of allWins) {
      if (w.id !== windowId && !w.tabs.some((t) => t.pinned)) {
        await safely("windows.remove", () => browser.windows.remove(w.id));
      }
    }
    for (const pw of privateWins) {
      await safely("close private window", () => browser.windows.remove(pw.id));
    }
  }
  await safely("tabs.remove", () => browser.tabs.remove(tabsToClose.map((t) => t.id).filter((id) => id !== burnTab.id)));

  if (since) {
    // History, downloads and form data from the time range. The cache can't be split by time: all of it.
    for (const type of ["history", "downloads", "formData"]) {
      await safely(type, () => browser.browsingData.remove({ since }, { [type]: true }));
    }
    await safely("cache", () => browser.browsingData.remove({}, { cache: true }));
    // Cookies set in the time range, except Fireproof sites'.
    for (const storeId of await normalStoreIds()) {
      const hostnames = [...new Set((await allCookies(storeId)).map((c) => c.domain.replace(/^\./, "")))]
        .filter((h) => !isFireproof(h, fireproof));
      if (hostnames.length) {
        await safely("cookies since", () =>
          browser.browsingData.remove({ since, hostnames, cookieStoreId: storeId }, { cookies: true }));
      }
    }
    // Sites opened in the time range forget you (cookies and site storage), unless they're Fireproof.
    const targets = recentHosts.filter((h) => !isFireproof(h, fireproof));
    const targetSites = new Set(targets.map((h) => siteOf(h.replace(/:\d+$/, ""))));
    await removeNormalCookies((host) => targetSites.has(siteOf(host)) && !isFireproof(host, fireproof));
    await removeStorageForHosts(targets);
  } else if (scope === "everything") {
    // Gather existing cookie hosts BEFORE deleting cookies, in case Fireproof sites need per-host storage cleanup.
    const cookieHosts = new Set(tabHostPorts);
    if (fireproof.length > 0) {
      for (const storeId of await normalStoreIds()) {
        for (const c of await allCookies(storeId)) cookieHosts.add(c.domain.replace(/^\./, ""));
      }
    }
    // History, downloads, form data and cache: everything.
    for (const type of ["history", "downloads", "formData", "cache"]) {
      await safely(type, () => browser.browsingData.remove({}, { [type]: true }));
    }
    // Cookies: everything except Fireproof sites.
    await removeNormalCookies((host) => !isFireproof(host, fireproof));
    // Site storage.
    if (fireproof.length === 0) {
      for (const storeId of await normalStoreIds()) {
        for (const type of ["localStorage", "indexedDB", "serviceWorkers"]) {
          const ok = await safely(type, () =>
            browser.browsingData.remove({ cookieStoreId: storeId }, { [type]: true }).then(() => true)
          );
          if (!ok) await safely(type + " (unscoped)", () => browser.browsingData.remove({}, { [type]: true }));
        }
      }
    } else {
      // History hosts are handled by the caller (gathered before history was cleared).
      await removeStorageForHosts([...cookieHosts].filter((h) => !isFireproof(h, fireproof)));
    }
  } else {
    // Tab or window: clear data only for the sites that were open there.
    const targets = tabHostPorts.filter((h) => !isFireproof(h, fireproof));
    const targetSites = new Set(tabHosts.filter((h) => !isFireproof(h, fireproof)).map(siteOf));
    await removeNormalCookies((host) => targetSites.has(siteOf(host)) && !isFireproof(host, fireproof));
    await removeStorageForHosts(targets);
    await removeHistoryForHosts(tabHosts);
  }

  await forgetClosed(false, since);
  if (scope === "everything") await forgetClosed(true);
  return { burnTabId: burnTab.id, closedPrivateWindows: scope === "everything" ? privateWins.length : 0 };
}

// Collect host[:port] entries from history before an "everything" burn when Fireproof sites exist.
async function historyHosts() {
  const items = await browser.history.search({ text: "", startTime: 0, maxResults: 1000000 });
  return [...new Set(items.map((i) => hostPortOf(i.url)).filter(Boolean))];
}

// ---------- private-window fire ----------
async function burnPrivate(windowId) {
  const wins = await browser.windows.getAll({ populate: true });
  const privateWins = wins.filter((w) => w.incognito);
  if (!privateWins.length) return { burnTabId: null };

  const targetWin = privateWins.find((w) => w.id === windowId) || privateWins[0];
  // Play the purple fire animation inside the active incognito window first.
  const burnTab = await openBurnTab(targetWin.id);

  // Immediately close any other incognito windows and all other incognito tabs.
  for (const pw of privateWins) {
    if (pw.id !== targetWin.id) {
      await safely("close private window", () => browser.windows.remove(pw.id));
    }
  }
  const otherTabIds = (targetWin.tabs || []).map((t) => t.id).filter((id) => id !== burnTab.id);
  if (otherTabIds.length) {
    await safely("close private tabs", () => browser.tabs.remove(otherTabIds));
  }

  // Erase private session cookies, storage, cache, and closed-tab history while flames play.
  const cookies = await allCookies(PRIVATE_STORE);
  await Promise.all(cookies.map(removeCookie));
  for (const type of ["cookies", "localStorage", "indexedDB", "serviceWorkers", "cache"]) {
    await safely("private " + type, () =>
      browser.browsingData.remove({ cookieStoreId: PRIVATE_STORE }, { [type]: true })
    );
  }
  await forgetClosed(true);
  return { burnTabId: burnTab.id, privateWindowId: targetWin.id };
}

