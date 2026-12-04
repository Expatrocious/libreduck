"use strict";
(async () => {
  const $ = (id) => document.getElementById(id);
  const win = await browser.windows.getCurrent();
  const isFire = await browser.runtime.sendMessage({ type: "is-fire-window", windowId: win.id });
  if (win.incognito) document.body.classList.add("private");

  $("hint").textContent = win.incognito
    ? "Private window · the purple Fire Button (Alt+Shift+F) erases this private session"
    : isFire
    ? "🔥 Fire Window · separate cookies, burned when you close it"
    : "Fire Button: Alt+Shift+F · Fire Window: Alt+Shift+N · Fireproof a site to stay signed in";
  if (win.incognito) $("fireWindow").hidden = true;
  $("fireWindow").onclick = () => browser.runtime.sendMessage({ type: "open-fire-window" });

  const icon = (url) => {
    try { return "https://icons.duckduckgo.com/ip3/" + new URL(url).hostname + ".ico"; } catch (e) { return ""; }
  };
  function tile(url, name, onRemove) {
    const a = document.createElement("a");
    a.className = "tile";
    a.href = url;
    a.title = url;
    const img = document.createElement("img");
    img.src = icon(url);
    img.onerror = () => {
      const l = document.createElement("div");
      l.className = "letter";
      l.textContent = (name || "?").trim().charAt(0).toUpperCase();
      img.replaceWith(l);
    };
    const n = document.createElement("div");
    n.className = "name";
    n.textContent = name;
    a.append(img, n);
    if (onRemove) {
      const x = document.createElement("button");
      x.className = "x";
      x.textContent = "×";
      x.title = "Remove";
      x.onclick = (e) => { e.preventDefault(); onRemove(); };
      a.appendChild(x);
    }
    return a;
  }
  const niceName = (url) => { try { return new URL(url).hostname.replace(/^www\./, ""); } catch (e) { return url; } };

  async function draw() {
    const { favorites = [] } = await browser.storage.local.get("favorites");
    const fav = $("favorites");
    fav.textContent = "";
    favorites.forEach((f, i) =>
      fav.appendChild(tile(f.url, f.name || niceName(f.url), async () => {
        favorites.splice(i, 1);
        await browser.storage.local.set({ favorites });
        draw();
      }))
    );
    const add = document.createElement("div");
    add.className = "tile add";
    add.textContent = "+";
    add.title = "Add a favorite";
    add.onclick = () => $("addDialog").showModal();
    fav.appendChild(add);

    let top = [];
    if (!win.incognito) {
      try { top = await browser.topSites.get({ limit: 8, onePerDomain: true, includeFavicon: false }); } catch (e) {}
    }
    top = top.filter((t) => /^https?:/.test(t.url) && !favorites.some((f) => niceName(f.url) === niceName(t.url)));
    $("recentWrap").hidden = top.length === 0;
    const rec = $("recent");
    rec.textContent = "";
    top.forEach((t) => rec.appendChild(tile(t.url, niceName(t.url))));
  }

  $("addForm").onsubmit = async (e) => {
    if (e.submitter && e.submitter.value === "cancel") return;
    let url = $("addUrl").value.trim();
    if (!/^https?:\/\//.test(url)) url = "https://" + url;
    const { favorites = [] } = await browser.storage.local.get("favorites");
    favorites.push({ url, name: $("addName").value.trim() });
    await browser.storage.local.set({ favorites });
    $("addUrl").value = $("addName").value = "";
    draw();
  };

  draw();
  $("q").focus();
})();
