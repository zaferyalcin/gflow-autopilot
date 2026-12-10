"""gflow-autopilot: drive Google Flow (images + clips) from a jobs file, without screenshots.

Connects with Playwright (CDP) to a Chrome/Edge window started by `browser` with its own profile,
injects flow_page.js into the Flow project page and runs batches: submit -> wait -> rename -> download.

Commands
  browser                         start Edge/Chrome with the flow profile + remote debugging (sign in once)
  probe    --project URL          text overview of the page (composer, buttons, newest tiles); no credits
  images   JOBS --project URL     image jobs  {"id","prompt","refs":[file or asset name,...]}
  clips    JOBS --project URL     clip jobs   {"id","prompt","seconds","start_frame": file or asset name}
  download --project URL --names a,b --kind image|clip --out DIR   re-download named tiles (free options only)

Output: one line per event + a final `SUMMARY {json}` line. Full log: <out>/gflow_autopilot.log
Files: <out>/<id>.jpg|.mp4 ; an existing file is moved to <out>/rejected/<id>_<time>.<ext> first. Nothing is deleted.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import browsers

HERE = Path(__file__).resolve().parent
PAGE_JS = (HERE / "flow_page.js").read_text(encoding="utf-8")
FLOW_HOME = "https://flow.google.com"
IMAGE_MODEL = os.environ.get("FLOW_IMAGE_MODEL", "Nano Banana 3")
CLIP_MODEL = os.environ.get("FLOW_CLIP_MODEL", "Omni")
IMAGE_DL = os.environ.get("FLOW_IMAGE_DL", "Original")  # Download submenu option: free original size
CLIP_DL = os.environ.get("FLOW_CLIP_DL", "1080p")     # free option label in the Download submenu

LOG = None


VERBOSE = False


def log(msg, quiet=False):
    """Print a line (unless quiet) and always append it to the log file."""
    line = time.strftime("%H:%M:%S ") + msg
    if not quiet:
        print(line, flush=True)
    if LOG:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(line + "\n")


# ---------------- browser ----------------
def cmd_browser(a):
    if a.list:
        log("installed chromium-family browsers: " + (", ".join(browsers.installed()) or "none") + "; also: firefox, webkit (playwright install <name>)")
        return
    log(browsers.start(a.browser, a.project or FLOW_HOME, a.port or browsers.DEFAULT_PORT))
    log("First time only: sign in to Google in that window. Keep it open while jobs run.")


def open_project(ctx, project):
    key = project.rstrip("/").split("/")[-1] if project else None
    page = next((p for p in ctx.pages if key and key in p.url), None)
    if page is None:
        page = ctx.new_page()
        page.goto(project or FLOW_HOME, wait_until="domcontentloaded")
    try:
        page.bring_to_front()
    except Exception:
        pass
    for _ in range(60):
        if "accounts.google.com" in page.url:
            sys.exit("Not signed in: sign in to Google in the flow browser window, then run again.")
        if page.evaluate("!!document.querySelector('.ProseMirror, [contenteditable=true]')"):
            break
        time.sleep(1)
    else:
        sys.exit(f"Flow composer not found on {page.url}. Open a Flow project URL (--project).")
    inject(page)
    return page


def resolve_project(a):
    """--project, else the last project used (saved in the state file)."""
    if getattr(a, "project", None):
        browsers.save_state({"project": a.project})
        return a.project
    last = browsers.load_state().get("project")
    if not last:
        sys.exit("No Flow project yet: pass --project <url> once, or run `new-project`.")
    a.project = last
    return last


def attach(pw, a):
    """Connect to (or launch) the selected browser and return the Flow project page with helpers injected."""
    resolve_project(a)
    ctx = browsers.Session(pw, a.browser, a.port).__enter__()  # closed when the Playwright driver stops
    return open_project(ctx, a.project)


def inject(page):
    r = page.evaluate(PAGE_JS)
    if r != "FA ok":
        sys.exit(f"helper injection failed: {r}")


def ev(page, expr, arg=None):
    if not page.evaluate("!!window.FA"):
        inject(page)
    return page.evaluate(expr, arg) if arg is not None else page.evaluate(expr)


# ---------------- helpers ----------------
def load_jobs(path, ids):
    base = Path(path).resolve().parent
    rows = [json.loads(l) for l in Path(path).read_text(encoding="utf-8-sig").splitlines() if l.strip()]
    if ids:
        want = [i for i in ids.split(",") if i]
        by = {r["id"]: r for r in rows}
        missing = [i for i in want if i not in by]
        if missing:
            sys.exit(f"ids not in {path}: {missing}")
        rows = [by[i] for i in want]
    return base, rows


def todo(jobs, out, ext, a):
    """Skip jobs whose output file already exists (resume / no double credits), unless --redo or --ids."""
    if a.redo or a.ids:
        return jobs
    keep = [j for j in jobs if not (out / f"{j['id']}{ext}").exists()]
    if len(keep) < len(jobs):
        log(f"skipping {len(jobs) - len(keep)} job(s) already in {out.name}/ (use --redo or --ids to regenerate)")
    return keep


def asset_name(ref):
    return Path(ref).stem if any(ch in ref for ch in "/\\.") else ref


def apply_settings(page, a, kind, extra=None):
    """Set Flow's composer settings from the CLI (mode, model, aspect, resolution, outputs, thinking) and verify."""
    model = a.model or (IMAGE_MODEL if kind == "image" else CLIP_MODEL)
    opts = {"mode": "Image" if kind == "image" else "Video", "model": model, "aspect": a.aspect,
            "res": a.res, "count": a.count, "thinking": getattr(a, "thinking", None)}
    opts.update(extra or {})
    opts = {k: v for k, v in opts.items() if v}
    r = ev(page, "o => FA.apply(o)", opts)
    bad = [x for x in r["steps"] if not str(x).startswith("ok")]
    log(f"settings: {opts} -> {r['state']}")
    if bad:
        msg = f"settings failed: {bad}"
        if a.no_guard:
            log("WARN " + msg)
        else:
            sys.exit(msg + "  -> check the labels with `probe` (or pass --no-guard).")
    return r["state"]


