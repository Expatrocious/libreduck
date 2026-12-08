"use strict";
(async () => {
  const win = await browser.windows.getCurrent();
  const [tab] = await browser.tabs.query({ active: true, windowId: win.id });
  const $ = (id) => document.getElementById(id);

  const isFire = await browser.runtime.sendMessage({ type: "is-fire-window", windowId: win.id });
  $("newFire").onclick = () => { browser.runtime.sendMessage({ type: "open-fire-window" }); window.close(); };

  if (isFire) {
    $("title").textContent = "Burn this Fire Window";
    $("sub").textContent = "Separate from your other windows.";
    $("normal").hidden = true;
    $("fireWin").hidden = false;
  } else if (win.incognito) {
    $("newFire").hidden = true;
    document.body.classList.add("private");
    $("icon").src = "icons/fire-private.svg";
    $("title").textContent = "Burn this private session";
    $("sub").textContent = "Separate from your normal windows.";
    $("normal").hidden = true;
    $("private").hidden = false;
    $("manage").parentElement.hidden = true;
  } else {
    const site = await browser.runtime.sendMessage({ type: "site-of", url: tab && tab.url });
    if (site) {
      const draw = (list) => {
        const on = list.includes(site);
        $("fp").classList.toggle("on", on);
        $("fpText").textContent = on ? `${site} is Fireproof` : site;
        $("fpText").title = $("fpText").textContent;
        $("fpBtn").textContent = on ? "Remove" : "Fireproof this site";
        $("fpBtn").title = on ? "Stop keeping this site signed in" : "Keep this site signed in when you burn";
      };
      draw(await browser.runtime.sendMessage({ type: "get-fireproof" }));
      $("fp").hidden = false;
      $("fpBtn").onclick = async () =>
        draw(await browser.runtime.sendMessage({ type: "toggle-fireproof", host: site }));
    }
  }

  $("manage").onclick = (e) => { e.preventDefault(); browser.runtime.openOptionsPage(); window.close(); };

  $("burn").onclick = async () => {
    $("burn").disabled = true;
    $("burn").textContent = "Burning…";
    const scope = isFire ? "fire-window" : document.querySelector("input[name=scope]:checked").value;
    const inTab = !!(await browser.tabs.getCurrent());
    const req = browser.runtime.sendMessage({ type: "burn", scope, windowId: win.id, private: win.incognito });
    if (!inTab) {
      window.close();
      return;
    }
    await req;
    document.body.dataset.state = "done";
  };
})();
