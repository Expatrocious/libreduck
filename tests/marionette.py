"""A tiny Marionette client (the remote-control protocol built into Firefox and LibreWolf).
Just enough for the LibreDuck tests: sessions, chrome/content scripts, tabs, clicks, screenshots."""
import json
import socket
import time

ELEMENT = "element-6066-11e4-a52e-4f735466cecf"


class MarionetteError(RuntimeError):
    pass


class Marionette:
    def __init__(self, port, wait=60):
        deadline = time.time() + wait
        while True:
            try:
                self.sock = socket.create_connection(("127.0.0.1", port), timeout=300)
                break
            except OSError:
                if time.time() > deadline:
                    raise MarionetteError(f"nothing answered on port {port}")
                time.sleep(0.5)
        self.next_id = 0
        self._read()  # greeting
        self.context = None

    def _read(self):
        buf = b""
        while b":" not in buf:
            chunk = self.sock.recv(1)
            if not chunk:
                raise MarionetteError("connection closed")
            buf += chunk
        size, rest = buf.split(b":", 1)
        size = int(size)
        while len(rest) < size:
            chunk = self.sock.recv(size - len(rest))
            if not chunk:
                raise MarionetteError("connection closed")
            rest += chunk
        return json.loads(rest)

    def cmd(self, name, params=None):
        self.next_id += 1
        data = json.dumps([0, self.next_id, name, params or {}]).encode()
        self.sock.sendall(str(len(data)).encode() + b":" + data)
        reply = self._read()
        if reply[2]:
            raise MarionetteError(f"{name}: {reply[2].get('error')}: {reply[2].get('message')}")
        return reply[3]

    def start(self):
        return self.cmd("WebDriver:NewSession", {"capabilities": {"alwaysMatch": {"pageLoadStrategy": "none"}}})

    def use(self, context):
        if self.context != context:
            self.cmd("Marionette:SetContext", {"value": context})
            self.context = context

    def chrome(self, script, *args, timeout=60):
        """Run a script in the browser's own (chrome) context. A returned promise is awaited."""
        self.use("chrome")
        try:
            return self.cmd("WebDriver:ExecuteScript", {"script": script, "args": list(args),
                                                         "scriptTimeout": timeout * 1000}).get("value")
        except MarionetteError as e:
            if "no such window" not in str(e):
                raise
            self.resync()
            self.use("chrome")
            return self.cmd("WebDriver:ExecuteScript", {"script": script, "args": list(args),
                                                         "scriptTimeout": timeout * 1000}).get("value")

    def content(self, script, *args, timeout=60):
        """Run a script in the current tab's page."""
        self.use("content")
        return self.cmd("WebDriver:ExecuteScript", {"script": script, "args": list(args),
                                                     "scriptTimeout": timeout * 1000}).get("value")

    def resync(self):
        handles = self.cmd("WebDriver:GetWindowHandles")
        if handles:
            self.cmd("WebDriver:SwitchToWindow", {"handle": handles[0], "focus": True})
        return handles

    def new_tab(self, url):
        self.use("content")
        handle = self.cmd("WebDriver:NewWindow", {"type": "tab", "focus": True})["handle"]
        self.cmd("WebDriver:SwitchToWindow", {"handle": handle, "focus": True})
        self.cmd("WebDriver:Navigate", {"url": url})
        return handle

    def go(self, url):
        self.use("content")
        self.cmd("WebDriver:Navigate", {"url": url})

    def click(self, css):
        self.use("content")
        found = self.cmd("WebDriver:FindElement", {"using": "css selector", "value": css})["value"]
        self.cmd("WebDriver:ElementClick", {"id": found[ELEMENT]})

    def type(self, css, text):
        self.use("content")
        found = self.cmd("WebDriver:FindElement", {"using": "css selector", "value": css})["value"]
        self.cmd("WebDriver:ElementSendKeys", {"id": found[ELEMENT], "text": text})

    def screenshot(self):
        self.use("content")
        return self.cmd("WebDriver:TakeScreenshot", {"full": False, "hash": False})["value"]

    def window_size(self, width, height):
        self.use("content")
        self.cmd("WebDriver:SetWindowRect", {"width": width, "height": height})

    def wait(self, check, timeout=30, every=0.25):
        deadline = time.time() + timeout
        while True:
            value = check()
            if value:
                return value
            if time.time() > deadline:
                return value
            time.sleep(every)

    def quit(self):
        try:
            self.cmd("Marionette:Quit", {"flags": ["eForceQuit"]})
        except Exception:
            pass