def upload_into_picker(page, file_path):
    sel = ev(page, "FA.uploadButtonSelector()")
    if not sel:
        return "NOUPLOADBTN"
    with page.expect_file_chooser(timeout=10000) as fc:
        page.click(sel)
    fc.value.set_files(str(file_path))
    return "uploaded"


def pick_asset(page, which, ref, base):
    """Add a reference (which='ref') or set the start frame (which='start') by asset name; upload the file if missing."""
    name = asset_name(ref)
    r = ev(page, "w => FA.openPicker(w)", which)
    if r != "open":
        return r
    r = ev(page, "n => FA.searchPicker(n)", name)
    if r == "NOTFOUND":
        fp = (base / ref) if not Path(ref).is_absolute() else Path(ref)
        if not fp.exists():
            ev(page, "FA.closePicker()")
            return f"NOTFOUND {name} (and no file {fp})"
        u = upload_into_picker(page, fp)
        if u != "uploaded":
            ev(page, "FA.closePicker()")
            return f"UPLOADFAIL {name}: {u}"
        log(f"  uploaded {fp.name}")
        for _ in range(60):  # wait for the new asset to be searchable
            time.sleep(2)
            if ev(page, "FA.pickerInput()?1:0") == 0:
                ev(page, "w => FA.openPicker(w)", which)
            if ev(page, "n => FA.searchPicker(n)", name) == "found":
                break
        else:
            ev(page, "FA.closePicker()")
            return f"UPLOADED but not found as asset: {name}"
    return ev(page, "n => FA.choose(n)", name)


def submit(page):
    ev(page, "FA.focusEditor()")
    page.keyboard.press("Enter")


def save_target(out, ident, ext):
    out.mkdir(parents=True, exist_ok=True)
    dst = out / f"{ident}{ext}"
    if dst.exists():
        rej = out / "rejected"
        rej.mkdir(exist_ok=True)
        shutil.move(str(dst), str(rej / f"{ident}_{time.strftime('%H%M%S')}{ext}"))
    return dst


def download(page, js_click, arg, out, ident, ext):
    """Run a JS click that starts a download; save it as out/ident.ext. Falls back to the Downloads folder."""
    t0 = time.time()
    try:
        with page.expect_download(timeout=180000) as dl:
            r = ev(page, js_click, arg)
            if r != "clicked":
                raise RuntimeError(r)
        dst = save_target(out, ident, ext)
        dl.value.save_as(str(dst))
        return f"saved {dst.name}"
    except RuntimeError as e:
        return f"DLFAIL {ident}: {e}"
    except Exception as e:  # timeout: look in the normal Downloads folder
        dl_dir = Path.home() / "Downloads"
        for _ in range(30):
            news = [f for f in dl_dir.glob("*") if f.stat().st_mtime > t0 and f.suffix.lower() in (".jpg", ".jpeg", ".png", ".mp4")]
            if news and not list(dl_dir.glob("*.crdownload")):
                src = max(news, key=lambda f: f.stat().st_mtime)
                dst = save_target(out, ident, ext if src.suffix.lower() != ".png" else ".png")
                shutil.move(str(src), str(dst))
                return f"saved {dst.name} (from Downloads)"
            time.sleep(2)
        return f"DLFAIL {ident}: {e.__class__.__name__}"


