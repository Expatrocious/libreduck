"use strict";
// On YouTube watch pages: offer Duck Player (setting "ask") or open it straight away ("always").
(() => {
  let lastVideo = null;
  let overlay = null;

  function currentVideo() {
    const u = new URL(location.href);
    if (u.pathname === "/watch") return { id: u.searchParams.get("v"), t: u.searchParams.get("t") };
    const m = u.pathname.match(/^\/(?:shorts|live)\/([\w-]{6,})/);
    if (m) return { id: m[1], t: null };
    return null;
  }

  function pauseVideos() {
    document.querySelectorAll("video").forEach((v) => { try { v.pause(); } catch (e) {} });
  }

  function removeOverlay() {
    if (overlay) overlay.remove();
    overlay = null;
  }

  function showOverlay(video) {
    removeOverlay();
    overlay = document.createElement("div");
    overlay.id = "libreduck-dp";
    overlay.innerHTML = `
      <div class="ldp-card">
        <div class="ldp-title">Watch in Duck Player?</div>
        <div class="ldp-text">No personalised ads, and what you watch won't shape your YouTube recommendations.</div>
        <label class="ldp-remember"><input type="checkbox"> Remember my choice</label>
        <div class="ldp-buttons">
          <button class="ldp-here">Watch here</button>
          <button class="ldp-go">Watch in Duck Player</button>
        </div>
      </div>`;
    const remember = () => overlay.querySelector("input").checked;
    overlay.querySelector(".ldp-go").onclick = async () => {
      if (remember()) await browser.runtime.sendMessage({ type: "set-settings", patch: { duckPlayer: "always" } });
      browser.runtime.sendMessage({ type: "dp-open", videoId: video.id, t: video.t });
    };
    overlay.querySelector(".ldp-here").onclick = async () => {
      if (remember()) await browser.runtime.sendMessage({ type: "set-settings", patch: { duckPlayer: "never" } });
      browser.runtime.sendMessage({ type: "dp-watch-here", videoId: video.id });
      removeOverlay();
    };
    (document.body || document.documentElement).appendChild(overlay);
  }

  async function check() {
    const video = currentVideo();
    if (!video || !video.id) {
      lastVideo = null;
      removeOverlay();
      return;
    }
    if (video.id === lastVideo) return;
    lastVideo = video.id;
    const mode = await browser.runtime.sendMessage({ type: "dp-should-offer", videoId: video.id });
    if (mode === "always") {
      pauseVideos();
      browser.runtime.sendMessage({ type: "dp-open", videoId: video.id, t: video.t });
    } else if (mode === "ask") {
      const wait = () => (document.body ? (showOverlay(video), pauseVideos()) : setTimeout(wait, 50));
      wait();
      // YouTube starts playback late; keep it paused while the question is showing.
      const stop = setInterval(() => (overlay ? pauseVideos() : clearInterval(stop)), 500);
    }
  }

  check();
  document.addEventListener("yt-navigate-finish", check);
  window.addEventListener("popstate", check);
  setInterval(check, 1000);
})();
