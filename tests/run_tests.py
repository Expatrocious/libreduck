#!/usr/bin/env python3
"""End-to-end tests for LibreDuck. Installs LibreDuck into a throwaway home folder, starts it
headless (no window appears), and checks the real thing: the name, the add-on, the start page,
bangs, the fire button and Ask. Your own LibreDuck and its profile are never touched.

usage: python3 tests/run_tests.py [--strict] [--keep] [--screenshots DIR]
Needs LibreWolf, zip, unzip and an internet connection (the bang checks open real sites).
The Ask check runs when Ollama is serving a model on 127.0.0.1:11434 and is skipped otherwise.
"""
import argparse
import base64
import http.server
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from marionette import Marionette  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
SECRET = "PELICAN"
results = []


def check(name, ok, detail=""):
    results.append((name, bool(ok)))
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  ({detail})" if detail else ""), flush=True)


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class TestSite(http.server.BaseHTTPRequestHandler):
    """/set leaves a cookie, site storage and a history entry; /check reports what's left; /article holds a secret."""

    def do_GET(self):
        if self.path.startswith("/set"):
            body = ("<title>set</title><script>localStorage.setItem('ld','1');"
                    "document.title='stored';</script>")
            extra = [("Set-Cookie", "ld=1; Max-Age=3600; Path=/")]
        elif self.path.startswith("/check"):
            body = ("<title>check</title><script>document.title='ls='+localStorage.getItem('ld')+"
                    "';ck='+(document.cookie||'none');</script>")
            extra = []
        elif self.path.startswith("/guide"):
            body = ("<title>Keeping a backyard pond clear</title><h1>Keeping a backyard pond clear</h1>"
                    "<p>Green water usually means too much sun and too many nutrients. Floating plants such as "
                    "water lilies should cover about half of the surface to shade it.</p>"
                    "<p>A small pump that moves the whole pond volume once an hour keeps water from going stale. "
                    "Expect to pay about $60 to $120 for one sized for a 500 gallon pond.</p>"
                    "<p>Feed fish only what they finish in five minutes; leftover food feeds algae. "
                    "Scoop out fallen leaves before winter, ideally by mid November.</p>"
                    "<p>Barley straw in a mesh bag slows algae for about six months. Replace it each spring.</p>")
            extra = []
        elif self.path.startswith("/article"):
            body = ("<title>Pond notes</title><h1>Pond notes</h1><p>Ducks paddle around the pond every morning. "
                    f"The secret word on this page is {SECRET}. Geese visit in the winter.</p>")
            extra = []
        else:
            self.send_error(404)
            return
        data = body.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        for key, value in extra:
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


def shot(m, path, width, height):
    m.chrome('Services.prefs.setCharPref("layout.css.devPixelsPerPx", "2"); return true;')
    m.window_size(width, height)
    time.sleep(1.5)
    path.write_bytes(base64.b64decode(m.screenshot()))
    m.chrome('Services.prefs.clearUserPref("layout.css.devPixelsPerPx"); return true;')
    m.window_size(1280, 800)
    time.sleep(0.5)


def ollama_ready():
    try:
        with urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=3) as r:
            return b'"models":[{' in r.read().replace(b" ", b"")
    except Exception:
        return False