def wait_batch(page, n, kind, timeout):
    """Wait until the n newest unseen tiles are finished. Returns list of tile states (index 0 = newest)."""
    t_end = time.time() + timeout
    last = None
    while time.time() < t_end:
        ts = ev(page, "n => FA.fresh(n)", n)
        if len(ts) >= n:
            done = [t["failed"] or (t["pct"] == "" and t["img"] and (kind == "image" or t["video"])) for t in ts]
            if all(done):
                return ts
            state = " ".join("F" if t["failed"] else (t["pct"] + "%" if t["pct"] else ("ok" if d else "..")) for t, d in zip(ts, done))
        else:
            state = f"{len(ts)}/{n} tiles"
        if state != last:
            log(f"  waiting: {state}", quiet=not VERBOSE)
            last = state
        time.sleep(5)
    return ev(page, "n => FA.fresh(n)", n)


def finish_batch(page, ids, kind, out, ext, dl_opt, timeout, stats, per=1):
    """Wait for the batch, name tiles <id> (or <id>, <id>_2.. when per>1), download each, file it."""
    n = len(ids) * per
    ts = wait_batch(page, n, kind, timeout)
    if len(ts) != n:
        log(f"MISMATCH: {len(ts)} new tiles for {n} expected -> not renaming/downloading (outputs-per-prompt must match --count)")
        stats["failed"] += ids
        return
    ev(page, "n => FA.tagFresh(n)", n)
    names = []
    for k, ident in enumerate(reversed(ids)):  # newest tiles = last submitted job
        for m in range(per):
            i = k * per + m
            name = ident if per == 1 else (ident if m == per - 1 else f"{ident}_{per - m}")
            t = ts[i]
            ok = (not t["failed"]) and t["img"] and t["pct"] == "" and (kind == "image" or t["video"])
            if not ok:
                log(f"FAILED {name} (policy refusal or generation error)")
                if ident not in stats["failed"]:
                    stats["failed"].append(ident)
                continue
            r = ev(page, "a => FA.renameSlot(a[0], a[1])", [i, name])
            if r != "renamed":
                log(f"  rename {name}: {r}")
            names.append(name)
    for name in reversed(names):
        r = download(page, "a => FA.downloadByName(a[0], a[1])", [name, dl_opt], out, name, ext)
        log(f"  {r}")
        (stats["done"] if r.startswith("saved") else stats["failed"]).append(name)
        time.sleep(2 if kind == "image" else 6)
    ev(page, "FA.markSeen()")


# ---------------- commands ----------------
def cmd_probe(a):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        page = attach(pw, a)
        print(json.dumps(ev(page, "FA.probe()"), ensure_ascii=False, indent=1))


def cmd_images(a):
    from playwright.sync_api import sync_playwright
    resolve_project(a)
    base, jobs = load_jobs(a.jobs, a.ids)
    out = Path(a.out).resolve()
    stats = {"submitted": [], "done": [], "failed": []}
    jobs = todo(jobs, out, ".jpg", a)
    if not jobs:
        return summary(stats)
    with sync_playwright() as pw:
        page = attach(pw, a)
        apply_settings(page, a, "image")
        for k in range(0, len(jobs), a.batch):
            chunk = jobs[k:k + a.batch]
            ev(page, "FA.markSeen()")
            sent = []
            for j in chunk:
                ev(page, "FA.clear()")
                bad = None
                for ref in j.get("refs", []):
                    r = pick_asset(page, "ref", ref, base)
                    if not str(r).startswith("added"):
                        bad = r
                        break
                if bad:
                    log(f"SKIP {j['id']}: {bad}")
                    stats["failed"].append(j["id"])
                    ev(page, "FA.closePicker()")
                    continue
                ev(page, "t => FA.type(t)", j["prompt"])
                time.sleep(0.4)
                submit(page)
                sent.append(j["id"])
                stats["submitted"].append(j["id"])
                log(f"submitted {j['id']} ({len(stats['submitted'])}/{len(jobs)})")
                time.sleep(a.gap)
            if sent:
                finish_batch(page, sent, "image", out, ".jpg", a.dl or IMAGE_DL, a.timeout, stats, a.count)
    summary(stats)


