"use strict";
(async () => {
  const q = new URLSearchParams(location.search);
  const id = (q.get("v") || "").replace(/[^\w-]/g, "");
  const t = parseInt(q.get("t") || "0", 10) || 0;
  const src = new URL("https://www.youtube-nocookie.com/embed/" + id);
  src.searchParams.set("autoplay", "1");
  src.searchParams.set("rel", "0");
  if (t) src.searchParams.set("start", String(t));
  document.getElementById("player").src = src.toString();

  document.getElementById("yt").onclick = () =>
    browser.runtime.sendMessage({ type: "dp-watch-on-youtube", videoId: id, t: t || null });

  const sel = document.getElementById("mode");
  const s = await browser.runtime.sendMessage({ type: "get-settings" });
  sel.value = s.duckPlayer;
  sel.onchange = () => browser.runtime.sendMessage({ type: "set-settings", patch: { duckPlayer: sel.value } });

  try {
    const r = await fetch("https://www.youtube.com/oembed?format=json&url=" + encodeURIComponent("https://www.youtube.com/watch?v=" + id), { credentials: "omit" });
    const info = await r.json();
    document.title = info.title + " · Duck Player";
    document.getElementById("title").textContent = info.title;
    document.getElementById("author").textContent = info.author_name;
  } catch (e) {}
})();
