"use strict";
// LibreDuck's bar inside Duck.ai. It shows only when Duck.ai is open in the LibreDuck sidebar, never in
// a tab: Summarize this page, Ask about this page, Screenshot, and the duck, which switches to the AI on
// this PC or to Claude. It fills in Duck.ai's question box the way typing would. The page, or a picture
// of it, comes from the tab beside the sidebar, and only when one of these buttons is pressed.
(async () => {
  if (window !== window.top) return;
  let place = null;
  try {
    place = await browser.runtime.sendMessage({ type: "ai-where" });
  } catch (e) {
    return;
  }
  if (!place || !place.sidebar) return;

  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  async function waitFor(find, ms = 15000) {
    const end = Date.now() + ms;
    for (;;) {
      const found = find();
      if (found || Date.now() > end) return found;
      await sleep(100);
    }
  }
  const box = () => document.querySelector('textarea[name="user-prompt"]') || document.querySelector("form textarea");

  // Type into Duck.ai's box the way the keyboard would (an "insert text" edit), so the page notices.
  // If the browser won't, set the value with the page's own setter and tell the page it changed.
  function type(textarea, text) {
    textarea.focus();
    textarea.select();
    let typed = false;
    try {
      typed = document.execCommand("insertText", false, text);
    } catch (e) {
      typed = false;
    }
    if (typed) return;
    const pageWindow = window.wrappedJSObject || window;
    const page = textarea.wrappedJSObject || textarea;
    Object.getOwnPropertyDescriptor(pageWindow.HTMLTextAreaElement.prototype, "value").set.call(page, text);
    const options = typeof cloneInto === "function" ? cloneInto({ bubbles: true }, window) : { bubbles: true };
    page.dispatchEvent(new pageWindow.Event("input", options));
  }

  async function attach(dataUrl) {
    const input = await waitFor(() => document.querySelector('input[type="file"]'), 5000);
    if (!input) throw new Error("Duck.ai has no file upload here.");
    const blob = await (await fetch(dataUrl)).blob();
    const files = new DataTransfer();
    files.items.add(new File([blob], "screenshot.jpg", { type: blob.type || "image/jpeg" }));
    input.files = files.files;
    input.dispatchEvent(new Event("change", { bubbles: true }));
  }

  // Fill in the question and, when asked to, send it. Returns whether a chat started.
  async function ask(text, send) {
    const textarea = await waitFor(box);
    if (!textarea) throw new Error("Duck.ai didn't finish loading.");
    type(textarea, text);
    if (!send) return false;
    const button = await waitFor(() => {
      const form = textarea.closest("form");
      return form && form.querySelector('button[type="submit"]:not([disabled])');
    }, 8000);
    if (!button) throw new Error("Duck.ai didn't take the question. Press Enter in its box to send it.");
    button.click();
    return Boolean(await waitFor(() => location.search.includes("chatID"), 6000));
  }

  async function fromBrowser(type) {
    const reply = await browser.runtime.sendMessage({ type });
    if (!reply || reply.error) throw new Error((reply && reply.error) || "LibreDuck didn't answer.");
    return reply;
  }

  // ---------- the bar ----------
  const host = document.createElement("libreduck-bar");
  const root = host.attachShadow({ mode: "closed" });
  root.innerHTML = `<style>
    :host { all: initial; display: block; margin: 0 0 8px; font: 500 13px/1.3 system-ui, sans-serif; color: #f0f0f4; }
    .bar { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; }
    button { display: inline-flex; align-items: center; gap: 5px; padding: 6px 10px; border-radius: 999px; cursor: pointer;
      border: 1px solid rgba(255, 255, 255, .14); background: rgba(255, 255, 255, .06); color: inherit; font: inherit;
      transition: background-color 140ms cubic-bezier(.2, 0, 0, 1), transform 120ms cubic-bezier(.2, 0, 0, 1); }
    button:hover { background: rgba(255, 255, 255, .12); }
    button:active { transform: scale(.96); }
    button:disabled { opacity: .55; cursor: default; transform: none; }
    button:focus-visible { outline: 2px solid #de5833; outline-offset: 2px; }
    svg { width: 14px; height: 14px; fill: none; stroke: currentColor; stroke-width: 1.6; stroke-linecap: round; stroke-linejoin: round; }
    .duck { padding: 3px; border-color: rgba(222, 88, 51, .55); background: rgba(222, 88, 51, .14); }
    .duck img { width: 22px; height: 22px; display: block; }
    .duck[aria-expanded="true"] { background: rgba(222, 88, 51, .3); }
    .switch { display: none; }
    .open .switch { display: inline-flex; }
    .open .act { display: none; }
    .status { margin: 6px 2px 0; color: #b4b3bf; font-weight: 400; }
    .status:empty { display: none; }
    .status.error { color: #ff9478; }
    @media (prefers-color-scheme: light) {
      :host { color: #1c1b22; }
      button { border-color: rgba(0, 0, 0, .14); background: rgba(0, 0, 0, .04); }
      button:hover { background: rgba(0, 0, 0, .08); }
      .status { color: #5b5a66; }
      .status.error { color: #c13a1a; }
    }
    @media (prefers-reduced-motion: reduce) { button { transition: none; } }
  </style>
  <div class="bar">
    <button class="duck" aria-expanded="false" title="LibreDuck: switch to the AI on this PC or Claude"><img alt="LibreDuck"></button>
    <button class="act" data-do="summarize"><svg viewBox="0 0 16 16"><path d="M4 1.75h5.5L12.5 4.75v9.5h-8.5z"/><path d="M6 8h4M6 10.5h4"/></svg>Summarize this page</button>
    <button class="act" data-do="page"><svg viewBox="0 0 16 16"><path d="M2.5 3.5h11v7h-6l-3 2.5v-2.5h-2z"/></svg>Ask about this page</button>
    <button class="act" data-do="shot"><svg viewBox="0 0 16 16"><path d="M2 5.25h2.5L5.75 3.5h4.5l1.25 1.75H14v7.25H2z"/><circle cx="8" cy="8.75" r="2.25"/></svg>Screenshot</button>
    <button class="switch" data-do="local">AI on this PC</button>
    <button class="switch" data-do="claude">Claude</button>
  </div>
  <p class="status" role="status" aria-live="polite"></p>`;
  const bar = root.querySelector(".bar");
  const statusLine = root.querySelector(".status");
  const duck = root.querySelector(".duck");
  if (place.duck) duck.querySelector("img").src = place.duck;

  function setStatus(text, error = false) {
    statusLine.textContent = text;
    statusLine.classList.toggle("error", error);
  }

  const actions = {
    async summarize() {
      setStatus("Reading the page…");
      const { page } = await fromBrowser("ai-page");
      setStatus("");
      const started = await ask(`${SUMMARY_PROMPT}\n\n${pageBlock(page)}`, true);
      return { started };
    },
    async page() {
      setStatus("Reading the page…");
      const { page } = await fromBrowser("ai-page");
      const textarea = await waitFor(box);
      if (!textarea) throw new Error("Duck.ai didn't finish loading.");
      // Keep a question that's already typed (without a page added earlier) and put the page under it.
      const question = textarea.value.split("\n\nPage: ")[0].trim();
      await ask(`${question}\n\n${pageBlock(page)}`, false);
      textarea.setSelectionRange(question.length, question.length);
      textarea.scrollTop = 0;
      setStatus(question ? "The page is under your question. Send it when you're ready."
        : "The page is in the box. Type your question at the top, then send it.");
      return { filled: true };
    },
    async shot() {
      setStatus("Taking a picture of the page…");
      const { dataUrl } = await fromBrowser("ai-shot");
      await attach(dataUrl);
      (await waitFor(box)).focus();
      setStatus("Screenshot added. Ask about it, then send.");
      return { attached: true };
    },
    async local() {
      await browser.runtime.sendMessage({ type: "ai-mode", mode: "local" });
      return {};
    },
    async claude() {
      await browser.runtime.sendMessage({ type: "ai-mode", mode: "claude" });
      return {};
    }
  };

  async function run(name, button) {
    if (!actions[name]) return { ok: false, error: "unknown action" };
    if (button) button.disabled = true;
    try {
      return { ok: true, ...(await actions[name]()) };
    } catch (e) {
      setStatus(e.message || String(e), true);
      return { ok: false, error: e.message || String(e) };
    } finally {
      if (button) button.disabled = false;
    }
  }

  duck.addEventListener("click", () => {
    const open = !bar.classList.contains("open");
    bar.classList.toggle("open", open);
    duck.setAttribute("aria-expanded", String(open));
  });
  for (const button of root.querySelectorAll("[data-do]")) {
    button.addEventListener("click", () => run(button.dataset.do, button));
  }

  // Keep the bar just above Duck.ai's question box, which moves when a chat starts.
  let queued = false;
  function keepPlaced() {
    queued = false;
    const textarea = box();
    const form = textarea && textarea.closest("form");
    if (form && host.nextElementSibling !== form) form.before(host);
  }
  new MutationObserver(() => {
    if (!queued) {
      queued = true;
      requestAnimationFrame(keepPlaced);
    }
  }).observe(document.documentElement, { childList: true, subtree: true });
  keepPlaced();

  // The end-to-end tests press these buttons through LibreDuck's background page.
  const port = browser.runtime.connect({ name: "ai-bar" });
  port.onMessage.addListener(async (msg) => {
    if (typeof msg.fill === "string" && box()) type(box(), msg.fill);
    const result = msg.press ? await run(msg.press) : { ok: true };
    port.postMessage({ id: msg.id, placed: host.isConnected && Boolean(box()), status: statusLine.textContent,
      chat: location.search.includes("chatID"), boxStart: box() ? box().value.slice(0, 60) : "", ...result });
  });
})();