def cmd_clips(a):
    from playwright.sync_api import sync_playwright
    resolve_project(a)
    base, jobs = load_jobs(a.jobs, a.ids)
    out = Path(a.out).resolve()
    stats = {"submitted": [], "done": [], "failed": [], "credits": 0}
    jobs = todo(jobs, out, ".mp4", a)
    if not jobs:
        return summary(stats)
    with sync_playwright() as pw:
        page = attach(pw, a)
        has_frames = any(j.get("start_frame") or j.get("start") for j in jobs)
        apply_settings(page, a, "clip", {"input": "Frames" if has_frames else None})
        for k in range(0, len(jobs), a.batch):
            chunk = jobs[k:k + a.batch]
            ev(page, "FA.markSeen()")
            sent = []
            for j in chunk:
                ev(page, "FA.clear()")
                start = j.get("start_frame") or j.get("start")
                if start:
                    r = pick_asset(page, "start", start, base)
                    filled = False
                    for _ in range(20):
                        filled = ev(page, "FA.startFilled()")
                        if filled or not str(r).startswith("added"):
                            break
                        time.sleep(0.5)
                    if not filled:
                        log(f"SKIP {j['id']}: start frame {r}")
                        stats["failed"].append(j["id"])
                        ev(page, "FA.closePicker()")
                        continue
                secs = int(j.get("seconds", a.seconds))
                r = ev(page, "o => FA.apply(o)", {"seconds": secs})
                d = r["state"]
                if not str(r["steps"][0]).startswith("ok"):
                    log(f"SKIP {j['id']}: length {r['steps']}")
                    stats["failed"].append(j["id"])
                    continue
                if (d.get("cost") or 0) > a.max_credits:
                    log(f"SKIP {j['id']}: costs {d['cost']} credits > --max-credits {a.max_credits}")
                    stats["failed"].append(j["id"])
                    continue
                ev(page, "t => FA.type(t)", j["prompt"])
                time.sleep(0.4)
                submit(page)
                sent.append(j["id"])
                stats["submitted"].append(j["id"])
                stats["credits"] += d.get("cost") or 0
                log(f"submitted {j['id']} {secs}s cost {d.get('cost')} ({len(stats['submitted'])}/{len(jobs)})")
                time.sleep(a.gap)
            if sent:
                finish_batch(page, sent, "clip", out, ".mp4", a.dl or CLIP_DL, a.timeout, stats, a.count)
    summary(stats)


def cmd_setup(a):
    """One-time setup: start the browser, wait for the Google sign-in, create/remember a project."""
    from playwright.sync_api import sync_playwright
    log(browsers.start(a.browser, FLOW_HOME, a.port or browsers.DEFAULT_PORT) if (a.browser or "") not in browsers.PLAYWRIGHT_ONLY else "")
    with sync_playwright() as pw:
        ctx = browsers.Session(pw, a.browser, a.port).__enter__()
        page = next((p for p in ctx.pages if "flow.google" in p.url), None) or ctx.new_page()
        if "flow.google" not in page.url:
            page.goto(FLOW_HOME, wait_until="domcontentloaded")
        log("Waiting for the Google sign-in in the browser window (up to 10 min)...")
        for _ in range(300):
            try:
                if page.locator("button", has_text="New project").count() or "/project/" in page.url:
                    break
            except Exception:
                pass
            time.sleep(2)
        else:
            sys.exit("Not signed in after 10 minutes. Sign in to Google in that window and run setup again.")
        log("Signed in to Flow.")
    if a.title:
        cmd_new_project(a)
    st = browsers.load_state()
    log(f"READY browser={st.get('browser')} project={st.get('project') or '(none yet: run new-project)'}")


def cmd_new_project(a):
    """Create a new Flow project and print its URL (optionally titled)."""
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        ctx = browsers.Session(pw, a.browser, a.port).__enter__()
        page = ctx.new_page()
        page.goto(FLOW_HOME, wait_until="domcontentloaded")
        btn = page.locator("button", has_text="New project").first
        btn.wait_for(timeout=30000)
        btn.click()
        page.wait_for_url("**/project/**", timeout=60000)
        url = page.url.split("?")[0]
        if a.title:
            try:
                page.wait_for_selector(".ProseMirror", timeout=30000)
                inject(page)
                inp = page.locator('input[aria-label="Editable text"]').first
                inp.click()
                inp.fill(a.title)
                inp.press("Enter")
                r = "titled"
                log(f"title: {r}")
            except Exception as e:
                log(f"title not set ({e.__class__.__name__}); rename it in Flow if needed")
        browsers.save_state({"project": url})
        log(f"PROJECT {url}  (saved as the default project)")


