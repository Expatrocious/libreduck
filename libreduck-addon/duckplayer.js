"use strict";
// Duck Player: watch YouTube videos in a privacy player (youtube-nocookie embed, no personalised ads
// or watch-history tracking), the way the DuckDuckGo browser does.

const watchHereOnce = new Map(); // tabId -> videoId the user chose to watch on YouTube

function duckPlayerUrl(videoId, t) {
  const u = new URL(browser.runtime.getURL("duckplayer.html"));
  u.searchParams.set("v", videoId);
  if (t) u.searchParams.set("t", t);
  return u.toString();
}

// The YouTube embed refuses to play without a Referer; give it the one a normal embed sends.
browser.webRequest.onBeforeSendHeaders.addListener(
  (d) => {
    if (!d.originUrl || !d.originUrl.startsWith(browser.runtime.getURL(""))) return {};
    const headers = d.requestHeaders.filter((h) => h.name.toLowerCase() !== "referer");
    headers.push({ name: "Referer", value: "https://www.youtube-nocookie.com/" });
    return { requestHeaders: headers };
  },
  { urls: ["https://www.youtube-nocookie.com/*"], types: ["sub_frame"] },
  ["blocking", "requestHeaders"]
);

async function duckPlayerMessage(msg, sender) {
  const tabId = sender.tab && sender.tab.id;
  switch (msg.type) {
    case "dp-should-offer": {
      if (watchHereOnce.get(tabId) === msg.videoId) return "never";
      return settings().duckPlayer;
    }
    case "dp-open":
      await browser.tabs.update(tabId, { url: duckPlayerUrl(msg.videoId, msg.t) });
      return true;
    case "dp-watch-on-youtube": {
      watchHereOnce.set(tabId, msg.videoId);
      let url = "https://www.youtube.com/watch?v=" + encodeURIComponent(msg.videoId);
      if (msg.t) url += "&t=" + encodeURIComponent(msg.t);
      await browser.tabs.update(tabId, { url });
      return true;
    }
    case "dp-watch-here":
      watchHereOnce.set(tabId, msg.videoId);
      return true;
  }
}
browser.tabs.onRemoved.addListener((tabId) => watchHereOnce.delete(tabId));
