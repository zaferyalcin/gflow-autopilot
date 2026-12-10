---
name: gflow-autopilot
description: Batch-generate Google Flow images and video clips from a JSONL jobs file with Playwright (no screenshots), choosing model, aspect ratio, resolution and outputs per run. Use for any Flow submit/download batch instead of driving Flow by hand in a browser.
---

# gflow-autopilot

One command runs a whole Google Flow batch: set the composer (mode, model, aspect, resolution, outputs), add
references or a start frame (uploading local files when needed), submit, wait, name the tiles after the job ids,
download the free option and file the results as `<out>/<id>.jpg|.mp4`.
The agent runs the command and reads the final `SUMMARY` line. **Never take screenshots of Flow for this work.**

Scripts: `scripts/gflow_autopilot.py` (CLI), `scripts/flow_page.js` (page helpers), `scripts/browsers.py` (browsers).

## Setup (once per computer)
1. `pip install -r requirements.txt` (Python 3.9+). Chromium-family browsers need nothing else.
2. `python scripts/gflow_autopilot.py browser --browser <chrome|edge|brave|opera|vivaldi|chromium|firefox|webkit|path>`
   opens the browser with its own profile (`~/.gflow-autopilot/profile-<browser>`), no extensions, no sync.
   **The user signs in to Google once in that window**; keep it open while jobs run.
   `browser --list` shows installed browsers. Firefox/WebKit use Playwright's builds (`playwright install firefox`)
   and open their own window for each command.
3. `python scripts/gflow_autopilot.py new-project` creates a Flow project and prints its URL (or use an existing one).

## Jobs files (JSONL, one job per line; relative paths are relative to the jobs file)
- Images: `{"id": "s001a", "prompt": "...", "refs": ["ref/styleref.jpg", "images/rloc_building.jpg"]}`
- Clips: `{"id": "s001a", "prompt": "...", "seconds": 8, "start_frame": "images/s001a.jpg"}`
A ref / start frame is picked from the project's assets by file stem (`styleref`); a missing one is uploaded first.

## Commands
```
python scripts/gflow_autopilot.py images JOBS --project URL --out DIR [options]
python scripts/gflow_autopilot.py clips  JOBS --project URL --out DIR [options] [--seconds 8] [--max-credits 60]
python scripts/gflow_autopilot.py probe    --project URL        # text overview of the page, costs nothing
python scripts/gflow_autopilot.py download --project URL --names a,b --kind image|clip --out DIR [--download OPT]
```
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
