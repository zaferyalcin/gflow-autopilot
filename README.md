# gflow-autopilot

Batch-generate **Google Flow** images and video clips from a JSONL file, without screenshots or manual clicking.
Built as an agent skill (Claude Code, Antigravity, any agent that reads `SKILL.md`), but it is a plain CLI too.
Unofficial: not affiliated with or endorsed by Google. "Google Flow" is a trademark of Google LLC.

- Pick the model, aspect ratio, resolution and outputs per run (`--model "Nano Banana 3"`, `--model Omni`, `--aspect 9:16`, ...)
- References and start frames from local files: uploaded to the Flow project automatically when missing
- Waits for results, names each tile after its job id, downloads the free option, files `<out>/<id>.jpg|.mp4`
- Works with Chrome, Edge, Brave, Opera, Vivaldi, Chromium (attached over CDP) and Firefox / WebKit (Playwright builds)
- Safety: refuses 4K/8K/credit downloads, per-clip credit cap, setting guard, never deletes files

It drives the normal Flow web app with your own signed-in account, so it uses your plan's Flow credits and limits;
there is no API key and no extra billing.

## Why: measured cost of driving Flow by screenshots

Before this tool, an AI agent drove Flow in a browser: screenshot, click, type, screenshot, download, file.
`tools/measure_usage.py` sums the token usage recorded in Claude Code session logs. Measured on a real
production run (18 sessions, Oct–Nov 2026, about 8 video episodes of ~140 images + ~25 clips each):

| | Browser + screenshots (before) | This script (after) |
|---|---|---|
| Agent turns spent on browser steps | 5,411 (≈ 680 per episode) | ≈ 10 per episode |
| Screenshots read by the model | 3,366 | 0 |
| Cache-read input tokens | 2.40 B | ≈ 4 M per episode at the same context size |
| Cache-write input tokens | 24.5 M | negligible |
| Output tokens | 3.0 M | ≈ 5 k per episode |
| Cost at Claude Opus 5.5 API prices* | **≈ $660 (≈ $80 per episode)** | **≈ $1 per episode** |
| Per month at 12 episodes | ≈ $1,000 | ≈ $12 |

\* $0.20 / M cache read, $5 / M cache write, $20 / M output. On a Claude subscription the same ratio applies to
usage limits instead of dollars. "After" assumes the same large session context (≈ 440 k tokens per turn) as the
measured runs; run from a small sub-agent it is a few cents. Some of the "before" browser steps were other web work
done in the same sessions, so the per-episode Flow figure is an upper estimate.

The main cost was not the screenshots themselves but re-reading the whole conversation on every browser step.
One command per batch removes ~99 % of those steps. Wall-clock time also drops: an image goes from prompt to
saved file in about 30 seconds without supervision.

Measure your own sessions:
```bash
python tools/measure_usage.py --out usage_report.json [--since 2026-11-01]
```

## Quick start
```bash
pip install -r requirements.txt
python scripts/gflow_autopilot.py browser --browser chrome     # sign in to Google once in the window that opens
python scripts/gflow_autopilot.py new-project --title "My batch"  # prints the project URL
python scripts/gflow_autopilot.py images examples/images.jsonl --project <URL> --out out/images
python scripts/gflow_autopilot.py clips  examples/clips.jsonl  --project <URL> --out out/clips --model Omni --max-credits 30
```
Output ends with a one-line summary:
```
SUMMARY {"submitted": 1, "done": 1, "failed": 0, "credits": 12, "failed_ids": []}
```

## How it works
1. `browser` starts a regular browser window with a dedicated profile and remote debugging on `127.0.0.1:9333`
   (no automation flags, so Google sign-in works). Firefox/WebKit run as a Playwright persistent profile instead.
2. Each command attaches with Playwright, finds (or opens) the Flow project tab and injects `scripts/flow_page.js`,
   a small set of DOM helpers (`window.FA`) that find controls by their accessible labels.
3. Settings are applied through Flow's own settings panel and verified; the run stops if a value is not found.
4. Per job: clear the composer, add refs / start frame (upload via the file chooser if needed), type the prompt,
   press Enter (a real key press), wait 8 s. Batches of 4 images / 5 clips are collected together.
5. Finished tiles are renamed to the job id, downloaded with Playwright's download API and saved to `--out`.

See [SKILL.md](SKILL.md) for every option, the jobs format and how to repair a selector when Flow's UI changes.

## Requirements
- Python 3.9+ and `playwright` (`pip install -r requirements.txt`)
- A Google account with Flow access
- A Chromium-family browser, or `playwright install firefox` / `webkit`

## Notes
- Flow has no public API for this; the skill automates the web UI you already use. Keep batches reasonable and the
  submit gap at 8 s or more, or Flow may pause for "unusual activity".
- Selectors are text/aria-label based and English-UI based. If Flow changes, run `probe` and update `flow_page.js`.
