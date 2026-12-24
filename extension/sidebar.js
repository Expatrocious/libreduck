"use strict";
// Ask LibreDuck, the AI sidebar (the Ask AI button on the toolbar, or Ctrl+Shift+L). Three places to ask:
//  - Duck.ai: DuckDuckGo's private AI chat. Picking it turns the sidebar into duck.ai itself, with
//    LibreDuck's bar added (duckai-sidebar.js); the background switches the sidebar's page;
//  - This PC: a model on 127.0.0.1, in Ollama or in another server that answers like it, so nothing
//    leaves the computer (this page);
//  - Claude: claude.ai with your own account, in a narrow window beside this one (this page).
// The open page (its text, or a screenshot) goes along only when you click to send it.
// grabPage, readTab, pageBlock and SUMMARY_PROMPT come from page.js.
const OLLAMA = "http://127.0.0.1:11434";
const SERVERS = ["http://127.0.0.1:11436", OLLAMA]; // 11436: a server of your own that answers like Ollama
const PREFERRED = ["qwen3:8b", "qwen3:4b", "gemma3:4b", "llama3.2:3b"];
const SUMMARY = SUMMARY_PROMPT;
const MODES = ["duckai", "local", "claude"];
const $ = (id) => document.getElementById(id);
// Models answer in Markdown. Show it as plain text, without the ** and # marks.
const tidy = (text) => text.replace(/\*\*/g, "").replace(/^#{1,6}\s+/gm, "");

let mode = "local";
let windowId = null;

function setStatus(text, kind = "") {
  $("status").textContent = text;
  $("status").dataset.kind = kind;
}
const usePage = () => $("usePage").getAttribute("aria-pressed") === "true";

async function activeTab() {
  const [tab] = await browser.tabs.query(windowId === null ? { active: true, currentWindow: true } : { active: true, windowId });
  return tab || null;
}

async function showPage() {
  const tab = await activeTab();
  $("page").textContent = tab ? tab.title || tab.url : "No page";
  $("page").title = tab ? tab.url : "";
}

const readPage = readTab;

async function screenshot() {
  try {
    return await browser.tabs.captureVisibleTab(windowId, { format: "jpeg", quality: 85 });
  } catch (e) {
    throw new Error("LibreDuck can't take a picture of this tab.");
  }
}

// ---------- This computer ----------
let chat = [];            // the conversation: { role, content, images? }
let controller = null;    // aborts the answer being written
let pendingShot = null;   // a screenshot waiting to go with the next question
const vision = new Map(); // model name -> can it see pictures
const home = new Map();   // model name -> the server it lives in
const server = (model) => home.get(model) || OLLAMA;

// What one server has. One that isn't running has nothing.
async function modelsOf(url) {
  try {
    const res = await fetch(url + "/api/tags", { signal: AbortSignal.timeout(4000) });
    return res.ok ? ((await res.json()).models || []).map((m) => m.name) : [];
  } catch (e) {
    return [];
  }
}

// Fill the model list from every server. Returns the chosen model, or "" when none is running.
async function loadModels() {
  const select = $("model");
  try {
    const lists = await Promise.all(SERVERS.map(modelsOf));
    home.clear();
    lists.forEach((names, i) => names.forEach((n) => { if (!home.has(n)) home.set(n, SERVERS[i]); }));
    const names = [...home.keys()];
    if (!names.length) throw new Error("no models");
    const { model: saved, ownServer } = await browser.storage.local.get(["model", "ownServer"]);
    // A server of your own was set up for this very computer: the first time it shows up, its model is picked.
    const own = lists[0][0];
    const fresh = own && ownServer !== own;
    if (fresh) await browser.storage.local.set({ ownServer: own, model: own });
    const pick = fresh ? own : names.includes(select.value) ? select.value
      : names.includes(saved) ? saved : own || PREFERRED.find((n) => names.includes(n)) || names[0];
    select.replaceChildren(...names.map((n) => new Option(n, n, false, n === pick)));
    $("cloud").hidden = true;
    return pick;
  } catch (e) {
    select.replaceChildren(new Option("none found", ""));
    $("cloud").hidden = false;
    return "";
  }
}

async function canSee(model) {
  if (!model) return false;
  if (!vision.has(model)) {
    try {
      const res = await fetch(server(model) + "/api/show", { method: "POST", body: JSON.stringify({ model }) });
      vision.set(model, ((await res.json()).capabilities || []).includes("vision"));
    } catch (e) {
      return false;
    }
  }
  return vision.get(model);
}

// Is the model in memory? If it isn't, the first answer takes a while longer, and the sidebar says why.
async function isAwake(model) {
  try {
    const res = await fetch(server(model) + "/api/ps", { signal: AbortSignal.timeout(2000) });
    return !res.ok || ((await res.json()).models || []).some((m) => m.name === model);
  } catch (e) {
    return true;
  }
}

// What went wrong, in the server's own words when it has some.
async function reason(res) {
  const text = await res.text();
  try {
    const { error } = JSON.parse(text);
    if (typeof error === "string") return error + (/[.!?]$/.test(error) ? "" : ".");
  } catch (e) { /* not JSON */ }
  return `The local model answered ${res.status}: ${text.slice(0, 200)}`;
}

function bubble(role, text) {
  const div = document.createElement("div");
  div.className = "msg " + role;
  div.textContent = text;
  $("log").append(div);
  div.scrollIntoView({ block: "end" });
  return div;
}

// Keep the newest messages that fit, so a long chat still fits the model's memory.
function recent(list, budget = 16000) {
  const out = [];
  let used = 0;
  for (let i = list.length - 1; i >= 0; i--) {
    used += list[i].content.length;
    if (used > budget && out.length) break;
    out.unshift(list[i]);
  }
  return out;
}

async function sendLocal(question, tab = null) {
  if (controller) return;
  const shot = pendingShot;
  pendingShot = null;
  document.body.dataset.state = "busy";
  setStatus("");
  bubble("me", (question.trim() || "Summarize this page") + (shot ? "\n[screenshot attached]" : ""));
  const out = bubble("ai pending", usePage() ? "Reading the page…" : "Thinking…");
  let answer = "";
  const turn = { role: "user", content: question.trim() || SUMMARY };
  controller = new AbortController();
  $("ask").setAttribute("aria-label", "Stop");
  try {
    const model = $("model").value || (await loadModels());
    if (!model) throw Object.assign(new Error("No AI model is running on this computer."), { offline: true });
    let system = "You are LibreDuck's assistant, running on this computer. Be brief and plain.";
    if (usePage()) {
      const page = await readPage(tab || (await activeTab()));
      system += " Answer from the web page below, using only its text. If the page doesn't say, say so.\n\n" + pageBlock(page);
    } else if (!question.trim()) {
      throw new Error("Turn on “Use this page” to summarize it, or type a question.");
    }
    if (shot) turn.images = [shot.split(",")[1]];
    chat.push(turn);
    out.textContent = (await isAwake(model)) ? "Thinking…" : "Waking up the model…";
    const res = await fetch(server(model) + "/api/chat", {
      method: "POST",
      signal: controller.signal,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        model,
        stream: true,
        think: false,
        options: { num_ctx: 8192 },
        messages: [{ role: "system", content: system }, ...recent(chat)]
      })
    });
    if (res.status === 403) {
      throw new Error("Ollama turned LibreDuck away (403). Restart LibreDuck once. If it keeps happening, " +
        "allow it in Ollama's settings: OLLAMA_ORIGINS=moz-extension://*");
    }
    if (!res.ok) throw new Error(await reason(res));

    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      let newline;
      while ((newline = buffer.indexOf("\n")) >= 0) {
        const line = buffer.slice(0, newline).trim();
        buffer = buffer.slice(newline + 1);
        if (!line) continue;
        const chunk = JSON.parse(line);
        if (chunk.error) throw new Error(chunk.error);
        if (chunk.message && chunk.message.content) {
          answer += chunk.message.content;
          out.classList.remove("pending");
          out.textContent = tidy(answer);
          out.scrollIntoView({ block: "end" });
        }
      }
    }
    if (!answer.trim()) out.textContent = "The model gave no answer.";
    chat.push({ role: "assistant", content: answer });
    document.body.dataset.state = "done";
  } catch (e) {
    if (chat[chat.length - 1] === turn) chat.pop();
    if (e.name === "AbortError") {
      out.textContent = answer ? tidy(answer) : "Stopped.";
      if (answer) chat.push(turn, { role: "assistant", content: answer });
      document.body.dataset.state = "done";
    } else {
      // A failed fetch (TypeError) means nothing is listening there.
      if (e instanceof TypeError || e.offline) $("cloud").hidden = false;
      out.classList.add("error");
      out.textContent = e instanceof TypeError ? "No AI model is running on this computer." : e.message || String(e);
      document.body.dataset.state = "error";
    }
  } finally {
    out.classList.remove("pending");
    controller = null;
    $("ask").setAttribute("aria-label", "Ask");
  }
}

