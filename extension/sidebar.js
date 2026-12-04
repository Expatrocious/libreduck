// Ask LibreDuck: answers questions about the open page with an AI model running on this computer
// (Ollama). The page text is sent to 127.0.0.1 only. Duck.ai is offered as a button, never used by itself.
const OLLAMA = "http://127.0.0.1:11434";
const PREFERRED = ["qwen3:8b", "qwen3:4b", "gemma3:4b", "llama3.2:3b"];
const SUMMARY = "Summarize this page in 3 to 5 short bullet points. Then list anything worth acting on " +
  "(prices, dates, steps), if there is any.";
const $ = (id) => document.getElementById(id);
// Models answer in Markdown. Show it as plain text, without the ** and # marks.
const tidy = (text) => text.replace(/\*\*/g, "").replace(/^#{1,6}\s+/gm, "");

async function activeTab() {
  const [tab] = await browser.tabs.query({ active: true, currentWindow: true });
  return tab || null;
}

async function showPage() {
  const tab = await activeTab();
  $("page").textContent = tab ? tab.title || tab.url : "No page";
}

// Fill the model list from Ollama. Returns the chosen model, or "" when none is running.
async function loadModels() {
  const select = $("model");
  try {
    const res = await fetch(OLLAMA + "/api/tags");
    if (!res.ok) throw new Error("status " + res.status);
    const names = ((await res.json()).models || []).map((m) => m.name);
    if (!names.length) throw new Error("no models");
    const saved = (await browser.storage.local.get("model")).model;
    const pick = names.includes(saved) ? saved : PREFERRED.find((n) => names.includes(n)) || names[0];
    select.replaceChildren(...names.map((n) => new Option(n, n, false, n === pick)));
    $("cloud").hidden = true;
    return pick;
  } catch (e) {
    select.replaceChildren(new Option("none found", ""));
    $("cloud").hidden = false;
    return "";
  }
}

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

// Ask about a tab (its id, or its exact address) and stream the answer into #out.
async function runAsk(target, question) {
  const out = $("out");
  document.body.dataset.state = "busy";
  $("ask").disabled = true;
  out.textContent = "Reading the page…";
  try {
    const tab = typeof target === "string"
      ? (await browser.tabs.query({})).find((t) => t.url === target)
      : await browser.tabs.get(target);
    if (!tab) throw new Error("That page isn't open.");
    const tabId = tab.id;
    $("page").textContent = tab.title || tab.url;
    const model = $("model").value || (await loadModels());
    if (!model) throw Object.assign(new Error("No AI model is running on this computer."), { offline: true });

    let page;
    try {
      [page] = await browser.tabs.executeScript(tabId, { code: `(${grabPage})()` });
    } catch (e) {
      throw new Error("LibreDuck can't read this page. Browser pages and add-on stores are off limits.");
    }

    out.textContent = "Thinking…";
    const res = await fetch(OLLAMA + "/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        model,
        stream: true,
        think: false,
        options: { num_ctx: 8192 },
        messages: [
          { role: "system", content: "You answer questions about one web page, using only the page text you are given. " +
            "Be brief and plain. If the page doesn't say, say so." },
          { role: "user", content: `Page: ${page.title}\nAddress: ${page.url}\n` +
            `${page.picked ? "Selected text" : "Page text"}:\n${page.text}\n\n---\n${question.trim() || SUMMARY}` }
        ]
      })
    });
    if (res.status === 403) {
      throw new Error("Ollama turned LibreDuck away (403). Restart LibreDuck once. If it keeps happening, " +
        "allow it in Ollama's settings: OLLAMA_ORIGINS=moz-extension://*");
    }
    if (!res.ok) throw new Error(`The local model answered ${res.status}: ${(await res.text()).slice(0, 200)}`);

    out.textContent = "";
    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let answer = "";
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
          out.textContent = tidy(answer);
        }
      }
    }
    if (!answer.trim()) out.textContent = "The model gave no answer.";
    document.body.dataset.state = "done";
  } catch (e) {
    // A failed fetch (TypeError) means nothing is listening on 127.0.0.1:11434.
    if (e instanceof TypeError || e.offline) $("cloud").hidden = false;
    out.textContent = e instanceof TypeError ? "No AI model is running on this computer." : e.message || String(e);
    document.body.dataset.state = "error";
  } finally {
    $("ask").disabled = false;
  }
}

$("engine").addEventListener("change", () => {
  const claude = $("engine").value === "claude";
  $("claude-note").hidden = !claude;
  $("model").closest("footer") && ($("model").hidden = claude);
  browser.storage.local.set({ engine: $("engine").value });
});
$("ask").addEventListener("click", async () => {
  const tab = await activeTab();
  if (!tab) return;
  if ($("engine").value === "claude") {
    const text = await browser.tabs.executeScript(tab.id, { code: `(${grabPage})()` }).then((r) => r && r[0]).catch(() => null);
    const page = (text && text.text || "").slice(0, 12000);
    const prompt = ($("question").value.trim() || "Summarize this page and list anything worth acting on.") +
      "\n\nPage: " + (tab.title || "") + "\n" + (tab.url || "") + "\n\n" + page;
    await navigator.clipboard.writeText(prompt).catch(() => {});
    await browser.windows.create({ url: "https://claude.ai/new", type: "popup", width: 440, height: 820 });
    $("out").textContent = "Claude is open in a side window. The page text is on your clipboard. Paste it there.";
    return;
  }
  runAsk(tab.id, $("question").value);
});
$("question").addEventListener("keydown", (event) => {
  if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) $("ask").click();
});
$("model").addEventListener("change", () => browser.storage.local.set({ model: $("model").value }));
$("duckai").addEventListener("click", () => {
  const q = $("question").value.trim();
  browser.tabs.create({ url: "https://duck.ai/" + (q ? "?q=" + encodeURIComponent(q) : "") });
});
browser.tabs.onActivated.addListener(showPage);
browser.tabs.onUpdated.addListener((id, info) => {
  if (info.title || info.url) showPage();
});

showPage();
loadModels();
browser.storage.local.get("engine").then((saved) => {
  if (saved.engine === "claude") {
    $("engine").value = "claude";
    $("engine").dispatchEvent(new Event("change"));
  }
});