def cmd_download(a):
    from playwright.sync_api import sync_playwright
    out = Path(a.out).resolve()
    ext, opt = (".jpg", a.dl or IMAGE_DL) if a.kind == "image" else (".mp4", a.dl or CLIP_DL)
    stats = {"done": [], "failed": []}
    with sync_playwright() as pw:
        page = attach(pw, a)
        for n in [x for x in a.names.split(",") if x]:
            r = download(page, "a => FA.downloadByName(a[0], a[1])", [n, opt], out, n, ext)
            log(f"  {r}")
            (stats["done"] if r.startswith("saved") else stats["failed"]).append(n)
    summary(stats)


def summary(stats):
    log("SUMMARY " + json.dumps({k: (len(v) if isinstance(v, list) else v) for k, v in stats.items()} | {"failed_ids": stats.get("failed", [])}))


def main():
    global LOG
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    p.add_argument("-v", "--verbose", action="store_true", help="also print progress lines (always in the log)")

    def common(s, project_required=False):
        s.add_argument("--project", required=project_required, help="Flow project URL (default: the last one used)")
        s.add_argument("--browser", help=f"{'|'.join(browsers.ALL)} or a path to a Chromium-based browser exe "
                                          "(default: the one last started with `browser`)")
        s.add_argument("--port", type=int, help=f"remote debugging port (default {browsers.DEFAULT_PORT})")

    b = sub.add_parser("browser", help="start the flow browser (sign in to Google once)")
    common(b, False)
    b.add_argument("--list", action="store_true", help="list installed browsers")
    common(sub.add_parser("probe", help="text overview of the Flow page (no credits)"))
    su = sub.add_parser("setup", help="one-time setup: start the browser, wait for Google sign-in, optional new project")
    common(su)
    su.add_argument("--title", help="also create a Flow project with this title")
    n = sub.add_parser("new-project", help="create a new Flow project and print its URL")
    common(n, False)
    n.add_argument("--title")
    for name, batch, timeout in (("images", 4, 600), ("clips", 5, 900)):
        s = sub.add_parser(name, help=f"generate {name} from a JSONL jobs file")
        s.add_argument("jobs")
        common(s)
        s.add_argument("--out", help=f"folder for <id> files (default: <jobs folder>/{name})")
        s.add_argument("--redo", action="store_true", help="regenerate jobs whose output file already exists")
        s.add_argument("--ids", help="comma list; default = all jobs in the file")
        s.add_argument("--model", help=f"model label as shown in Flow (default {'IMAGE' if name == 'images' else 'CLIP'}_MODEL)")
        s.add_argument("--aspect", help="aspect ratio as shown in Flow, e.g. 16:9, 9:16, 1:1")
        s.add_argument("--res", help="generation resolution as shown in Flow: 1k / 2k (images), 360p / 720p (clips)")
        s.add_argument("--count", type=int, default=1, help="outputs per prompt (default 1; required for id mapping)")
        s.add_argument("--download", dest="dl", help="free download option, e.g. 1K / 2K (images), 720p / 1080p (clips)")
        s.add_argument("--batch", type=int, default=batch, help="jobs in flight before collecting")
        s.add_argument("--gap", type=float, default=8.0, help="seconds between submits (Flow blocks fast bursts)")
        s.add_argument("--timeout", type=int, default=timeout, help="max seconds to wait for a batch")
        s.add_argument("--no-guard", action="store_true", help="do not stop when the model label is not visible")
        if name == "images":
            s.add_argument("--thinking", choices=["Low", "Medium", "High"], help="Nano Banana thinking level")
        else:
            s.add_argument("--seconds", type=int, default=8, help="default clip length when a job has no 'seconds'")
            s.add_argument("--max-credits", type=int, default=60, help="skip a clip that costs more credits than this")
    d = sub.add_parser("download", help="re-download named tiles (free options only)")
    common(d)
    d.add_argument("--names", required=True); d.add_argument("--kind", choices=["image", "clip"], required=True)
    d.add_argument("--out", required=True); d.add_argument("--download", dest="dl")
    a = p.parse_args()
    global VERBOSE
    VERBOSE = a.verbose
    if a.cmd in ("images", "clips") and not a.out:
        a.out = str(Path(a.jobs).resolve().parent / a.cmd)
    if getattr(a, "out", None):
        Path(a.out).mkdir(parents=True, exist_ok=True)
        LOG = str(Path(a.out) / "gflow_autopilot.log")
    {"browser": cmd_browser, "setup": cmd_setup, "probe": cmd_probe, "new-project": cmd_new_project, "images": cmd_images, "clips": cmd_clips, "download": cmd_download}[a.cmd](a)


if __name__ == "__main__":
    main()
