# gflow-autopilot

**Google Flow automation: bulk-generate Nano Banana images and Omni Flash / Veo video clips from a prompt list.
One command, no screenshots, no clicking. Works as an agent skill for Claude Code, Codex CLI, Gemini CLI and Antigravity, or as a standalone CLI.**

gflow-autopilot is an **Agent Skill** (a folder with a `SKILL.md` that AI coding agents such as Claude Code, Codex CLI,
Gemini CLI or Antigravity load on demand) **and** a plain command-line tool. You hand it a JSONL file of prompts; it fills Flow's
composer, submits, waits, names every result after its job id, downloads the free version and saves
`images/<id>.jpg` or `clips/<id>.mp4`.

![Demo: Claude Code is asked for 4 story images; gflow-autopilot types the prompts into Google Flow, generates them with Nano Banana 3 and saves the files](docs/demo.gif)

<sub>36-second demo, sped up. Full quality: [docs/demo.mp4](docs/demo.mp4)</sub>

![Before and after: agent steps, screenshots and cost per episode](docs/before-after.svg)

> Unofficial: not affiliated with or endorsed by Google. "Google Flow" is a trademark of Google LLC.
> It automates the normal Flow web app with your own signed-in account: your plan's Flow credits and limits apply,
> there is no API key and no extra billing.

**Good for:** faceless YouTube channels, AI short films and explainers, storyboards, product shots, social media
batches: anyone who needs dozens or hundreds of consistent Google Flow images or clips (same character, same style,
reference images, start frames) without babysitting a browser tab.

---

## Why it exists: measured, not guessed

The tool was built for a stick-figure "what if, day by day" YouTube channel that publishes 10-40 minute narrated
videos made from Flow stills and clips. Before it existed, an AI agent produced every asset by driving Flow in a
browser: take a screenshot, click, type, take a screenshot, download, file it. Every one of those steps re-sends the
agent's whole conversation, so the cost was the re-reading, not the pictures.

`tools/measure_usage.py` reads the token counts in Claude Code's own session logs. The real numbers for the first
eight episodes (18 sessions, Oct-Nov 2026):

| Episode | Finished video | Files in images/ | Files in clips/ |
|---|---:|---:|---:|
| Zombie apocalypse, year 1 | 26.8 min | 169 | 174 |
| Becoming immortal | 17.4 min | 165 | 143 |
| Zombie apocalypse, year 2 | 30.2 min | 417 | 218 |
| The man in the yellow raincoat | 26.4 min | 198 | 136 |
| Humanity's last spaceship | 11.5 min | 236 | 170 |
| 30 days as a medieval lord | 10.8 min | 186 | 134 |
| Immune in a zombie apocalypse | 39.1 min | 408 | 254 |
| A year of rain | 15.1 min | 187 | 152 |
| **Total** | **177 min** | **1,966** | **1,381** |

| | Browser + screenshots (before) | gflow-autopilot (after) |
|---|---:|---:|
| Agent steps for Flow work | 5,411 (≈ 680 per episode) | ≈ 10 per episode |
| Screenshots read by the model | 3,366 (≈ 420 per episode) | 0 |
| Input tokens re-read from cache | 2.40 billion | ≈ 4 million per episode |
| Output tokens | 3.0 million | ≈ 5 thousand per episode |
| Cost at Claude Opus 5.5 API prices\* | **≈ $660 total, ≈ $83 per episode, ≈ $3.70 per finished minute** | **≈ $1 per episode, ≈ $0.05 per finished minute** |
| At 12 episodes a month | ≈ $1,000 | ≈ $12 |
| Agent attention | supervises every asset | starts a batch, reads one summary line |

\* $0.20 / M cache read, $5 / M cache write, $20 / M output. On a Claude subscription there is no bill, but the same
ratio applies to your usage limits. "After" assumes the same large session context as the measured runs (≈ 440 k
tokens per step); run from a small sub-agent it costs a few cents. A few of the "before" browser steps were other
web work done in the same sessions, so the before figure is an upper estimate for Flow alone.

Speed: an image goes from prompt to saved file in about 30 seconds; a 4-second clip in about 90 seconds, unattended.

Measure your own sessions: `python tools/measure_usage.py --out usage_report.json`

---

## Install

### Option A: let your AI agent install it (recommended)
Paste this into Claude Code, Codex CLI, Gemini CLI, Antigravity or any agent that can run commands:

> Install the gflow-autopilot skill from https://github.com/zaferyalcin/gflow-autopilot : clone it into this
> project's skills folder (`.claude/skills/gflow-autopilot` for Claude Code, `.agents/skills/gflow-autopilot` for
> Codex CLI, Gemini CLI and Antigravity), run `pip install -r requirements.txt`, then run `python scripts/gflow_autopilot.py setup` from that
> folder and wait while I sign in to Google in the browser window it opens. From now on use this skill for every
> Google Flow image or clip batch.

The agent reads `SKILL.md` and from then on uses the tool by itself when you ask for Flow work
("generate the images in image_prompts.jsonl", "make clips s001a-s010a").