def main():
    ap = argparse.ArgumentParser(description="LibreDuck end-to-end tests")
    ap.add_argument("--strict", action="store_true", help="test an install made with --strict")
    ap.add_argument("--keep", action="store_true", help="keep the throwaway home folder")
    ap.add_argument("--screenshots", type=Path, help="save start page, fire and Ask screenshots here")
    args = ap.parse_args()

    home = Path(tempfile.mkdtemp(prefix="libreduck-test-"))
    env = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_CONFIG", "XDG_DATA", "MOZ_"))}
    env.update(HOME=str(home), MOZ_HEADLESS="1", MOZ_NO_REMOTE="1")
    port = free_port()
    profile = home / ".config/libreduck/profile"
    profile.mkdir(parents=True)
    overrides = [f'user_pref("marionette.port", {port});']
    (profile / "user-overrides.js").write_text("\n".join(overrides) + "\n")

    print(f"Installing into {home}", flush=True)
    run = subprocess.run([str(REPO / "install.sh")] + (["--strict"] if args.strict else []),
                         env=env, capture_output=True, text=True)
    check("install.sh finishes", run.returncode == 0, (run.stdout + run.stderr).strip().splitlines()[-1:])
    if run.returncode:
        print(run.stdout, run.stderr)
        return 1

    app = home / ".local/lib/libreduck"
    brand = subprocess.run(["unzip", "-p", str(app / "browser/omni.ja"),
                            "chrome/en-US/locale/branding/brand.properties"], capture_output=True).stdout
    check("rebuilt interface files say LibreDuck", b"brandShortName=LibreDuck" in brand)
    desktop = (home / ".local/share/applications/LibreDuck.desktop").read_text()
    check("app menu entry points at the launcher", f'Exec="{home}/.local/bin/libreduck" %u' in desktop)
    check("duck icons installed", (home / ".local/share/icons/hicolor/512x512/apps/libreduck.png").exists())
    librewolf = Path(os.path.realpath(app / "libxul.so")).parent
    stock = subprocess.run(["unzip", "-p", str(librewolf / "browser/omni.ja"),
                            "chrome/en-US/locale/branding/brand.properties"], capture_output=True).stdout
    check("LibreWolf's own files untouched", b"brandShortName=LibreWolf" in stock, str(librewolf))

    site_port = free_port()
    server = http.server.ThreadingHTTPServer(("127.0.0.1", site_port), TestSite)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    site = f"http://127.0.0.1:{site_port}"

    browser = subprocess.Popen([str(home / ".local/bin/libreduck"), "--headless", "--marionette",
                                "-remote-allow-system-access"], env=env,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    m = None
    try:
        m = Marionette(port)
        m.start()
        time.sleep(4)  # add-ons and search settle after startup

        info = m.chrome("""
          return (async () => {
            const { SearchService } = ChromeUtils.importESModule("moz-src:///toolkit/components/search/SearchService.sys.mjs");
            await SearchService.init();
            const engine = await SearchService.getDefault();
            const { AddonManager } = ChromeUtils.importESModule("resource://gre/modules/AddonManager.sys.mjs");
            const duck = await AddonManager.getAddonByID("libreduck@local");
            const ubo = await AddonManager.getAddonByID("uBlock0@raymondhill.net");
            const policy = WebExtensionPolicy.getByID("libreduck@local");
            const { AboutNewTab } = ChromeUtils.importESModule("resource:///modules/AboutNewTab.sys.mjs");
            return {
              brand: Services.strings.createBundle("chrome://branding/locale/brand.properties").GetStringFromName("brandShortName"),
              version: Services.appinfo.version,
              duck: duck ? duck.isActive : null,
              duckVersion: duck ? duck.version : null,
              privateAllowed: policy ? policy.privateBrowsingAllowed : null,
              host: policy ? policy.mozExtensionHostname : null,
              ubo: ubo ? ubo.isActive : null,
              engine: engine.name,
              engineUrl: engine.getSubmission("cats").uri.spec,
              newTab: AboutNewTab.newTabURL,
              startTabs: gBrowser.tabs.map(t => t.linkedBrowser.currentURI.spec),
              rfp: Services.prefs.getBoolPref("privacy.resistFingerprinting"),
              keepsData: !Services.prefs.getBoolPref("privacy.sanitize.sanitizeOnShutdown"),
              httpsOnly: Services.prefs.getBoolPref("dom.security.https_only_mode"),
              telemetry: Services.prefs.getBoolPref("toolkit.telemetry.enabled"),
            };
          })();""")
        ext = f"moz-extension://{info['host']}"
        check("browser calls itself LibreDuck", info["brand"] == "LibreDuck", f"LibreWolf {info['version']}")
        check("LibreDuck add-on is on", info["duck"] is True, f"v{info['duckVersion']}")
        check("add-on may run in private windows", info["privateAllowed"] is True)
        check("new tab is the LibreDuck start page", info["newTab"] == f"{ext}/home.html", info["newTab"])
        first = m.wait(lambda: (lambda u: u if u.startswith(ext) else "")(
            m.chrome("return gBrowser.tabs[0].linkedBrowser.currentURI.spec;")), timeout=15)
        check("startup shows the LibreDuck start page", bool(first),
              first or m.chrome("return gBrowser.tabs[0].linkedBrowser.currentURI.spec;"))
        check("data is kept until the fire button", info["keepsData"])
        check("fingerprint resistance " + ("on (--strict)" if args.strict else "off (dark pages)"),
              info["rfp"] == args.strict)
        check("HTTPS-only mode on", info["httpsOnly"])
        check("telemetry off", info["telemetry"] is False)
        print(f"INFO  search engine: {info['engine']} ({info['engineUrl']}); uBlock Origin active: {info['ubo']}")

        # Watch which hosts answer, to prove a bang never reaches the search engine.
        m.chrome("""
          window.__ldHosts = [];
          window.__ldObs = { observe(subject) { try { window.__ldHosts.push(subject.QueryInterface(Ci.nsIHttpChannel).URI.host); } catch (e) {} } };
          Services.obs.addObserver(window.__ldObs, "http-on-examine-response");
          Services.obs.addObserver(window.__ldObs, "http-on-examine-cached-response");
          return true;""")

        def url_now():
            return m.chrome("return gBrowser.selectedBrowser.currentURI.spec;")

        def bang(name, address, expect, engine_host):
            m.chrome("window.__ldHosts.length = 0; return true;")
            m.go(address)
            final = m.wait(lambda: (lambda u: u if u.startswith(expect) else "")(url_now()), timeout=20)
            hosts = m.chrome("return window.__ldHosts.slice();")
            check(name, bool(final) and not any(h.endswith(engine_host) for h in hosts),
                  (final or url_now())[:80])

        m.new_tab("about:blank")
        bang("bang !yt in a DuckDuckGo search never reaches DuckDuckGo",
             "https://duckduckgo.com/?q=" + urllib.request.quote("!yt pelican"),
             "https://www.youtube.com/results?search_query=pelican", "duckduckgo.com")
        bang("bang yt! form works too", "https://duckduckgo.com/?q=" + urllib.request.quote("yt! pelican"),
             "https://www.youtube.com/results?search_query=pelican", "duckduckgo.com")
        bang("bang at the end of a Google search never reaches Google",
             "https://www.google.com/search?q=" + urllib.request.quote("pelican !w"),
             "https://en.wikipedia.org/", "google.com")

        # Start page: search box uses the default engine; bangs resolve on the page itself.
        m.go(f"{ext}/home.html")
        m.wait(lambda: m.content("const q = document.getElementById('q'); return Boolean(q && q.placeholder.startsWith('Search with'));"),
               timeout=10)
        placeholder = m.content("return document.getElementById('q').placeholder;")
        check("start page names the search engine", info["engine"] in placeholder, placeholder)
        if args.screenshots:
            args.screenshots.mkdir(parents=True, exist_ok=True)
            shot(m, args.screenshots / "start-page.png", 1280, 800)
        m.type("#q", "gh! libreduck")
        m.click("button[type=submit]")
        final = m.wait(lambda: (lambda u: u if u.startswith("https://github.com/search") else "")(url_now()), timeout=20)
        check("bang from the start page", bool(final), (final or url_now())[:80])
        m.go(f"{ext}/home.html")
        m.wait(lambda: m.content("return document.readyState === 'complete';"))
        m.type("#q", "pelican facts")
        m.click("button[type=submit]")
        engine_host = info["engineUrl"].split("/")[2]
        final = m.wait(lambda: (lambda u: u if engine_host in u and "pelican" in u else "")(url_now()), timeout=20)
        check("start page searches with the default engine", bool(final), (final or url_now())[:80])

        # Fire button, private windows only: leave a cookie, site storage and history, then burn.
        m.go(f"{site}/set")
        m.wait(lambda: m.content("return document.title === 'stored';"))
        m.chrome(f"""openTrustedLinkIn("{site}/set", "window", {{ private: true }}); return true;""")
        private_open = m.wait(lambda: m.chrome("""
          return [...Services.wm.getEnumerator("navigator:browser")].filter(w => PrivateBrowsingUtils.isWindowPrivate(w)).length;"""))
        before = m.chrome(f"""
          return (async () => ({{
            cookies: Services.cookies.getCookiesFromHost("127.0.0.1", {{}}).length,
            history: await PlacesUtils.history.hasVisits("{site}/set"),
          }}))();""")
        check("test site left a cookie and a history entry", before["cookies"] > 0 and before["history"],
              f"{before}, private windows: {private_open}")
        m.go(f"{ext}/fire.html")
        m.wait(lambda: m.content("return document.readyState === 'complete';"))
        if args.screenshots:
            shot(m, args.screenshots / "fire.png", 400, 380)
        m.click("#all")  # keep normal tabs this time
        check("'close all tabs' can be switched off", m.content("return !document.getElementById('all').checked;"))
        m.click("#burn")
        state = m.wait(lambda: m.content("return document.body.dataset.state || '';"), timeout=20)
        time.sleep(1)
        after = m.chrome(f"""
          return (async () => ({{
            cookies: Services.cookies.getCookiesFromHost("127.0.0.1", {{}}).length,
            history: await PlacesUtils.history.hasVisits("{site}/set"),
            privateWindows: [...Services.wm.getEnumerator("navigator:browser")].filter(w => PrivateBrowsingUtils.isWindowPrivate(w)).length,
            tabs: gBrowser.tabs.length,
          }}))();""")
        check("fire button reports done", state == "done", state)
        check("fire closed the private window", after["privateWindows"] == 0, after)
        check("fire wiped cookies and history", after["cookies"] == 0 and after["history"] is False, after)
        check("normal tabs stay when 'close all tabs' is off", after["tabs"] > 1, after)
        m.go(f"{site}/check")
        storage = m.wait(lambda: (lambda t: t if t.startswith("ls=") else "")(m.content("return document.title;")))
        check("fire wiped site storage", storage.startswith("ls=null"), storage)

        # Ask: the page text goes to the local model and the answer comes back.
        if ollama_ready():
            m.chrome("window.__ldHosts.length = 0; return true;")
            m.new_tab(f"{site}/article")
            m.wait(lambda: m.content("return document.title === 'Pond notes';"))
            m.new_tab(f"{ext}/sidebar.html")
            m.wait(lambda: m.content("return document.getElementById('model').value;"), timeout=20)
            model = m.content("return document.getElementById('model').value;")
            started = time.time()
            m.content(f"runAsk('{site}/article', "
                      "'What is the secret word on this page? Reply with just the word.'); return true;")
            state = m.wait(lambda: (lambda s: s if s in ("done", "error") else "")(
                m.content("return document.body.dataset.state || '';")), timeout=240, every=1)
            answer = m.content("return document.getElementById('out').textContent;").strip()
            hosts = m.chrome("return window.__ldHosts.slice();")
            check(f"Ask answers from the page with {model or 'no model'}", state == "done" and SECRET in answer.upper(),
                  f"{answer[:80]!r} in {time.time() - started:.0f}s")
            check("Ask sent nothing to Duck.ai or DuckDuckGo",
                  not any(h.endswith(("duck.ai", "duckduckgo.com")) for h in hosts), ", ".join(sorted(set(hosts))))
            if args.screenshots:  # a real summary for the README
                m.new_tab(f"{site}/guide")
                m.wait(lambda: m.content("return document.title.startsWith('Keeping');"))
                m.new_tab(f"{ext}/sidebar.html")
                m.wait(lambda: m.content("return document.getElementById('model').value;"), timeout=20)
                m.content(f"runAsk('{site}/guide', ''); return true;")
                m.wait(lambda: (lambda s: s if s in ("done", "error") else "")(
                    m.content("return document.body.dataset.state || '';")), timeout=240, every=1)
                shot(m, args.screenshots / "ask.png", 420, 820)
            m.go("https://example.com/")
            m.wait(lambda: m.content("return document.readyState === 'complete' && location.host === 'example.com';"))
            # A website's request is either refused by Ollama (403) or held by LibreWolf's
            # local-network permission prompt; both mean the site can't use the model.
            outside = m.content("""const stop = new AbortController(); setTimeout(() => stop.abort(), 8000);
              return fetch('http://127.0.0.1:11434/api/chat', { method: 'POST', body: '{}', signal: stop.signal })
                .then(r => String(r.status), e => e.name === 'AbortError' ? 'held (no answer in 8s)' : 'blocked');""",
                                timeout=30)
            check("websites still can't use the local model", outside in ("403", "blocked", "held (no answer in 8s)"), outside)
        else:
            print("SKIP  Ask (no Ollama model on 127.0.0.1:11434)")

        # Fire button with "close all tabs": one fresh tab is left.
        m.go(f"{ext}/fire.html")
        m.wait(lambda: m.content("return document.readyState === 'complete';"))
        before_tabs = m.chrome("return gBrowser.tabs.length;")
        m.click("#burn")
        left = m.wait(lambda: (lambda n: n if n == 1 else 0)(m.chrome("""
          return [...Services.wm.getEnumerator("navigator:browser")].reduce((n, w) => n + w.gBrowser.tabs.length, 0);""")),
                      timeout=20)
        check("fire with 'close all tabs' leaves one fresh tab", left == 1, f"{before_tabs} tabs before")
    finally:
        if m:
            m.quit()
        try:
            browser.wait(timeout=15)
        except subprocess.TimeoutExpired:
            browser.kill()
        server.shutdown()
        if not args.keep:
            shutil.rmtree(home, ignore_errors=True)
        else:
            print(f"Kept {home}")

    failed = [name for name, ok in results if not ok]
    print(f"\n{len(results) - len(failed)} passed, {len(failed)} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
