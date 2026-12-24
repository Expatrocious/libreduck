#!/usr/bin/env python3
"""End-to-end tests for LibreDuck. Installs LibreDuck into a throwaway home folder, starts it
headless (no window appears), and checks the real thing: the name, the add-on, the start page,
bangs, Fire Button scopes and time ranges, Fireproof sites, private-window burning, Fire Windows, link
protection, options, and the AI sidebar (Duck.ai, the AI on this PC, Claude). Your own LibreDuck and
its profile are never touched.

usage: python3 tests/run_tests.py [--strict] [--keep] [--screenshots DIR]
Needs LibreWolf, zip, unzip and an internet connection (the bang checks open real sites, and the
sidebar checks send the test page to Duck.ai). The checks of the AI on this PC run when Ollama is
serving a model on 127.0.0.1:11434 and are skipped otherwise. A second server is played by the tests
on port 11436, unless a real one is running there: then the chat checks ask that one.
"""
import argparse
import base64
import http.server
import json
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
from marionette import ELEMENT, Marionette  # noqa: E402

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
        path = self.path.split("?", 1)[0]
        if path == "/set":
            body = ("<title>set</title><script>localStorage.setItem('ld','1');"
                    "document.title='stored';</script>")
            extra = [("Set-Cookie", "ld=1; Max-Age=3600; Path=/")]
        elif path == "/check":
            body = ("<title>check</title><script>document.title='ls='+localStorage.getItem('ld')+"
                    "';ck='+(document.cookie||'none')+';qs='+location.search;</script>")
            extra = []
        elif path == "/guide":
            body = ("<title>Keeping a backyard pond clear</title><h1>Keeping a backyard pond clear</h1>"
                    "<p>Green water usually means too much sun and too many nutrients. Floating plants such as "
                    "water lilies should cover about half of the surface to shade it.</p>"
                    "<p>A small pump that moves the whole pond volume once an hour keeps water from going stale. "
                    "Expect to pay about $60 to $120 for one sized for a 500 gallon pond.</p>"
                    "<p>Feed fish only what they finish in five minutes; leftover food feeds algae. "
                    "Scoop out fallen leaves before winter, ideally by mid November.</p>"
                    "<p>Barley straw in a mesh bag slows algae for about six months. Replace it each spring.</p>")
            extra = []
        elif path == "/article":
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


HELPER = "/options.html?helper"
MAIN = {}


def in_main(m, js, *args):
    """Run browser-interface code with `w` set to the window the test drives (see remember_main)."""
    return m.chrome("""const [handle, ...args] = arguments;
      const { NavigableManager } = ChromeUtils.importESModule("chrome://remote/content/shared/NavigableManager.sys.mjs");
      const w = [...Services.wm.getEnumerator("navigator:browser")]
        .find(w => w.gBrowser.browsers.some(b => NavigableManager.getIdForBrowser(b) === handle));
      """ + js, MAIN["handle"], *args)


def remember_main(m):
    """Note the tab the test drives and its window (the add-on's window id is the window's outer id)."""
    m.use("content")
    MAIN["handle"] = m.cmd("WebDriver:GetWindowHandle")["value"]
    MAIN["window"] = in_main(m, "return w.docShell.outerWindowID;")


def chrome_click(m, css):
    """A real click on the main window's own interface (counts as the user's, unlike element.click())."""
    m.use("chrome")
    for handle in m.cmd("WebDriver:GetWindowHandles"):
        m.cmd("WebDriver:SwitchToWindow", {"handle": handle, "focus": True})
        if in_main(m, "return w === window;"):
            break
    found = m.cmd("WebDriver:FindElement", {"using": "css selector", "value": css})["value"]
    m.cmd("WebDriver:ElementClick", {"id": found[ELEMENT]})


def sidebar_url(m):
    """The page in the main window's sidebar, or "" when it's closed."""
    return in_main(m, """const b = w.SidebarController.isOpen &&
        w.SidebarController.browser.contentDocument.getElementById("webext-panels-browser");
      return b ? b.currentURI.spec : "";""")


def helper_message(m, ext, message, timeout=60):
    """Send a message to LibreDuck from its options page in a second window, so the main window's
    tab stays the active one (the sidebar reads that tab). Returns the answer."""
    m.use("content")
    helper = None
    for handle in m.cmd("WebDriver:GetWindowHandles"):
        m.cmd("WebDriver:SwitchToWindow", {"handle": handle, "focus": False})
        if (m.content("return location.href;") or "").endswith(HELPER):
            helper = handle
            break
    if not helper:
        in_main(m, f'w.openTrustedLinkIn("{ext}{HELPER}", "window"); return true;')
        def find():
            for handle in m.cmd("WebDriver:GetWindowHandles"):
                m.cmd("WebDriver:SwitchToWindow", {"handle": handle, "focus": False})
                if (m.content("return location.href;") or "").endswith(HELPER) and \
                        m.content("return document.readyState === 'complete';"):
                    return handle
            return None
        helper = m.wait(find, timeout=15)
        # A new window copies the sidebar of the window it came from; the helper needs none.
        m.chrome(f"""for (const x of Services.wm.getEnumerator("navigator:browser"))
            if (x.gBrowser.selectedBrowser.currentURI.spec.endsWith("{HELPER}") && x.SidebarController.isOpen)
              x.SidebarController.hide();
          return true;""")
        m.use("content")
        m.cmd("WebDriver:SwitchToWindow", {"handle": helper, "focus": False})
    try:
        return m.content("""const [msg] = arguments;
          return browser.runtime.sendMessage(msg);""", {"windowId": MAIN["window"], **message}, timeout=timeout)
    finally:
        # Back to the main window, focused, as the user's would be: the sidebar works in the focused window.
        m.use("content")
        m.cmd("WebDriver:SwitchToWindow", {"handle": MAIN["handle"], "focus": True})


def ollama_ready():
    try:
        with urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=3) as r:
            return b'"models":[{' in r.read().replace(b" ", b"")
    except Exception:
        return False


class OwnServer(http.server.BaseHTTPRequestHandler):
    """A server of the user's own that answers like Ollama, on port 11436. It is asleep, and refuses the first question."""
    asked = []

    def answer(self, code, body):
        body = json.dumps(body).encode() + b"\n"
        self.send_response(code)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self.answer(200, {"models": [{"name": "own-model"}] if self.path == "/api/tags" else []})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        if self.path == "/api/show":
            return self.answer(200, {"capabilities": ["completion"]})
        OwnServer.asked.append(body.get("model"))
        time.sleep(1.5)
        if len(OwnServer.asked) == 1:
            return self.answer(503, {"error": "There is not enough free memory"})
        return self.answer(200, {"message": {"content": "My own server says hello."}, "done": True})

    def log_message(self, *args):
        pass