// Tests call this: ask about one tab (its id, or its exact address) with the local model.
async function runAsk(target, question) {
  const tab = typeof target === "string"
    ? (await browser.tabs.query({})).find((t) => t.url === target)
    : await browser.tabs.get(target);
  await setMode("local", false);
  setUsePage(true);
  return sendLocal(question, tab);
}

// ---------- Claude ----------
async function openClaude(question) {
  let prompt = question.trim();
  if (usePage()) {
    const page = await readPage(await activeTab()).catch(() => null);
    if (page) prompt = `${prompt || "Summarize this page and list anything worth acting on."}\n\n${pageBlock(page)}`;
  }
  if (prompt) await navigator.clipboard.writeText(prompt).catch(() => {});
  const win = await browser.windows.getCurrent();
  const width = 460;
  await browser.windows.create({
    url: "https://claude.ai/new", type: "popup", width, height: win.height,
    left: Math.max(0, win.left + win.width - width), top: win.top
  });
  setStatus(prompt ? "Claude is open beside this window. Your question and the page are on the clipboard: paste them there."
    : "Claude is open beside this window.");
}

// ---------- the controls ----------
function setUsePage(on) {
  $("usePage").setAttribute("aria-pressed", String(on));
  $("question").placeholder = on ? "Ask about this page"
    : mode === "duckai" ? "Ask Duck.ai anything" : mode === "claude" ? "Ask Claude anything" : "Ask anything";
}

