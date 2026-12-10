"""Maintainer tool: evaluate a JS expression in the flow browser tab whose URL contains MATCH and print the JSON result.
usage: python dev_eval.py MATCH "JS expression"   (flow_page.js helpers are injected first, as window.FA)"""
import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

import browsers

match, expr = sys.argv[1], sys.argv[2]
with sync_playwright() as pw:
    ctx = browsers.Session(pw).__enter__()
    page = next((p for p in ctx.pages if match in p.url), None)
    if not page:
        sys.exit("no tab matches %r: %s" % (match, [p.url for p in ctx.pages]))
    page.evaluate((Path(__file__).parent / "flow_page.js").read_text(encoding="utf-8"))
    print(json.dumps(page.evaluate(expr), ensure_ascii=False, indent=1)[:6000])
