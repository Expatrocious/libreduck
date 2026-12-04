"use strict";
(async () => {
  const flames = document.getElementById("flames");
  const msg = document.getElementById("msg");
  const tab = await browser.tabs.getCurrent();
  if (tab && tab.incognito) document.body.classList.add("private");
  for (let i = 0; i < 70; i++) {
    const f = document.createElement("div");
    f.className = "flame";
    f.style.left = Math.random() * 100 + "vw";
    f.style.setProperty("--s", 80 + Math.random() * 160 + "px");
    f.style.setProperty("--d", 0.9 + Math.random() * 0.8 + "s");
    f.style.setProperty("--delay", Math.random() * 0.5 + "s");
    flames.appendChild(f);
  }
  msg.classList.add("show");
  const minWait = new Promise((r) => setTimeout(r, 1500));
  await Promise.all([minWait, browser.runtime.sendMessage({ type: "burn-status" })]);
  msg.textContent = tab && tab.incognito ? "Private session erased" : "Data cleared";
  await new Promise((r) => setTimeout(r, 700));
  browser.runtime.sendMessage({ type: "burn-finished" });
})();
