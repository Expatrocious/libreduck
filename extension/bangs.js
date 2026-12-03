// Bangs: "!yt cats", "cats !yt" or "yt! cats" go straight to the site.
// LibreDuck resolves them on your computer. The search request is caught before it is sent,
// so the search engine never sees a bang query.

const LIBREDUCK_BANGS = {
  a: "https://www.amazon.com/s?k=%s",
  aur: "https://aur.archlinux.org/packages?K=%s",
  aw: "https://wiki.archlinux.org/index.php?search=%s",
  ddg: "https://duckduckgo.com/?q=%s",
  g: "https://www.google.com/search?q=%s",
  gh: "https://github.com/search?q=%s",
  gi: "https://www.google.com/search?tbm=isch&q=%s",
  imdb: "https://www.imdb.com/find/?q=%s",
  map: "https://www.google.com/maps/search/%s",
  nf: "https://www.netflix.com/search?q=%s",
  r: "https://www.reddit.com/search/?q=%s",
  so: "https://stackoverflow.com/search?q=%s",
  tw: "https://x.com/search?q=%s",
  w: "https://en.wikipedia.org/wiki/Special:Search?search=%s",
  wa: "https://www.wolframalpha.com/input?i=%s",
  x: "https://x.com/search?q=%s",
  yt: "https://www.youtube.com/results?search_query=%s"
};

// Search pages LibreDuck watches for bangs (the address bar's engine and the usual alternatives).
const LIBREDUCK_SEARCH_URLS = [
  "*://duckduckgo.com/*", "*://*.duckduckgo.com/*",
  "*://www.google.com/search*",
  "*://www.bing.com/search*",
  "*://search.brave.com/search*",
  "*://www.mojeek.com/search*"
];

// The site address for a bang query, or "" when the text has no known bang.
function libreduckBang(query) {
  const text = String(query || "").trim();
  let m = text.match(/^!(\w+)\s+(.+)$/s) || text.match(/^(\w+)!\s+(.+)$/s);
  let key;
  let rest;
  if (m) {
    key = m[1];
    rest = m[2];
  } else if ((m = text.match(/^(.+?)\s+!(\w+)$/s))) {
    key = m[2];
    rest = m[1];
  } else {
    return "";
  }
  const site = LIBREDUCK_BANGS[key.toLowerCase()];
  return site ? site.replace("%s", encodeURIComponent(rest.trim())) : "";
}

// The search text in a search-engine address, or null when the address isn't a search.
function libreduckSearchQuery(address) {
  let url;
  try {
    url = new URL(address);
  } catch (e) {
    return null;
  }
  const host = url.hostname;
  const path = url.pathname;
  const isSearch =
    (/(^|\.)duckduckgo\.com$/.test(host) && (path === "/" || path.startsWith("/html") || path.startsWith("/lite"))) ||
    (/(^|\.)(google|bing|mojeek)\.com$/.test(host) && path === "/search") ||
    (host === "search.brave.com" && path === "/search");
  return isSearch ? url.searchParams.get("q") : null;
}
