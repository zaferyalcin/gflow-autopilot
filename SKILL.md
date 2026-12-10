---
name: gflow-autopilot
description: Google Flow automation - bulk-generate Nano Banana images and Omni Flash / Veo clips from a JSONL prompt list with Playwright (no screenshots), choosing model, aspect, resolution and outputs; uploads refs and start frames, downloads free versions. Use for any Google Flow image/clip batch instead of driving Flow in a browser.
---

# gflow-autopilot

One command runs a whole Google Flow batch: set the composer (mode, model, aspect, resolution, outputs), add
references or a start frame (uploading local files when needed), submit, wait, name the tiles after the job ids,
download the free option and file the results as `<out>/<id>.jpg|.mp4`.
The agent runs the command and reads the final `SUMMARY` line. **Never take screenshots of Flow for this work.**

Scripts: `scripts/gflow_autopilot.py` (CLI), `scripts/flow_page.js` (page helpers), `scripts/browsers.py` (browsers).

## Setup (once per computer)
1. `pip install -r requirements.txt` (Python 3.9+). Chromium-family browsers need nothing else.
2. `python scripts/gflow_autopilot.py setup [--browser edge] [--title "Project name"]`: opens the browser with its own
   profile (no extensions, no sync), **waits until the user has signed in to Google once**, optionally creates a
   project, and remembers browser + project. Later commands restart the browser by themselves if it was closed.
   Browsers: chrome, edge, brave, opera, vivaldi, chromium, firefox, webkit, or a path (`browser --list`).
   `gflow` / `gflow.cmd` in the skill folder are short launchers for the same script.

## Jobs files (JSONL, one job per line; relative paths are relative to the jobs file)
- Images: `{"id": "s001a", "prompt": "...", "refs": ["ref/styleref.jpg", "images/rloc_building.jpg"]}`
- Clips: `{"id": "s001a", "prompt": "...", "seconds": 8, "start_frame": "images/s001a.jpg"}`
A ref / start frame is picked from the project's assets by file stem (`styleref`); a missing one is uploaded first.

## Commands
```
python scripts/gflow_autopilot.py images JOBS [--project URL] [--out DIR] [options]
python scripts/gflow_autopilot.py clips  JOBS [--project URL] [--out DIR] [options] [--seconds 8] [--max-credits 60]
python scripts/gflow_autopilot.py new-project --title "EP10"     # creates + remembers the project
python scripts/gflow_autopilot.py probe                           # text overview of the page, costs nothing
python scripts/gflow_autopilot.py download --names a,b --kind image|clip --out DIR
```
- `--project` defaults to the last project used; `--out` defaults to `<jobs folder>/images` or `/clips`.
- Jobs whose output file already exists are skipped (safe to re-run after an interruption). `--ids a,b` or `--redo`
  regenerates; the old file moves to `<out>/rejected/`.
- Output is quiet: submitted / saved / FAILED / SKIP lines and the final `SUMMARY`. `-v` adds progress lines.
Options (labels as Flow shows them; omitted = keep Flow's current setting):

| option | images | clips |
|---|---|---|
| `--model` | `Nano Banana 3` (default), `Nano Banana 2.1`, ... | `Omni` (default = Omni 1.2 Flash), `Veo 3.1 - Lite` |
| `--aspect` | `16:9`, `9:16`, `1:1`, `4:3`, `21:9`, ... | `16:9`, `9:16` |
| `--res` | `1k`, `2k` | `360p`, `720p` |
| `--count` | outputs per prompt, default **1** (files `<id>`, `<id>_2`, ...) | same; each extra output costs credits |
| `--thinking` | `Low`, `Medium`, `High` | - |
| `--download` | default `Original` (free original size) | default `1080p` (free) |
| other | `--ids a,b`, `--batch 4`, `--gap 8`, `--timeout 600`, `--no-guard` | `--batch 5`, `--timeout 900` |

Defaults can also come from env: `FLOW_IMAGE_MODEL`, `FLOW_CLIP_MODEL`, `FLOW_IMAGE_DL`, `FLOW_CLIP_DL`, `FLOW_CDP_PORT`.

## Rules built in
- Stops before submitting when a setting cannot be applied (wrong model label etc.), unless `--no-guard`.
- Download menu: 4K / 8K / anything mentioning credits is always refused.
- Clips: the credit cost Flow shows is checked per clip; above `--max-credits` the clip is skipped.
- 8 s gap between submits (Flow blocks fast bursts). Submits exactly the jobs given; no automatic retries.
- Policy refusals / failed tiles are logged as FAILED and skipped.
- Never deletes anything (Flow or disk). An existing `<id>` file is moved to `<out>/rejected/<id>_<HHMMSS>.<ext>`.
- Log: `<out>/gflow_autopilot.log`. Last line: `SUMMARY {"submitted","done","failed","credits","failed_ids"}`.

## Reporting back
Return submitted / done / failed counts, failed ids with the reason from the log, credits used. No raw logs.

## When it breaks
Flow's UI changes now and then. Run `probe`, then `python scripts/dev_eval.py <url part> "<JS>"` to inspect the
page as text (helpers are available as `window.FA`). Labels used: `Settings trigger`, `Add ingredients to the prompt
box`, `Start`, `Swap first and last frames`, `Clear prompt`, `Select model family`, `Aspect ratio: ...`, radios
`Image/Video/Frames/Ingredients/x1..x4`, menu items `Rename` / `Download`. Fix the label in `flow_page.js` and test
with one image (images cost no credits).
