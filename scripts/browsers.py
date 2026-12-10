"""Browser discovery and connection for gflow-autopilot.

Chromium family (chrome, edge, brave, opera, vivaldi, chromium, arc...): the browser is started once as a normal
window with its own profile and remote debugging; every command attaches over CDP. Google sign-in works because it
is a regular browser window (no automation flags).

Firefox / WebKit: Playwright's own builds (`playwright install firefox`) run as a persistent profile for the
duration of each command. The profile (and Google sign-in) is kept between runs.
"""
import json
import os
import platform
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

_legacy = Path.home() / ".flow-playwright"  # profile folder of early versions (keeps the Google sign-in)
HOME = Path(os.environ.get("FLOW_HOME_DIR", str(_legacy if _legacy.exists() and not (Path.home() / ".gflow-autopilot").exists()
                                                else Path.home() / ".gflow-autopilot")))
STATE = HOME / "state.json"
DEFAULT_PORT = int(os.environ.get("FLOW_CDP_PORT", "9333"))

_W = platform.system() == "Windows"
_M = platform.system() == "Darwin"
_pf = os.environ.get("ProgramFiles", r"C:\Program Files")
_pf86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
_la = os.environ.get("LOCALAPPDATA", "")

CHROMIUM = {
    "chrome": [rf"{_pf}\Google\Chrome\Application\chrome.exe", rf"{_pf86}\Google\Chrome\Application\chrome.exe",
               rf"{_la}\Google\Chrome\Application\chrome.exe",
               "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "google-chrome", "google-chrome-stable"],
    "edge": [rf"{_pf86}\Microsoft\Edge\Application\msedge.exe", rf"{_pf}\Microsoft\Edge\Application\msedge.exe",
             "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge", "microsoft-edge", "microsoft-edge-stable"],
    "brave": [rf"{_pf}\BraveSoftware\Brave-Browser\Application\brave.exe", rf"{_la}\BraveSoftware\Brave-Browser\Application\brave.exe",
              "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser", "brave-browser", "brave"],
    "opera": [rf"{_la}\Programs\Opera\opera.exe", rf"{_pf}\Opera\opera.exe", "/Applications/Opera.app/Contents/MacOS/Opera", "opera"],
    "vivaldi": [rf"{_la}\Vivaldi\Application\vivaldi.exe", rf"{_pf}\Vivaldi\Application\vivaldi.exe",
                "/Applications/Vivaldi.app/Contents/MacOS/Vivaldi", "vivaldi", "vivaldi-stable"],
    "chromium": [rf"{_la}\Chromium\Application\chrome.exe", "/Applications/Chromium.app/Contents/MacOS/Chromium",
                 "chromium", "chromium-browser"],
}
PLAYWRIGHT_ONLY = {"firefox", "webkit"}
ALL = list(CHROMIUM) + sorted(PLAYWRIGHT_ONLY)


def _resolve(c):
    if not c:
        return None
    if os.path.sep in c or "/" in c:
        return c if Path(c).exists() else None
    return shutil.which(c)


def find_exe(name):
    """Return the executable for a chromium-family browser name, or a path given directly."""
    if name and (os.path.sep in name or "/" in name):
        return name if Path(name).exists() else None
    for c in CHROMIUM.get(name, []):
        p = _resolve(c)
        if p:
            return p
    return None


def installed():
    return [n for n in CHROMIUM if find_exe(n)]


def pick_default():
    for n in ("chrome", "edge", "brave", "vivaldi", "opera", "chromium"):
        if find_exe(n):
            return n
    return "firefox"


def load_state():
    try:
        return json.loads(STATE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_state(st):
    """Merge `st` into the saved state (browser, port, exe, last project)."""
    HOME.mkdir(parents=True, exist_ok=True)
    cur = load_state()
    cur.update(st)
    STATE.write_text(json.dumps(cur, indent=1), encoding="utf-8")


def profile_dir(name):
    return Path(os.environ.get("FLOW_PROFILE", str(HOME / f"profile-{Path(name).stem.lower()}")))


def cdp_alive(port):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/version", timeout=2) as r:
            return json.load(r).get("Browser", "?")
    except Exception:
        return None


def start(name, url, port=DEFAULT_PORT):
    """Start a chromium-family browser with its own profile and remote debugging. Returns a status string."""
    name = name or load_state().get("browser") or pick_default()
    if name in PLAYWRIGHT_ONLY:
        return start_playwright_only(name, url)
    exe = find_exe(name)
    if not exe:
        sys.exit(f"Browser '{name}' not found. Installed: {installed() or 'none'}. Or pass --browser <path to exe>.")
    alive = cdp_alive(port)
    if alive:
        save_state({"browser": name, "port": port, "exe": exe})
        return f"already running on port {port} ({alive})"
    prof = profile_dir(name)
    prof.mkdir(parents=True, exist_ok=True)
    args = [exe, f"--remote-debugging-port={port}", f"--user-data-dir={prof}", "--no-first-run",
            "--no-default-browser-check", "--disable-sync", "--disable-extensions",
            "--disable-features=msImplicitSignin,msEdgeAutoSignIn", url]
    kw = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
    if _W:
        kw["creationflags"] = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    else:
        kw["start_new_session"] = True
    subprocess.Popen(args, **kw)
    for _ in range(30):
        if cdp_alive(port):
            break
        time.sleep(0.5)
    else:
        sys.exit(f"{name} started but remote debugging did not answer on port {port}. Close other windows of that "
                 f"profile or pick another --port.")
    save_state({"browser": name, "port": port, "exe": exe})
    return f"started {Path(exe).name} on port {port}, profile {prof}"


def start_playwright_only(name, url):
    """Open a Playwright Firefox/WebKit window with a persistent profile and wait until the user closes it (sign-in)."""
    from playwright.sync_api import sync_playwright
    prof = profile_dir(name)
    with sync_playwright() as pw:
        ctx = getattr(pw, name).launch_persistent_context(str(prof), headless=False, accept_downloads=True)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto(url)
        print(f"{name} window open (profile {prof}). Sign in to Google, then close the window.", flush=True)
        try:
            page.wait_for_event("close", timeout=0)
        except Exception:
            pass
        try:
            ctx.close()
        except Exception:
            pass
    save_state({"browser": name})
    return f"{name} profile saved"


class Session:
    """Context manager yielding (context, kind). kind = 'cdp' or 'own'."""

    def __init__(self, pw, browser=None, port=None):
        st = load_state()
        self.pw = pw
        self.name = browser or st.get("browser") or pick_default()
        self.port = port or st.get("port") or DEFAULT_PORT
        self.br = self.ctx = None

    def __enter__(self):
        if self.name in PLAYWRIGHT_ONLY:
            self.ctx = getattr(self.pw, self.name).launch_persistent_context(
                str(profile_dir(self.name)), headless=False, accept_downloads=True)
            return self.ctx
        if not cdp_alive(self.port):  # start it on demand (keeps its profile and Google sign-in)
            print(start(self.name, "https://flow.google.com", self.port), flush=True)
        self.br = self.pw.chromium.connect_over_cdp(f"http://127.0.0.1:{self.port}")
        self.ctx = self.br.contexts[0]
        return self.ctx

    def __exit__(self, *exc):
        try:
            if self.name in PLAYWRIGHT_ONLY:
                self.ctx.close()
            # CDP: leave the user's browser running; the connection closes with the Playwright driver
        except Exception:
            pass
