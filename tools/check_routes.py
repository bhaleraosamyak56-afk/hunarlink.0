#!/usr/bin/env python3
"""Smoke-test every route the built site serves.

Serves nothing itself: start the preview first (npm run serve --prefix app), then run this.
Set HUNARLINK_BASE to point somewhere other than the local preview.

    HUNARLINK_BASE=https://hunarlink.example npm run check:routes --prefix app
"""
import os
import sys
import time
from playwright.sync_api import sync_playwright

PREFIX = os.environ.get("HUNARLINK_PREFIX", "/hunarlink.0").rstrip("/")
BASE = os.environ.get("HUNARLINK_BASE", "http://127.0.0.1:8123").rstrip("/")
ROUTES = [
    PREFIX + "/",
    PREFIX + "/product?id=hl-pash-001",
    PREFIX + "/product.html?id=hl-pash-001",
    PREFIX + "/auth",
    PREFIX + "/auth?mode=register",
    PREFIX + "/wholesale",
    PREFIX + "/admin",
    PREFIX + "/seller",
    PREFIX + "/profile",
    PREFIX + "/orders",
    PREFIX + "/login",
    PREFIX + "/category/pashmina",
    PREFIX + "/category/pashmina-handwoven",
    PREFIX + "/category/walnut",
    PREFIX + "/category/silk-rugs",
    PREFIX + "/artisans",
    PREFIX + "/artisan-card",
    PREFIX + "/category/not-a-craft",
    PREFIX + "/index.html",
    PREFIX + "/user-portal/login.html",
    PREFIX + "/seller-portal/dashboard.html",
    PREFIX + "/admin-portal/index.html",
]


def wait_for_spa(pg, url_hint=""):
    """Wait reliably across 404.html SPA handoff and lazy React chunk mounts."""
    deadline = time.monotonic() + 12.0
    while time.monotonic() < deadline:
        try:
            ready = pg.evaluate(
                "() => !window.sessionStorage.getItem('hunar_spa_redirect') && document.querySelectorAll('h1').length > 0 && document.querySelectorAll('main,header,section').length > 0"
            )
            if ready:
                pg.wait_for_timeout(250)
                return
        except Exception:
            pass
        time.sleep(0.15)
    raise TimeoutError(f"SPA did not finish hydrating for {url_hint} (current url: {pg.url})")


failures = []
try:
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 1440, "height": 950})
        active_errs = []
        pg.on("pageerror", lambda e: active_errs.append(str(e)))
        for r in ROUTES:
            active_errs.clear()
            resp = pg.goto(BASE + r, wait_until="domcontentloaded")
            wait_for_spa(pg, r)
            root = pg.evaluate("document.querySelectorAll('main,header,section').length")
            txt = pg.evaluate("document.body.innerText.replace(/\\s+/g,' ').slice(0,52)")
            status_code = resp.status if resp else 0
            print(f"{r:48} http={status_code} blocks={root:3} err={len(active_errs)} | {txt}")
            if active_errs or root == 0 or status_code >= 500:
                failures.append(f"{r} (http={status_code}, blocks={root}, errs={list(active_errs)})")
        b.close()
except Exception as exc:
    print(f"::error file=tools/check_routes.py::{type(exc).__name__}: {exc}")
    sys.exit(1)

if failures:
    for item in failures:
        print(f"::error file=tools/check_routes.py::{item}")
    print("\nROUTE CHECK FAILED:", failures)
    sys.exit(1)
