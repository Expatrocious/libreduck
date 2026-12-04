"use strict";
// If this page is an AMP copy, jump to the publisher's normal page (DuckDuckGo "AMP link protection").
(async () => {
  const html = document.documentElement;
  if (!html || !(html.hasAttribute("amp") || html.hasAttribute("⚡"))) return;
  const { settings = {} } = await browser.storage.local.get("settings");
  if (settings.ampProtection === false) return;
  const link = document.querySelector('link[rel="canonical"]');
  if (!link || !link.href || link.href === location.href) return;
  const key = "libreduck-amp-" + location.href;
  if (sessionStorage.getItem(key)) return; // never loop
  sessionStorage.setItem(key, "1");
  const target = new URL(link.href, location.href);
  if (!/^https?:$/.test(target.protocol)) return;
  location.replace(target.href);
})();