def reinstall_check(home, env, port, strict):
    """Updating LibreDuck over a profile that has already run must not keep the old interface.
    The browser caches its compiled interface in the profile and only drops it when the LibreWolf
    version changes, so install.sh leaves a flag that makes the next start rebuild the cache."""
    run = subprocess.run([str(REPO / "install.sh")] + (["--strict"] if strict else []),
                         env=env, capture_output=True, text=True)
    flag = home / ".local/lib/libreduck/browser/.purgecaches"
    check("reinstall over a used profile asks for a fresh interface cache",
          run.returncode == 0 and flag.exists(), (run.stdout + run.stderr).strip().splitlines()[-1:])
    browser = subprocess.Popen([str(home / ".local/bin/libreduck"), "--headless", "--marionette",
                                "-remote-allow-system-access"], env=env,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    m = None
    try:
        m = Marionette(port)
        m.start()
        fresh = m.wait(lambda: m.chrome(
            "return typeof gUnifiedExtensions?.renderLibreDuckExtensionsList === 'function';"), timeout=20)
        check("after the reinstall the browser rebuilds its cache and runs the new interface",
              bool(fresh) and not flag.exists(), f"flag left behind: {flag.exists()}")
        time.sleep(3)
        tabs = m.chrome("return gBrowser.tabs.map(t => t.linkedBrowser.currentURI.spec);")
        check("a restart restores the tabs without adding a blank one",
              bool(tabs) and "about:blank" not in tabs, str([t[-40:] for t in tabs]))
        ask = m.chrome("""const ids = CustomizableUI.getWidgetIdsInArea("nav-bar");
          return [ids[ids.indexOf("libreduck-ask-button") - 1], document.querySelectorAll("#libreduck-ask-button").length];""")
        check("after a restart Ask AI is still right after the address bar, once", ask == ["urlbar-container", 1], str(ask))
        tabs = m.wait(lambda: m.chrome("""const s = SidebarController.sidebarMain;
          const width = Math.round(document.getElementById("sidebar-container").getBoundingClientRect().width);
          return s && width > 0 ? [Services.prefs.getBoolPref("sidebar.verticalTabs"), s.expanded, width] : null;"""), timeout=10)
        check("after a restart vertical tabs are still collapsed to icons",
              bool(tabs) and tabs[0] and tabs[1] is False and tabs[2] < 70, str(tabs))
    finally:
        if m:
            m.quit()
        try:
            browser.wait(timeout=15)
        except subprocess.TimeoutExpired:
            browser.kill()


def main():
    ap = argparse.ArgumentParser(description="LibreDuck end-to-end tests")
    ap.add_argument("--strict", action="store_true", help="test an install made with --strict")
    ap.add_argument("--keep", action="store_true", help="keep the throwaway home folder")
    ap.add_argument("--screenshots", type=Path, help="save start page, fire and Ask screenshots here")
    args = ap.parse_args()

    home = Path(tempfile.mkdtemp(prefix="libreduck-test-"))
    env = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_CONFIG", "XDG_DATA", "MOZ_"))}
    env.update(HOME=str(home), MOZ_HEADLESS="1", MOZ_NO_REMOTE="1", MOZ_REMOTE_ALLOW_SYSTEM_ACCESS="1")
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
    check("app menu includes New Fire Window action", "new-fire-window.libreduck.invalid" in desktop)
    check("duck icons installed", (home / ".local/share/icons/hicolor/512x512/apps/libreduck.png").exists())
    librewolf = Path(os.path.realpath(app / "libxul.so")).parent
    stock = subprocess.run(["unzip", "-p", str(librewolf / "browser/omni.ja"),
                            "chrome/en-US/locale/branding/brand.properties"], capture_output=True).stdout
    check("LibreWolf's own files untouched", b"brandShortName=LibreWolf" in stock, str(librewolf))

    site_port = free_port()
    server = http.server.ThreadingHTTPServer(("127.0.0.1", site_port), TestSite)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    site = f"http://127.0.0.1:{site_port}"
    site_fp = f"http://localhost:{site_port}"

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
              fpp: Services.prefs.getBoolPref("privacy.fingerprintingProtection"),
              keepsData: !Services.prefs.getBoolPref("privacy.sanitize.sanitizeOnShutdown"),
              httpsOnly: Services.prefs.getBoolPref("dom.security.https_only_mode"),
              telemetry: Services.prefs.getBoolPref("toolkit.telemetry.enabled"),
              containers: Services.prefs.getBoolPref("privacy.userContext.enabled"),
              gpc: Services.prefs.getBoolPref("privacy.globalprivacycontrol.enabled"),
              cookieBanners: Services.prefs.getIntPref("cookiebanners.service.mode"),
              chatProvider: Services.prefs.getStringPref("browser.ml.chat.provider", ""),
              sidebarRevamp: Services.prefs.getBoolPref("sidebar.revamp", false),
              scanScopes: Services.prefs.getIntPref("extensions.startupScanScopes", 0),
            };
          })();""")
        ext = f"moz-extension://{info['host']}"
        check("browser calls itself LibreDuck", info["brand"] == "LibreDuck", f"LibreWolf {info['version']}")
        check("LibreDuck add-on is on", info["duck"] is True, f"v{info['duckVersion']}")
        check("add-on may run in private windows", info["privateAllowed"] is True)
        check("new tab is the LibreDuck start page", info["newTab"] == f"{ext}/newtab.html", info["newTab"])
        first = m.wait(lambda: (lambda u: u if u.startswith(ext) else "")(
            m.chrome("return gBrowser.tabs[0].linkedBrowser.currentURI.spec;")), timeout=15)
        check("startup shows the LibreDuck start page", bool(first),
              first or m.chrome("return gBrowser.tabs[0].linkedBrowser.currentURI.spec;"))
        check("data is kept until the fire button", info["keepsData"])
        check("an updated LibreDuck add-on is picked up before any window opens (profile add-ons scanned at start)",
              bool(info["scanScopes"] & 1), str(info["scanScopes"]))
        check("fingerprint resistance " + ("on (--strict)" if args.strict else "off (dark pages)"),
              info["rfp"] == args.strict)
        check("smart fingerprinting protection on", info["fpp"] is True)
        check("HTTPS-only mode on", info["httpsOnly"])
        check("telemetry off", info["telemetry"] is False)
        check("containers enabled for Fire Windows", info["containers"] is True)
        check("cookie-banner rejection and GPC enabled", info["cookieBanners"] == 1 and info["gpc"] is True)
        check("AI chatbot sidebar enabled (Claude default)",
              info["sidebarRevamp"] is True and "claude.ai" in info["chatProvider"], info["chatProvider"])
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
            # Start from a blank page: leaving the previous result (YouTube) sends its own
            # beacons to play.google.com, which would look like the search reaching Google.
            m.go("about:blank")
            time.sleep(1.5)
            m.chrome("window.__ldHosts.length = 0; return true;")
            m.go(address)
            final = m.wait(lambda: (lambda u: u if u.startswith(expect) else "")(url_now()), timeout=20)
            hosts = m.chrome("return window.__ldHosts.slice();")
            leaked = sorted({h for h in hosts if h.endswith(engine_host)})
            check(name, bool(final) and not leaked,
                  (final or url_now())[:80] + (f" (reached {', '.join(leaked)})" if leaked else ""))

        m.new_tab("about:blank")
        bang("bang !yt in a DuckDuckGo search never reaches DuckDuckGo",
             "https://duckduckgo.com/?q=" + urllib.request.quote("!yt pelican"),
             "https://www.youtube.com/results?search_query=pelican", "duckduckgo.com")
        bang("bang yt! form works too", "https://duckduckgo.com/?q=" + urllib.request.quote("yt! pelican"),
             "https://www.youtube.com/results?search_query=pelican", "duckduckgo.com")
        bang("bang at the end of a Google search never reaches Google",
             "https://www.google.com/search?q=" + urllib.request.quote("pelican !w"),
             "https://en.wikipedia.org/", "google.com")

        # Link protection: tracking params stripped while real params stay.
        m.go(f"{site}/check?utm_source=test&fbclid=xyz&keep=1")
        qs_title = m.wait(lambda: (lambda t: t if ";qs=" in t else "")(m.content("return document.title;")), timeout=10)
        check("link protection strips tracking params (utm/fbclid)",
              ";qs=?keep=1" in qs_title and "utm_source" not in qs_title and "fbclid" not in qs_title, qs_title)

        # Start page: search box uses the default engine; bangs resolve on the page itself.
        m.go(f"{ext}/newtab.html")
        m.wait(lambda: info["engine"] in (m.content("const q = document.getElementById('q'); return q ? q.placeholder : '';") or ""),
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
        m.go(f"{ext}/newtab.html")
        m.wait(lambda: m.content("return document.readyState === 'complete';"))
        m.type("#q", "pelican facts")
        m.click("button[type=submit]")
        engine_host = info["engineUrl"].split("/")[2]
        final = m.wait(lambda: (lambda u: u if engine_host in u and "pelican" in u else "")(url_now()), timeout=20)
        check("start page searches with the default engine", bool(final), (final or url_now())[:80])

        # Options page: Duck Player & Fireproof sites work and persist.
        m.go(f"{ext}/options.html")
        m.wait(lambda: m.content("return document.readyState === 'complete';"))
        m.content("document.getElementById('duckPlayer').value = 'always'; document.getElementById('duckPlayer').onchange(); return true;")
        time.sleep(0.4)
        m.go(f"{ext}/options.html")
        m.wait(lambda: m.content("return document.getElementById('duckPlayer').value === 'always';"), timeout=10)
        check("options page saves Duck Player setting", m.content("return document.getElementById('duckPlayer').value;") == "always")
        m.content("document.getElementById('duckPlayer').value = 'ask'; document.getElementById('duckPlayer').onchange(); return true;")

        # Fire Window: opens isolated container window and cleans up when closed.
        win_before = m.chrome('return [...Services.wm.getEnumerator("navigator:browser")].length;')
        m.go(f"{ext}/newtab.html")
        m.wait(lambda: m.content("return document.readyState === 'complete';"))
        m.click("#fireWindow")
        win_opened = m.wait(lambda: m.chrome('return [...Services.wm.getEnumerator("navigator:browser")].length;') > win_before, timeout=15)
        check("New Fire Window opens a separate browser window", bool(win_opened))
        if win_opened:
            m.chrome("""
              const wins = [...Services.wm.getEnumerator("navigator:browser")];
              for (const w of wins.slice(1)) w.close();
              return true;""")
            m.wait(lambda: m.chrome('return [...Services.wm.getEnumerator("navigator:browser")].length;') == win_before, timeout=10)

        # Fire Button + Fireproof sites + private window burning:
        # Leave cookies/storage on 127.0.0.1 (NOT fireproof) and localhost (FIREPROOF), plus open a private window.
        m.go(f"{site}/set")
        m.wait(lambda: m.content("return document.title === 'stored';"))
        m.new_tab(f"{site_fp}/set")
        m.wait(lambda: m.content("return document.title === 'stored';"))
        m.chrome(f"""openTrustedLinkIn("{site}/set", "window", {{ private: true }}); return true;""")
        private_open = m.wait(lambda: m.chrome("""
          return [...Services.wm.getEnumerator("navigator:browser")].filter(w => PrivateBrowsingUtils.isWindowPrivate(w)).length;"""))
        before = m.chrome(f"""
          return (async () => ({{
            c1: Services.cookies.getCookiesFromHost("127.0.0.1", {{}}).length,
            c2: Services.cookies.getCookiesFromHost("localhost", {{}}).length,
            history: await PlacesUtils.history.hasVisits("{site}/set"),
          }}))();""")
        check("test sites left cookies and history", before["c1"] > 0 and before["c2"] > 0 and before["history"],
              f"{before}, private windows: {private_open}")

        # Fireproof localhost via options page.
        m.go(f"{ext}/options.html")
        m.wait(lambda: m.content("return document.readyState === 'complete';"))
        m.type("#site", "localhost")
        m.click("#add button")
        fp_added = m.wait(lambda: "localhost" in (m.content("return document.getElementById('list').textContent;") or ""), timeout=10)
        check("Fireproof site added via options", bool(fp_added))

        # Test "This tab" scope keeps other open tabs intact.
        m.new_tab(f"{ext}/popup.html")
        m.wait(lambda: m.content("return document.body.dataset.ready === 'true';"))
        fp_row = m.content("""const fp = document.getElementById('fp');
          return { hidden: fp.hidden, display: getComputedStyle(fp).display };""")
        check("Fire popup shows no empty Fireproof bar when the tab has no website",
              fp_row["hidden"] and fp_row["display"] == "none", str(fp_row))
        if args.screenshots:
            shot(m, args.screenshots / "fire.png", 400, 460)
        tabs_before_scope = m.chrome("return gBrowser.tabs.length;")
        m.click("input[name=scope][value=tab]")
        m.click("#burn")
        # Wait for burn animation tab to settle back to normal tabs
        time.sleep(3.2)
        tabs_after_scope = m.chrome("return gBrowser.tabs.length;")
        check("Fire 'This tab' keeps other open tabs", tabs_after_scope >= tabs_before_scope - 1 and tabs_after_scope > 1,
              f"{tabs_before_scope} -> {tabs_after_scope}")
        m.resync()

        # Test "Everything" scope: wipes 127.0.0.1, closes private window, KEEPS fireproof localhost cookie, leaves 1 tab.
        m.new_tab(f"{ext}/popup.html")
        m.wait(lambda: m.content("return document.body.dataset.ready === 'true';"))
        m.click("#burn")
        # Wait for burn animation to finish (burn.html closes itself and leaves 1 fresh newtab)
        left = m.wait(lambda: (lambda r: r["tabs"] if r["tabs"] == 1 and r["url"].endswith("/newtab.html") else 0)(m.chrome("""
          const wins = [...Services.wm.getEnumerator("navigator:browser")];
          const tabs = wins.reduce((n, w) => n + w.gBrowser.tabs.length, 0);
          const url = wins[0] && wins[0].gBrowser.selectedBrowser ? wins[0].gBrowser.selectedBrowser.currentURI.spec : "";
          return { tabs, url };""")),
                      timeout=25)
        time.sleep(0.5)
        m.resync()
        after = m.chrome(f"""
          return (async () => ({{
            c1: Services.cookies.getCookiesFromHost("127.0.0.1", {{}}).length,
            c2: Services.cookies.getCookiesFromHost("localhost", {{}}).length,
            history: await PlacesUtils.history.hasVisits("{site}/set"),
            privateWindows: [...Services.wm.getEnumerator("navigator:browser")].filter(w => PrivateBrowsingUtils.isWindowPrivate(w)).length,
          }}))();""")
        check("fire Everything leaves one fresh tab", left == 1, f"tabs={left}")
        check("fire closed the private window", after["privateWindows"] == 0, after)
        check("fire wiped non-fireproof cookies and history", after["c1"] == 0 and after["history"] is False, after)
        check("fire kept Fireproof site cookies (localhost)", after["c2"] > 0, after)
        m.go(f"{site}/check")
        storage = m.wait(lambda: (lambda t: t if t.startswith("ls=") else "")(m.content("return document.title;")))
        check("fire wiped non-fireproof site storage", storage.startswith("ls=null"), storage)

        # Fire with a time range ("Last hour", like DuckDuckGo's): the last hour's history, cookies and the
        # storage of sites opened in it go; a visit from three days ago stays, and so do Fireproof sites.
        m.go(f"{site}/set")
        m.wait(lambda: m.content("return document.title === 'stored';"))
        m.new_tab(f"{site_fp}/set")
        m.wait(lambda: m.content("return document.title === 'stored';"))
        m.chrome("""
          return PlacesUtils.history.insert({ url: "http://old-visit.invalid/page",
            visits: [{ date: new Date(Date.now() - 3 * 86400e3) }] }).then(() => true);""")
        m.new_tab(f"{ext}/popup.html")
        m.wait(lambda: m.content("return document.body.dataset.ready === 'true';"))
        hour_text = m.content("""const r = document.getElementById('range');
          r.value = 'hour'; r.dispatchEvent(new Event('change'));
          return [document.querySelector('input[value=everything]').checked, document.getElementById('everythingText').textContent];""")
        check("Fire Button offers a time range, like DuckDuckGo's (last hour picks Everything and says so)",
              hour_text[0] is True and "last hour" in hour_text[1], str(hour_text))
        m.click("#burn")
        m.wait(lambda: (lambda r: r if r == 1 else 0)(m.chrome("""
          const wins = [...Services.wm.getEnumerator("navigator:browser")];
          const url = wins[0].gBrowser.selectedBrowser.currentURI.spec;
          return wins.reduce((n, w) => n + w.gBrowser.tabs.length, 0) === 1 && url.endsWith("/newtab.html") ? 1 : 0;""")),
               timeout=25)
        time.sleep(0.5)
        m.resync()
        ranged = m.chrome(f"""
          return (async () => ({{
            c1: Services.cookies.getCookiesFromHost("127.0.0.1", {{}}).length,
            c2: Services.cookies.getCookiesFromHost("localhost", {{}}).length,
            recent: await PlacesUtils.history.hasVisits("{site}/set"),
            old: await PlacesUtils.history.hasVisits("http://old-visit.invalid/page"),
          }}))();""")
        check("Last hour wipes the hour's history and cookies but keeps a visit from 3 days ago",
              ranged["c1"] == 0 and ranged["recent"] is False and ranged["old"] is True, ranged)
        check("Last hour keeps Fireproof site cookies", ranged["c2"] > 0, ranged)
        m.go(f"{site}/check")
        storage = m.wait(lambda: (lambda t: t if t.startswith("ls=") else "")(m.content("return document.title;")))
        check("Last hour wipes storage of the sites opened in that hour", storage.startswith("ls=null"), storage)
        m.new_tab(f"{ext}/popup.html")
        m.wait(lambda: m.content("return document.body.dataset.ready === 'true';"))
        remembered = m.wait(lambda: m.content("return document.getElementById('range').value;") == "hour", timeout=5)
        check("Fire Button remembers the time range", bool(remembered))
        m.content("""const r = document.getElementById('range'); r.value = 'all'; r.dispatchEvent(new Event('change')); return true;""")
        time.sleep(0.3)
        m.chrome("gBrowser.removeTab(gBrowser.selectedTab); return true;")
        m.resync()

        # Incognito Fire Button: plays fire animation inside incognito window, then closes all incognito tabs & window.
        m.use("content")
        normal_handles = set(m.cmd("WebDriver:GetWindowHandles"))
        m.chrome(f"""
          openTrustedLinkIn("{site}/set", "window", {{ private: true }});
          return true;""")
        priv_ready = m.wait(lambda: m.chrome(f"""
          const pws = [...Services.wm.getEnumerator("navigator:browser")].filter(w => PrivateBrowsingUtils.isWindowPrivate(w));
          if (!pws.length || !pws[0].gBrowser || !pws[0].gBrowserInit?.delayedStartupFinished) return 0;
          if (pws[0].gBrowser.tabs.length < 3) {{
            pws[0].gBrowser.addTrustedTab("{site}/article");
            pws[0].gBrowser.selectedTab = pws[0].gBrowser.addTrustedTab("{ext}/popup.html");
          }}
          const spec = pws[0].gBrowser.selectedBrowser?.currentURI?.spec || "";
          return (pws[0].gBrowser.tabs.length >= 3 && spec.endsWith("/popup.html")) ? pws[0].gBrowser.tabs.length : 0;"""),
                            timeout=15, every=0.25)
        check("incognito window opened with multiple tabs", priv_ready >= 3, f"incognito tabs={priv_ready}")
        m.use("content")
        priv_handles = [h for h in m.cmd("WebDriver:GetWindowHandles") if h not in normal_handles]
        for h in reversed(priv_handles):
            m.cmd("WebDriver:SwitchToWindow", {"handle": h, "focus": True})
            if (m.content("return location.href;") or "").endswith("/popup.html"):
                break
        m.wait(lambda: m.content("return document.body.dataset.ready === 'true';"), timeout=10, every=0.2)
        m.content("document.getElementById('burn').click(); return true;")
        m.cmd("WebDriver:SwitchToWindow", {"handle": next(iter(normal_handles)), "focus": True})
        priv_anim = m.wait(lambda: m.chrome("""
          const pw = [...Services.wm.getEnumerator("navigator:browser")].find(w => PrivateBrowsingUtils.isWindowPrivate(w));
          if (!pw || !pw.gBrowser) return "";
          const spec = pw.gBrowser.selectedBrowser?.currentURI?.spec || "";
          return (spec.endsWith("/burn.html") && pw.gBrowser.tabs.length === 1) ? spec : "";"""),
                           timeout=8, every=0.1)
        check("incognito Fire Button plays burn.html animation and closes other incognito tabs",
              bool(priv_anim), priv_anim)
        priv_closed = m.wait(lambda: m.chrome("""
          return [...Services.wm.getEnumerator("navigator:browser")].filter(w => PrivateBrowsingUtils.isWindowPrivate(w)).length === 0;"""),
                             timeout=12, every=0.2)
        normal_alive = m.chrome("""
          return [...Services.wm.getEnumerator("navigator:browser")].filter(w => !PrivateBrowsingUtils.isWindowPrivate(w)).length;""")
        check("incognito window closes completely after fire animation finishes",
              bool(priv_closed) and normal_alive >= 1, f"normalWindows={normal_alive}")
        m.resync()

        # Chrome-style Extensions button: opens dropdown in place (even when all extensions are pinned),
        # pins/unpins toolbar buttons, and toggles extensions off/on without navigating to about:addons.
        m.go(f"{site}/article")
        m.wait(lambda: m.content("return document.title === 'Pond notes';"))
        ext_btn_visible = m.chrome("""
          const btn = document.getElementById("unified-extensions-button");
          return Boolean(btn && !btn.hidden);""")
        check("Extensions button is visible on the top toolbar", bool(ext_btn_visible))

        # Pressed toolbar buttons: the icon sits on the button's own color, with no dark square
        # behind it (a bare :root in userChrome.css used to paint every interface SVG's background).
        icon_px = m.chrome("""
          return (async () => {
            const btn = document.getElementById("PanelUI-menu-button");
            btn.setAttribute("open", "true");
            await new Promise(r => setTimeout(r, 400));
            const icon = btn.querySelector(".toolbarbutton-icon");
            const box = btn.querySelector(".toolbarbutton-badge-stack") || icon;
            const ir = icon.getBoundingClientRect(), br = box.getBoundingClientRect();
            const c = document.createElementNS("http://www.w3.org/1999/xhtml", "canvas");
            c.width = Math.ceil(br.width); c.height = Math.ceil(br.height);
            const ctx = c.getContext("2d");
            ctx.drawWindow(window, br.left, br.top, br.width, br.height, "rgb(255,0,255)");
            const px = (x, y) => Array.from(ctx.getImageData(Math.floor(x - br.left), Math.floor(y - br.top), 1, 1).data.slice(0, 3));
            const out = { corner: px(ir.left + 1, ir.top + 1), button: px(br.left + 3, br.top + br.height / 2), size: [ir.width, ir.height] };
            btn.removeAttribute("open");
            return out;
          })();""")
        check("pressed toolbar buttons show no dark square behind the icon",
              max(abs(a - b) for a, b in zip(icon_px["corner"], icon_px["button"])) <= 6
              and icon_px["corner"] != [23, 22, 28], str(icon_px))

        popups = m.chrome("""
          const look = id => { const cs = getComputedStyle(document.getElementById(id));
            return [cs.backgroundColor, cs.getPropertyValue("--panel-background-color").trim()]; };
          return { panel: look("unified-extensions-panel"), menu: look("contentAreaContextMenu"),
                   appMenu: look("appMenu-popup") };""")
        check("popups and menus are one rounded card with nothing painted behind them",
              all(v[0] == "rgba(0, 0, 0, 0)" and v[1].lower() == "#24232b" for v in popups.values()), str(popups))

        builtin_fire = m.chrome("""
          return { pref: Services.prefs.getBoolPref("browser.fireButton.enabled"),
                   node: Boolean(document.getElementById("fire-button")) };""")
        check("only LibreDuck's own Fire Button is on the toolbar (LibreWolf's built-in one is off)",
              builtin_fire["pref"] is False and not builtin_fire["node"], str(builtin_fire))

        m.chrome("""
          // Ensure every active extension with a widget starts pinned to nav-bar to test the no-redirect guarantee.
          for (const p of gUnifiedExtensions.getActivePolicies()) {
            const ba = gUnifiedExtensions.browserActionFor(p);
            if (ba?.id) gUnifiedExtensions.pinToToolbar(ba.id, true);
          }
          return gUnifiedExtensions.togglePanel();""")
        panel_rows = m.wait(lambda: m.chrome("""
          const panel = document.getElementById("unified-extensions-panel");
          const rows = document.querySelectorAll("#libreduck-extensions-list .ld-ext-row");
          return (panel && (panel.state === "open" || panel.state === "showing") && rows.length > 0) ? rows.length : 0;"""),
                            timeout=10, every=0.2)
        tabs_urls = m.chrome("return gBrowser.tabs.map(t => t.linkedBrowser.currentURI.spec);")
        check("Extensions button opens Chrome-style dropdown in place without opening about:addons",
              panel_rows >= 1 and not any("about:addons" in u for u in tabs_urls),
              f"rows={panel_rows}, url={url_now()}")

        pin_test = m.chrome("""
          return (async () => {
            const wid = gUnifiedExtensions._widgetIdForAddonId("libreduck@local");
            const before = CustomizableUI.getPlacementOfWidget(wid)?.area;
            document.querySelector('#libreduck-extensions-list .ld-ext-pin[data-extension-id="libreduck@local"]').click();
            await new Promise(r => setTimeout(r, 80));
            const unpinnedBtn = document.querySelector('#libreduck-extensions-list .ld-ext-pin[data-extension-id="libreduck@local"]');
            const unpinned = CustomizableUI.getPlacementOfWidget(wid)?.area;
            const unpinnedPressed = unpinnedBtn?.getAttribute("aria-pressed");
            unpinnedBtn.click();
            await new Promise(r => setTimeout(r, 80));
            const repinnedBtn = document.querySelector('#libreduck-extensions-list .ld-ext-pin[data-extension-id="libreduck@local"]');
            const repinned = CustomizableUI.getPlacementOfWidget(wid)?.area;
            const repinnedPressed = repinnedBtn?.getAttribute("aria-pressed");
            return {
              before,
              unpinned,
              unpinnedPressed,
              repinned,
              repinnedPressed,
              panelState: document.getElementById("unified-extensions-panel")?.state,
            };
          })();""")
        check("Extensions dropdown pins and unpins toolbar buttons in place",
              pin_test["before"] == "nav-bar"
              and pin_test["unpinned"] == "unified-extensions-area"
              and pin_test["unpinnedPressed"] == "false"
              and pin_test["repinned"] == "nav-bar"
              and pin_test["repinnedPressed"] == "true"
              and pin_test["panelState"] in ("open", "showing"),
              str(pin_test))

        target_ext_id = m.chrome("""
          return (async () => {
            const { AddonManager } = ChromeUtils.importESModule("resource://gre/modules/AddonManager.sys.mjs");
            const ubo = await AddonManager.getAddonByID("uBlock0@raymondhill.net");
            return (ubo && ubo.isActive) ? "uBlock0@raymondhill.net" : "libreduck@local";
          })();""")
        m.chrome(f"""
          window._ldRowBefore = document.querySelector('#libreduck-extensions-list .ld-ext-row[data-extension-id="{target_ext_id}"]');
          document.querySelector('#libreduck-extensions-list .ld-ext-toggle[data-extension-id="{target_ext_id}"]').click();
          return true;""")
        toggled_off = m.wait(lambda: m.chrome(f"""
          return (async () => {{
            const {{ AddonManager }} = ChromeUtils.importESModule("resource://gre/modules/AddonManager.sys.mjs");
            const a = await AddonManager.getAddonByID("{target_ext_id}");
            const sw = document.querySelector('#libreduck-extensions-list .ld-ext-toggle[data-extension-id="{target_ext_id}"]');
            return Boolean(a && !a.isActive && a.userDisabled && sw && sw.getAttribute("aria-checked") === "false");
          }})();"""), timeout=10, every=0.2)
        m.chrome(f"""
          document.querySelector('#libreduck-extensions-list .ld-ext-toggle[data-extension-id="{target_ext_id}"]').click();
          return true;""")
        toggled_on = m.wait(lambda: m.chrome(f"""
          return (async () => {{
            const {{ AddonManager }} = ChromeUtils.importESModule("resource://gre/modules/AddonManager.sys.mjs");
            const a = await AddonManager.getAddonByID("{target_ext_id}");
            const sw = document.querySelector('#libreduck-extensions-list .ld-ext-toggle[data-extension-id="{target_ext_id}"]');
            return Boolean(a && a.isActive && !a.userDisabled && sw && sw.getAttribute("aria-checked") === "true");
          }})();"""), timeout=10, every=0.2)
        same_row = m.chrome(f"""
          const row = document.querySelector('#libreduck-extensions-list .ld-ext-row[data-extension-id="{target_ext_id}"]');
          return Boolean(row && row === window._ldRowBefore);""")
        check("Extensions dropdown switches slide in place (the row is updated, not rebuilt)", bool(same_row))
        still_on_article = url_now() == f"{site}/article" and not any(
            "about:addons" in u for u in m.chrome("return gBrowser.tabs.map(t => t.linkedBrowser.currentURI.spec);")
        )
        m.chrome("if (gUnifiedExtensions.isPanelOpen()) PanelMultiView.hidePopup(gUnifiedExtensions.panel); return true;")
        check("Extensions dropdown toggles extensions off and on in place without leaving the page",
              bool(toggled_off) and bool(toggled_on) and still_on_article,
              f"ext={target_ext_id}, off={toggled_off}, on={toggled_on}")
        time.sleep(0.5)
        m.resync()

        # The AI sidebar. The Ask AI button on the toolbar, right after the address bar, opens it on the
        # right, like the Duck.ai button in DuckDuckGo's browser. Duck.ai is the default: the sidebar
        # becomes duck.ai itself, with LibreDuck's bar on it.
        remember_main(m)
        helper_message(m, ext, {"type": "get-settings"})
        m.go(f"{site}/article")
        m.wait(lambda: m.content("return document.title === 'Pond notes';"))
        # Web games need WebGL; LibreWolf's hidden per-site prompt blocked it (kept with --strict).
        gl = m.content('const c = document.createElement("canvas"); return Boolean(c.getContext("webgl2") || c.getContext("webgl"));')
        check("web pages get 3D graphics for games (WebGL)" + (": blocked until allowed (--strict)" if args.strict else ""),
              gl is (not args.strict), f"WebGL {'on' if gl else 'off'}")
        ask = in_main(m, """const b = w.document.getElementById("libreduck-ask-button");
          const ids = CustomizableUI.getWidgetIdsInArea("nav-bar");
          const text = b && b.querySelector(".toolbarbutton-text");
          const r = b ? b.getBoundingClientRect() : { width: 0, height: 0 };
          return { shown: Boolean(b && r.width > 0), width: Math.round(r.width), height: Math.round(r.height),
            label: text && w.getComputedStyle(text).display !== "none" && text.getBoundingClientRect().width > 20 ? b.label : "",
            after: ids[ids.indexOf(b ? b.id : "") - 1], old: Boolean(w.document.getElementById("pageAction-urlbar-libreduck_local")) };""")
        check("the Ask AI button is on the toolbar right after the address bar, labeled and big",
              ask["shown"] and ask["after"] == "urlbar-container" and ask["label"] == "Ask AI"
              and ask["width"] >= 80 and ask["height"] >= 36, str(ask))
        check("the small duck in the address bar is gone", ask["old"] is False, str(ask))
        chrome_click(m, "#libreduck-ask-button")
        opened = m.wait(lambda: (lambda u: u if u.startswith("https://duck.ai/") else "")(sidebar_url(m)), timeout=15)
        check("Ask AI opens the sidebar on Duck.ai, DuckDuckGo's AI chat", bool(opened), sidebar_url(m) or "closed")
        side = in_main(m, """const box = w.document.getElementById("sidebar-box").getBoundingClientRect();
          const b = w.document.getElementById("libreduck-ask-button");
          return { left: Math.round(box.left), width: Math.round(box.width), window: w.innerWidth,
                   pressed: b.hasAttribute("checked") && b.getAttribute("aria-pressed") === "true" };""")
        check("the sidebar opens on the right", side["width"] > 0 and side["left"] > side["window"] / 2, str(side))
        check("Ask AI looks pressed while the sidebar is open", side["pressed"], str(side))
        bar = m.wait(lambda: (lambda r: r if r and r.get("placed") else None)(
            helper_message(m, ext, {"type": "ai-bar-test"})), timeout=40, every=1)
        check("LibreDuck's bar sits on Duck.ai's question box", bool(bar), str(bar))
        summary = helper_message(m, ext, {"type": "ai-bar-test", "press": "summarize"}, timeout=90)
        check("Summarize this page sends the open page to Duck.ai and starts a chat",
              bool(summary and summary.get("ok") and summary.get("started")), str(summary)[:200])
        filled = helper_message(m, ext, {"type": "ai-bar-test", "press": "page", "fill": "What does barley straw do?"},
                                timeout=60)
        check("Ask about this page puts the page in Duck.ai's box, under a question already typed",
              bool(filled and filled.get("filled")) and
              filled.get("boxStart", "").startswith("What does barley straw do?\n\nPage: Pond notes"), str(filled)[:200])
        attached = helper_message(m, ext, {"type": "ai-bar-test", "press": "shot"}, timeout=60)
        check("Screenshot attaches a picture of the tab to Duck.ai (sent only when you send it)",
              bool(attached and attached.get("attached")), str(attached)[:200])

        # The duck on the bar switches to the AI on this PC; the sidebar's tabs switch back and forth.
        helper_message(m, ext, {"type": "ai-bar-test", "press": "local"})
        local_url = m.wait(lambda: (lambda u: u if u.endswith("/sidebar.html") else "")(sidebar_url(m)), timeout=10)
        state = m.wait(lambda: (lambda r: r if r and r["page"] == "Pond notes" else None)(
            helper_message(m, ext, {"type": "sidebar-test"})), timeout=10)
        state = state or helper_message(m, ext, {"type": "sidebar-test"})
        check("the duck switches the sidebar to the AI on this PC, reading the open page",
              bool(local_url) and bool(state) and state["mode"] == "local" and state["page"] == "Pond notes", str(state))
        helper_message(m, ext, {"type": "sidebar-test", "press": "tab-claude"})
        state = helper_message(m, ext, {"type": "sidebar-test"})
        check("Claude is the third choice", bool(state) and state["mode"] == "claude", str(state))
        helper_message(m, ext, {"type": "sidebar-test", "press": "tab-duckai"})
        back = m.wait(lambda: (lambda u: u if u.startswith("https://duck.ai/") else "")(sidebar_url(m)), timeout=10)
        check("the Duck.ai tab turns the sidebar back into Duck.ai", bool(back), sidebar_url(m))
        # Back to the AI on this PC for the chat checks (the duck on the bar was checked above).
        helper_message(m, ext, {"type": "ai-mode", "mode": "local"})
        m.wait(lambda: helper_message(m, ext, {"type": "sidebar-test"}), timeout=20)

        # A server of your own on port 11436 is found beside Ollama, its model is picked the first time it
        # shows up, and what it says when something is wrong arrives in plain words.
        try:
            own = http.server.ThreadingHTTPServer(("127.0.0.1", 11436), OwnServer)
        except OSError:
            own = None
            print("SKIP  a pretend server on 127.0.0.1:11436 (a real one is running there)")
        if own:
            threading.Thread(target=own.serve_forever, daemon=True).start()
            helper_message(m, ext, {"type": "sidebar-test", "press": "tab-claude"})
            helper_message(m, ext, {"type": "sidebar-test", "press": "tab-local"})
            state = m.wait(lambda: (lambda r: r if r and r["model"] == "own-model" else None)(
                helper_message(m, ext, {"type": "sidebar-test"})), timeout=10) or helper_message(m, ext, {"type": "sidebar-test"})
            check("a server of your own beside Ollama is found, and its model is picked", state["model"] == "own-model" and
                  (len(state["models"]) > 1 or not ollama_ready()), str(state["models"]))

            def own_answer(done):
                helper_message(m, ext, {"type": "sidebar-test", "press": "ask", "question": "Hello?"})
                waking = m.wait(lambda: any("Waking up" in x for x in helper_message(m, ext, {"type": "sidebar-test"})["log"][-1:]), timeout=5, every=0.2)
                r = m.wait(lambda: (lambda r: r if r["state"] == done else None)(helper_message(m, ext, {"type": "sidebar-test"})), timeout=15)
                return waking, (r or {"log": [""]})["log"][-1]
            waking, said = own_answer("error")
            check("a sleeping model is announced (Waking up the model)", bool(waking))
            check("what is wrong comes in plain words", said == "There is not enough free memory.", repr(said))
            check("and then it answers", own_answer("done")[1] == "My own server says hello." and set(OwnServer.asked) == {"own-model"}, str(OwnServer.asked))
            own.shutdown()
            own.server_close()
            helper_message(m, ext, {"type": "sidebar-test", "press": "newChat"})
            helper_message(m, ext, {"type": "sidebar-test", "press": "tab-claude"})
            helper_message(m, ext, {"type": "sidebar-test", "press": "tab-local"})
            state = m.wait(lambda: (lambda r: r if r and "own-model" not in r["models"] else None)(
                helper_message(m, ext, {"type": "sidebar-test"})), timeout=10)
            check("when it is gone, Ollama's models are left", bool(state) and (state["model"] != "" or not ollama_ready()), str(state and state["models"]))

        if ollama_ready():
            # The AI on this PC: a chat about the open page, with nothing sent to Duck.ai or DuckDuckGo.
            def local_answer(question=None, press="ask"):
                msg = {"type": "sidebar-test", "press": press}
                if question is not None:
                    msg["question"] = question
                helper_message(m, ext, msg)
                return m.wait(lambda: (lambda r: r if r and r["state"] in ("done", "error") else None)(
                    helper_message(m, ext, {"type": "sidebar-test"})), timeout=240, every=2)
            in_main(m, "w.__ldHosts.length = 0; return true;")
            started = time.time()
            r = local_answer("What is the secret word on this page? Reply with just the word.")
            answer = (r or {}).get("log", [""])[-1]
            hosts = in_main(m, "return w.__ldHosts.slice();")
            check("the AI on this PC answers from the open page", bool(r) and r["state"] == "done" and SECRET in answer.upper(),
                  f"{answer[:80]!r} in {time.time() - started:.0f}s")
            check("asking the AI on this PC sent nothing to Duck.ai or DuckDuckGo",
                  not any(h.endswith(("duck.ai", "duckduckgo.com")) for h in hosts), ", ".join(sorted(set(hosts))))
            r = local_answer("Which birds visit in the winter? One word.")
            answer = (r or {}).get("log", [""])[-1]
            check("it's a chat: a follow-up question still knows the page", bool(r) and "GEESE" in answer.upper(), repr(answer[:80]))
            helper_message(m, ext, {"type": "sidebar-test", "press": "usePage"})
            r = local_answer("What is 12 times 12? Just the number.")
            answer = (r or {}).get("log", [""])[-1]
            state = helper_message(m, ext, {"type": "sidebar-test", "press": "usePage"})
            check("with Use this page off it's a plain chat", bool(r) and "144" in answer and r["usePage"] is False,
                  repr(answer[:80]))
            if args.screenshots:
                # The picture is of the sidebar's page in a narrow window, so the sidebar itself is closed.
                in_main(m, "w.SidebarController.hide(); return true;")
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
            outside = m.content("""const stop = new AbortController(); setTimeout(() => stop.abort(), 8000);
              return fetch('http://127.0.0.1:11434/api/chat', { method: 'POST', body: '{}', signal: stop.signal })
                .then(r => String(r.status), e => e.name === 'AbortError' ? 'held (no answer in 8s)' : 'blocked');""",
                                timeout=30)
            check("websites still can't use the local model", outside in ("403", "blocked", "held (no answer in 8s)"), outside)
        else:
            print("SKIP  Ask (no Ollama model on 127.0.0.1:11434)")
        helper_message(m, ext, {"type": "ai-mode", "mode": "duckai"})
        # Ask AI closes the sidebar again (opening it first if a step above closed it).
        if not sidebar_url(m):
            chrome_click(m, "#libreduck-ask-button")
            m.wait(lambda: sidebar_url(m), timeout=15)
        chrome_click(m, "#libreduck-ask-button")
        closed = m.wait(lambda: in_main(m, """const b = w.document.getElementById("libreduck-ask-button");
          return !w.SidebarController.isOpen && !b.hasAttribute("checked");"""), timeout=10)
        check("Ask AI closes the sidebar again and stops looking pressed", bool(closed))
        # Vertical tabs stay on the left, the browser's side for them, while Ask AI opens on the right.
        collapse_button = """const b = w.document.getElementById("sidebar-button");
          return [CustomizableUI.getWidgetIdsInArea("nav-bar")[0], b ? Math.round(b.getBoundingClientRect().width) : -1];"""
        on_top = in_main(m, collapse_button)
        in_main(m, 'Services.prefs.setBoolPref("sidebar.verticalTabs", true); return true;')
        m.wait(lambda: in_main(m, 'return Boolean(w.gBrowser.tabContainer.closest("#sidebar-container"));'), timeout=10)
        chrome_click(m, "#libreduck-ask-button")
        m.wait(lambda: sidebar_url(m), timeout=15)
        sides = m.wait(lambda: in_main(m, """const r = (id) => w.document.getElementById(id).getBoundingClientRect();
          const tabs = r("sidebar-container"), page = r("tabbrowser-tabbox"), box = r("sidebar-box");
          if (!w.SidebarController.isOpen || box.width === 0) return null;
          return { tabs: [Math.round(tabs.left), Math.round(tabs.width)], page: Math.round(page.left),
                   box: [Math.round(box.left), Math.round(box.width)], window: w.innerWidth,
                   start: Services.prefs.getBoolPref("sidebar.position_start") };"""), timeout=10)
        check("with vertical tabs on, the tabs are on the left and Ask AI on the right",
              bool(sides) and sides["start"] and sides["tabs"][0] == 0 and sides["tabs"][1] > 100
              and sides["page"] >= sides["tabs"][1] - 1 and sides["box"][0] > sides["window"] / 2
              and sides["box"][0] + sides["box"][1] >= sides["window"] - 1, str(sides))
        edge = in_main(m, """const r = w.document.getElementById("sidebar-splitter").getBoundingClientRect();
          return [Math.round(r.left + r.width / 2), Math.round(r.top + r.height / 2),
                  w.document.getElementById("sidebar-box").getBoundingClientRect().width];""")
        x, y, before = edge
        m.use("chrome")
        drag = [{"type": "pointerMove", "x": x, "y": y, "origin": "viewport", "duration": 0}, {"type": "pointerDown", "button": 0}]
        drag += [{"type": "pointerMove", "x": x - 10 * i, "y": y, "origin": "viewport", "duration": 20} for i in range(1, 9)]
        drag += [{"type": "pointerUp", "button": 0}]
        m.cmd("WebDriver:PerformActions", {"actions": [{"type": "pointer", "id": "mouse",
                                                        "parameters": {"pointerType": "mouse"}, "actions": drag}]})
        m.cmd("WebDriver:ReleaseActions", {})
        wider = m.wait(lambda: (lambda v: v if v > before + 40 else None)(
            in_main(m, 'return w.document.getElementById("sidebar-box").getBoundingClientRect().width;')), timeout=5)
        check("dragging the AI sidebar's edge to the left makes it wider", bool(wider), f"{round(before)} -> {wider}")
        chrome_click(m, "#libreduck-ask-button")
        # The sidebar button at the far left collapses vertical tabs to icons and back, like Chrome.
        on_side = in_main(m, collapse_button)
        check("the collapse button is at the far left with vertical tabs, hidden with tabs on top",
              on_top == ["sidebar-button", 0] and on_side[0] == "sidebar-button" and on_side[1] >= 30,
              f"tabs on top: {on_top}, vertical tabs: {on_side}")
        strip = """const tabs = w.gBrowser.tabs.map(t => Math.round(t.getBoundingClientRect().width));
          return { expanded: w.SidebarController.sidebarMain.expanded, tabs,
                   width: Math.round(w.document.getElementById("sidebar-container").getBoundingClientRect().width) };"""
        def collapsed_to_icons():
            st = in_main(m, strip)
            return st if not st["expanded"] and st["width"] < 70 and all(0 < t < 70 for t in st["tabs"]) else None
        chrome_click(m, "#sidebar-button")
        check("it collapses vertical tabs to a strip of icons", bool(m.wait(collapsed_to_icons, timeout=10)), str(in_main(m, strip)))
        chrome_click(m, "#sidebar-button")
        opened = m.wait(lambda: (lambda st: st if st["expanded"] and st["width"] > 150 else None)(in_main(m, strip)), timeout=10)
        check("and expands them again", bool(opened), str(in_main(m, strip)))
        # Left on and collapsed: reinstall_check sees whether that survives a restart.
        chrome_click(m, "#sidebar-button")
        m.wait(collapsed_to_icons, timeout=10)
        in_main(m, f"""for (const x of Services.wm.getEnumerator("navigator:browser"))
            if (x.gBrowser.selectedBrowser.currentURI.spec.endsWith("{HELPER}")) x.close();
          w.SidebarController.hide(); return true;""")
        m.use("content")
        m.cmd("WebDriver:SwitchToWindow", {"handle": MAIN["handle"], "focus": True})
    finally:
        if m:
            m.quit()
        try:
            browser.wait(timeout=15)
        except subprocess.TimeoutExpired:
            browser.kill()
        server.shutdown()

    try:
        reinstall_check(home, env, port, args.strict)
    finally:
        if not args.keep:
            shutil.rmtree(home, ignore_errors=True)
        else:
            print(f"Kept {home}")

    failed = [name for name, ok in results if not ok]
    print(f"\n{len(results) - len(failed)} passed, {len(failed)} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
