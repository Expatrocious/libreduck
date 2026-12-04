"use strict";
// LibreDuck message router, toolbar icon and startup tasks.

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
      if (msg.private) job = burnPrivate();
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
      // Replace the animation tab with a normal new tab.
      const tab = sender.tab;
      if (tab) {
        const others = (await browser.tabs.query({ windowId: tab.windowId })).filter((t) => t.id !== tab.id);
        if (!others.some((t) => !t.pinned)) await browser.tabs.create({ windowId: tab.windowId, active: true });
        await safely("close burn tab", () => browser.tabs.remove(tab.id));
        await forgetClosed(!!tab.incognito);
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

// Orange flame in normal windows, purple in private ones, red-orange "fire window" flame in Fire Windows.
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

// Startup: tidy leftover Fire Windows, and burn everything if "Clear data on start" is on.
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
