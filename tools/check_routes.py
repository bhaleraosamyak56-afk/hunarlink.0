#!/usr/bin/env python3
"""Smoke-test every route the built site serves.

Serves nothing itself: start the preview first (npm run serve --prefix app), then run this.
Set HUNARLINK_BASE to point somewhere other than the local preview.

    HUNARLINK_BASE=https://hunarlink.example npm run check:routes --prefix app
"""
import os
import sys
from playwright.sync_api import sync_playwright

BASE = os.environ.get("HUNARLINK_BASE", "http://127.0.0.1:8123").rstrip("/")
ROUTES = [
    "/hunarlink/",
    "/hunarlink/product?id=hl-pash-001",
    "/hunarlink/product.html?id=hl-pash-001",
    "/hunarlink/auth",
    "/hunarlink/auth?mode=register",
    "/hunarlink/wholesale",
    "/hunarlink/admin",
    "/hunarlink/seller",
    "/hunarlink/profile",
    "/hunarlink/orders",
    "/hunarlink/login",
    "/hunarlink/category/pashmina",
    "/hunarlink/category/pashmina-handwoven",
    "/hunarlink/category/walnut",
    "/hunarlink/category/silk-rugs",
    "/hunarlink/artisans",
    "/hunarlink/category/not-a-craft",
    "/hunarlink/index.html",
    "/hunarlink/user-portal/login.html",
    "/hunarlink/seller-portal/dashboard.html",
    "/hunarlink/admin-portal/index.html",
]

failures = []
with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page(viewport={"width": 1440, "height": 950})
    for r in ROUTES:
        errs = []
        pg.on("pageerror", lambda e, _errs=errs: _errs.append(str(e)))
        resp = pg.goto(BASE + r, wait_until="load")
        pg.wait_for_timeout(1200)
        root = pg.evaluate("document.querySelectorAll('main,header,section').length")
        txt = pg.evaluate("document.body.innerText.replace(/\\s+/g,' ').slice(0,52)")
        status_code = resp.status if resp else 0
        print(f"{r:48} http={status_code} blocks={root:3} err={len(errs)} | {txt}")
        if errs or root == 0 or status_code >= 500:
            failures.append(f"{r} (http={status_code}, blocks={root}, errs={errs})")
    b.close()

if failures:
    print("\nROUTE CHECK FAILED:", failures)
    sys.exit(1)