async function setMode(next, save = true) {
  if (next === "duckai") {
    // The sidebar becomes duck.ai itself; this page goes away.
    await browser.runtime.sendMessage({ type: "ai-mode", mode: "duckai" });
    return;
  }
  mode = MODES.includes(next) ? next : "local";
  document.body.dataset.mode = mode;
  for (const tab of document.querySelectorAll(".seg [role=tab]")) {
    const on = tab.dataset.mode === mode;
    tab.setAttribute("aria-selected", String(on));
    tab.tabIndex = on ? 0 : -1;
  }
  for (const pane of document.querySelectorAll(".pane")) pane.hidden = pane.dataset.pane !== mode;
  setUsePage(usePage());
  setStatus("");
  if (mode === "local") await loadModels();
  if (save) browser.storage.local.set({ aiMode: mode });
}

// Run a click's work with its button disabled, and show what went wrong.
function action(button, work) {
  button.addEventListener("click", async () => {
    if (button.disabled) return;
    button.disabled = true;
    try {
      await work();
    } catch (e) {
      setStatus(e.message || String(e), "error");
    } finally {
      button.disabled = false;
    }
  });
}

for (const tab of document.querySelectorAll(".seg [role=tab]")) {
  tab.addEventListener("click", () => setMode(tab.dataset.mode));
  tab.addEventListener("keydown", (event) => {
    const step = { ArrowRight: 1, ArrowLeft: -1 }[event.key];
    if (!step) return;
    const next = MODES[(MODES.indexOf(mode) + step + MODES.length) % MODES.length];
    setMode(next).then(() => $("tab-" + next).focus());
  });
}

action($("summarize"), async () => {
  if (mode === "local") return sendLocal("");
  return openClaude("");
});

action($("shot"), async () => {
  if (mode === "local") {
    const model = $("model").value || (await loadModels());
    if (!(await canSee(model))) {
      setStatus(`${model || "The model here"} can't see pictures. Duck.ai can: switch to Duck.ai.`, "error");
      return;
    }
  }
  setStatus("Taking a picture of the page…");
  pendingShot = await screenshot();
  setStatus("Screenshot attached. It goes with your next question.");
  $("question").focus();
});

$("usePage").addEventListener("click", () => {
  setUsePage(!usePage());
  browser.storage.local.set({ aiUsePage: usePage() });
});

$("askForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  if (mode === "local" && controller) {
    controller.abort();
    return;
  }
  const question = $("question").value;
  if (!question.trim() && mode !== "claude") return;
  $("question").value = "";
  try {
    if (mode === "local") await sendLocal(question);
    else await openClaude(question);
  } catch (e) {
    setStatus(e.message || String(e), "error");
  }
});

$("newChat").addEventListener("click", () => {
  setStatus("");
  if (mode === "local") {
    if (controller) controller.abort();
    chat = [];
    pendingShot = null;
    $("log").replaceChildren();
    delete document.body.dataset.state;
  }
});

$("openClaude").addEventListener("click", () => openClaude($("question").value).catch((e) => setStatus(e.message, "error")));
$("useDuck").addEventListener("click", () => setMode("duckai"));
$("model").addEventListener("change", () => browser.storage.local.set({ model: $("model").value }));

browser.tabs.onActivated.addListener((info) => {
  if (info.windowId === windowId) showPage();
});
browser.tabs.onUpdated.addListener((id, info, tab) => {
  if (tab.windowId === windowId && tab.active && (info.title || info.url)) showPage();
});

// The end-to-end tests drive the sidebar from another LibreDuck page: they set the question, press
// a button, and read back what the sidebar shows. Web pages can't send LibreDuck these messages.
browser.runtime.onMessage.addListener((msg, sender) => {
  if (!msg || msg.type !== "sidebar-test" || msg.windowId !== windowId) return;
  if (!sender.url || !sender.url.startsWith(browser.runtime.getURL(""))) return;
  if (typeof msg.question === "string") $("question").value = msg.question;
  if (msg.press) $(msg.press).click();
  return Promise.resolve({
    mode, state: document.body.dataset.state || "",
    status: $("status").textContent, page: $("page").textContent, usePage: usePage(),
    model: $("model").value, models: [...$("model").options].map((o) => o.value),
    log: [...$("log").children].map((d) => d.textContent)
  });
});

(async () => {
  windowId = (await browser.windows.getCurrent()).id;
  const saved = await browser.storage.local.get(["aiMode", "aiUsePage", "engine"]);
  setUsePage(saved.aiUsePage !== false);
  // Before 2.5 the sidebar remembered "engine" (local or claude); Duck.ai is the new default. In a tab
  // (the tests) this page never hands itself over to Duck.ai.
  const inTab = Boolean(await browser.tabs.getCurrent());
  const start = saved.aiMode || (saved.engine === "claude" ? "claude" : "duckai");
  await setMode(inTab && start === "duckai" ? "local" : start, false);
  showPage();
})();
