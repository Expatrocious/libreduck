// The fire button's confirm panel. The work happens in background.js (burn).
const $ = (id) => document.getElementById(id);

$("cancel").addEventListener("click", () => window.close());

$("burn").addEventListener("click", async () => {
  $("burn").disabled = true;
  $("status").textContent = "Burning…";
  try {
    const result = await browser.runtime.sendMessage({ fire: { scope: $("scope").value, closeAll: $("scope").value === "everything" } });
    const closed = result && result.closedTabs ? result.closedTabs : 0;
    $("status").textContent = "Done." + (closed ? ` Closed ${closed} tab${closed === 1 ? "" : "s"}.` : "");
    document.body.dataset.state = "done";
    // Close the toolbar popup. When this page is open in a tab, leave the tab alone.
    if (!(await browser.tabs.getCurrent())) setTimeout(() => window.close(), 900);
  } catch (e) {
    $("status").textContent = "Something went wrong: " + (e && e.message ? e.message : e);
    document.body.dataset.state = "error";
    $("burn").disabled = false;
  }
});
