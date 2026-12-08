"use strict";
// Shared by the background and the sidebar: what LibreDuck hands an AI about the open page.

// Runs inside the page: the selected text if there is any, otherwise the page's visible text.
function grabPage() {
  const picked = String(getSelection() || "").trim();
  const text = picked || (document.body ? document.body.innerText : "");
  return {
    title: document.title,
    url: location.href,
    picked: Boolean(picked),
    text: text.replace(/\n\s*\n\s*\n+/g, "\n\n").slice(0, 12000)
  };
}

const CANT_READ = "LibreDuck can't read this page. Browser pages and add-on stores are off limits.";
const SUMMARY_PROMPT = "Summarize this page in 3 to 5 short bullet points. Then list anything worth acting on " +
  "(prices, dates, steps), if there is any.";

// Read a tab's page. Throws a plain-language error for pages an add-on may not read.
async function readTab(tab) {
  if (!tab) throw new Error("Open a page first.");
  let page = null;
  try {
    [page] = await browser.tabs.executeScript(tab.id, { code: `(${grabPage})()` });
  } catch (e) {
    page = null;
  }
  if (!page) throw new Error(CANT_READ);
  return page;
}

const pageBlock = (page) =>
  `Page: ${page.title}\nAddress: ${page.url}\n\n${page.picked ? "Selected text" : "Page text"}:\n${page.text}`;
