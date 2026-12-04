"use strict";
const $ = (id) => document.getElementById(id);
const list = $("list");
function draw(sites) {
  list.textContent = "";
  $("empty").hidden = sites.length > 0;
  for (const s of sites) {
    const li = document.createElement("li");
    const span = document.createElement("span");
    span.textContent = s;
    const b = document.createElement("button");
    b.textContent = "Remove";
    b.onclick = async () => draw(await browser.runtime.sendMessage({ type: "remove-fireproof", site: s }));
    li.append(span, b);
    list.appendChild(li);
  }
}
$("add").onsubmit = async (e) => {
  e.preventDefault();
  const v = $("site").value.trim().replace(/^https?:\/\//, "").split("/")[0];
  if (!v) return;
  const current = await browser.runtime.sendMessage({ type: "get-fireproof" });
  if (!current.includes(v)) draw(await browser.runtime.sendMessage({ type: "toggle-fireproof", host: v }));
  $("site").value = "";
};
browser.runtime.sendMessage({ type: "get-fireproof" }).then(draw);

(async () => {
  const s = await browser.runtime.sendMessage({ type: "get-settings" });
  for (const key of ["clearOnStart", "ampProtection", "stripTracking"]) {
    $(key).checked = !!s[key];
    $(key).onchange = () => browser.runtime.sendMessage({ type: "set-settings", patch: { [key]: $(key).checked } });
  }
  $("duckPlayer").value = s.duckPlayer;
  $("duckPlayer").onchange = () => browser.runtime.sendMessage({ type: "set-settings", patch: { duckPlayer: $("duckPlayer").value } });
})();