### Option B: by hand
```bash
git clone https://github.com/zaferyalcin/gflow-autopilot
cd gflow-autopilot
pip install -r requirements.txt
python scripts/gflow_autopilot.py setup --title "My first batch"   # sign in to Google once in the window that opens
```
**Skill folders:** Claude Code `.claude/skills/` (or `~/.claude/skills/`), Codex CLI and Antigravity `.agents/skills/`
(or `~/.agents/skills/`), Gemini CLI `.gemini/skills/` or `.agents/skills/`. Gemini CLI can also install it directly:
`gemini skills install https://github.com/zaferyalcin/gflow-autopilot`.

Optional: put the folder on your PATH and use the short launcher `gflow` (`gflow.cmd` on Windows, `./gflow` elsewhere).

**Requirements:** Python 3.9+, a Google account with Flow access, and Chrome, Edge, Brave, Opera, Vivaldi or Chromium
(or `playwright install firefox` / `webkit`).

---

## Use

1. Write a jobs file, one JSON object per line (paths are relative to the jobs file):
   ```json
   {"id": "s001a", "prompt": "A stick figure opens a shop shutter on a sunny morning...", "refs": ["ref/style.jpg", "ref/character.jpg"]}
   ```
   For clips: `{"id": "s001a", "prompt": "He pushes the shutter up...", "seconds": 6, "start_frame": "images/s001a.jpg"}`
2. Run it:
   ```bash
   gflow images image_prompts.jsonl                 # -> images/<id>.jpg next to the jobs file
   gflow clips clips.jsonl --max-credits 30         # -> clips/<id>.mp4
   ```
3. Read the last line:
   ```
   SUMMARY {"submitted": 12, "done": 11, "failed": 1, "credits": 0, "failed_ids": ["s007b"]}
   ```

Re-running the same command skips everything already saved (no double credits after an interruption).
`--ids s007b` regenerates specific jobs; the old file moves to `rejected/`.

Useful options (labels exactly as Flow shows them):

| option | images | clips |
|---|---|---|
| `--model` | `Nano Banana 3` (default), `Nano Banana 2.1`, ... | `Omni` (default, Omni 1.2 Flash), `Veo 3.1 - Lite` |
| `--aspect` | `16:9`, `9:16`, `1:1`, `4:3`, `21:9`, ... | `16:9`, `9:16` |
| `--res` | `1k`, `2k` | `360p`, `720p` |
| `--count` | outputs per prompt, default 1 | default 1 (extra outputs cost credits) |
| `--download` | `Original` (default, free) | `1080p` (default, free) |

Other commands: `setup`, `new-project`, `probe` (text snapshot of the page), `download` (re-download named results),
`browser --list`. Add `-v` to see progress lines. Full reference: [SKILL.md](SKILL.md).

---

## How it works

1. `setup` starts a normal browser window with its own profile and remote debugging on `127.0.0.1:9333`
   (no automation flags, so Google sign-in works) and remembers the browser and the last project.
2. Each command attaches with Playwright and injects `scripts/flow_page.js`, a small set of helpers that find
   Flow's controls by their accessible labels instead of by looking at pixels.
3. Settings (mode, model, aspect, resolution, outputs) are chosen in Flow's own panel and verified before anything
   is submitted.
4. Per job: references / start frame (uploaded from disk if the project lacks them), prompt, a real Enter key press,
   an 8-second gap. Results are collected in batches, renamed to the job id and downloaded.

## Safety built in
- Never picks 4K / 8K / anything that mentions credits in the download menu.
- Shows and checks each clip's credit cost; skips clips above `--max-credits`.
- Stops before submitting if a setting cannot be applied.
- Submits exactly the jobs given, with no automatic retries; policy refusals are logged and skipped.
- Never deletes anything, in Flow or on disk.

## When Flow changes its UI
Run `gflow probe`, compare the labels with the ones listed at the end of `SKILL.md`, adjust `scripts/flow_page.js`,
and test with one image (images cost no credits).

---

## FAQ

**Is there an official Google Flow API?**
Not for Flow's web app and plan credits. The Gemini API sells the underlying models separately (per image / per
second of video). gflow-autopilot uses the Flow app you already pay for, so images that are free in Flow stay free.

**Can I bulk download from Google Flow?**
Yes: every result is renamed to its job id and downloaded at the free option (original size for images, 1080p for
clips). `download --names a,b,c` re-downloads named results later.

**Which agents can use the skill?**
Any agent that reads `SKILL.md` skills and can run shell commands: Claude Code, Antigravity, Codex CLI, Cursor,
Gemini CLI and similar. Without an agent it is a normal Python CLI.

**Does it work on macOS and Linux?**
Yes. Browser detection covers Windows, macOS and Linux paths; pass `--browser /path/to/browser` for anything else.

**Will Google block it?**
It types into the regular web app at a human pace (8 s between submits, batches of 4-5) with your own account. Keep
batches reasonable; Flow may pause any account that floods it.

**Does it keep characters consistent?**
It passes your reference images (character sheets, style frames, location anchors) and start frames with every job,
which is what Flow needs for consistency; the prompts are yours.

## License

MIT. See [LICENSE](LICENSE).

<sub>Keywords: Google Flow automation, Google Flow bulk image generator, Google Flow batch video, Nano Banana batch,
Omni Flash, Veo 3.1, Flow API alternative, Playwright automation, Claude Code skill, Codex CLI skill, Gemini CLI skill, Antigravity skill, AI video
pipeline, faceless YouTube automation.</sub>
