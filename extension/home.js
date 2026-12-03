// LibreDuck start page. Searches with the browser's default engine (Settings > Search),
// so the start page and the address bar always agree. Bangs are resolved right here.
(async () => {
  const input = document.getElementById("q");
  let tabId = null;
  try {
    tabId = (await browser.tabs.getCurrent()).id;
    const engine = (await browser.search.get()).find((e) => e.isDefault);
    if (engine) input.placeholder = "Search with " + engine.name;
  } catch (e) {
    // Keep the plain placeholder.
  }

  document.getElementById("search").addEventListener("submit", (event) => {
    event.preventDefault();
    const query = input.value.trim();
    if (!query) return;
    const site = libreduckBang(query);
    if (site) {
      location.href = site;
      return;
    }
    browser.search.search(tabId === null ? { query } : { query, tabId });
  });
})();
