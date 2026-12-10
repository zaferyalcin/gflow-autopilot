"""Measure how many Claude Code tokens past Flow sessions used (run it yourself; reads only usage numbers).

Scans Claude Code session logs (~/.claude/projects/**/*.jsonl), finds sessions that worked in Google Flow
(flow.google.com / labs.google flow URLs in tool calls), and sums per session: assistant turns, tool calls,
screenshots, input / cache-write / cache-read / output tokens. No prompt or message text is written out.

usage: python tools/measure_usage.py [--out usage_report.json] [--since 2026-11-01] [--logs DIR]
"""
import argparse
import json
from pathlib import Path

FLOW = ("flow.google.com", "labs.google/fx/tools/flow", "labs.google/flow")
SHOT = ("screenshot", "computer", "zoom")
BROWSER = ("chrome", "browser", "computer", "navigate", "javascript", "read_page", "find", "form_input", "tabs_", "get_page_text")


def scan(path, since):
    s = {"session": path.stem[:8], "turns": 0, "tool_calls": 0, "screenshots": 0, "flow_hits": 0,
         "input": 0, "cache_write": 0, "cache_read": 0, "output": 0, "first": None, "last": None,
         "models": set(), "uses_gflow_autopilot": False,
         "browser_turns": 0, "browser_cache_read": 0, "browser_cache_write": 0, "browser_output": 0}
    seen, browser_ids, usage_by_id = set(), set(), {}
    with open(path, encoding="utf-8", errors="ignore") as f:
        for line in f:
            try:
                e = json.loads(line)
            except Exception:
                continue
            ts = e.get("timestamp")
            if ts:
                s["first"] = s["first"] or ts
                s["last"] = ts
            msg = e.get("message") or {}
            if e.get("type") != "assistant" or not isinstance(msg, dict):
                continue
            mid = msg.get("id")
            u = msg.get("usage") or {}
            names = [c.get("name", "").lower() for c in (msg.get("content") or []) if isinstance(c, dict) and c.get("type") == "tool_use"]
            if any(any(b in n for b in BROWSER) for n in names):
                browser_ids.add(mid)
            usage_by_id.setdefault(mid, u)
            if mid not in seen:  # one API response can be split over several log lines
                seen.add(mid)
                s["turns"] += 1
                s["input"] += u.get("input_tokens", 0) or 0
                s["cache_write"] += u.get("cache_creation_input_tokens", 0) or 0
                s["cache_read"] += u.get("cache_read_input_tokens", 0) or 0
                s["output"] += u.get("output_tokens", 0) or 0
                if msg.get("model"):
                    s["models"].add(msg["model"])
            for c in msg.get("content") or []:
                if not isinstance(c, dict) or c.get("type") != "tool_use":
                    continue
                s["tool_calls"] += 1
                blob = (c.get("name", "") + json.dumps(c.get("input", {}))).lower()
                if any(k in blob for k in FLOW):
                    s["flow_hits"] += 1
                if "gflow_autopilot.py" in blob:
                    s["uses_gflow_autopilot"] = True
                if any(k in c.get("name", "").lower() for k in SHOT) or '"action": "screenshot"' in blob:
                    s["screenshots"] += 1
    for mid in browser_ids:
        u = usage_by_id.get(mid) or {}
        s["browser_turns"] += 1
        s["browser_cache_read"] += u.get("cache_read_input_tokens", 0) or 0
        s["browser_cache_write"] += u.get("cache_creation_input_tokens", 0) or 0
        s["browser_output"] += u.get("output_tokens", 0) or 0
    if since and (s["last"] or "") < since:
        return None
    s["models"] = sorted(s["models"])
    return s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--logs", default=str(Path.home() / ".claude" / "projects"))
    ap.add_argument("--out", default="usage_report.json")
    ap.add_argument("--since", default="")
    a = ap.parse_args()
    rows = [r for p in Path(a.logs).rglob("*.jsonl") if (r := scan(p, a.since)) and (r["flow_hits"] or r["uses_gflow_autopilot"])]
    rows.sort(key=lambda r: r["first"] or "")
    tot = {k: sum(r[k] for r in rows) for k in ("turns", "tool_calls", "screenshots", "input", "cache_write", "cache_read", "output",
                                                "browser_turns", "browser_cache_read", "browser_cache_write", "browser_output")}
    Path(a.out).write_text(json.dumps({"sessions": rows, "total": tot}, indent=1), encoding="utf-8")
    print(f"{len(rows)} Flow sessions -> {a.out}")
    print(json.dumps(tot))


if __name__ == "__main__":
    main()
