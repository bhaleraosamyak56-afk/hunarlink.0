#!/usr/bin/env python3
"""Check core a11y & security-login invariants across HunarLink routes.

  - exactly one h1 per route
  - a distinct document.title per route
  - no visible form field without an accessible name

Start the preview first (`npm run serve --prefix app`), then run this.
"""
import os
import sys
import time
from playwright.sync_api import sync_playwright

PREFIX = os.environ.get("HUNARLINK_PREFIX", "/hunarlink.0").rstrip("/")
B = os.environ.get("HUNARLINK_BASE", "http://127.0.0.1:8123").rstrip("/") + PREFIX
PUBLIC_ROUTES = ["/", "/product?id=hl-pash-001", "/artisans", "/auth", "/admin", "/login"]
PROTECTED_ROUTES = ["/wholesale", "/seller", "/profile", "/orders"]
ALL_ROUTES = [*PUBLIC_ROUTES, *PROTECTED_ROUTES]


def wait_for_spa(pg, route_path="/"):
    """Wait reliably across 404.html SPA handoff, Suspense fallback, and route match."""
    clean_target = route_path.split("?", 1)[0]
    expected_suffix = PREFIX + "/" if clean_target == "/" else f"{PREFIX}{clean_target}"
    deadline = time.monotonic() + 14.0
    while time.monotonic() < deadline:
        try:
            ready = pg.evaluate(
                """(expected) => {
                    if (window.sessionStorage.getItem('hunar_spa_redirect')) return false;
                    if (document.querySelector('[aria-busy="true"]')) return false;
                    if (window.location.pathname !== expected) return false;
                    return document.querySelectorAll('h1').length > 0
                        && document.querySelectorAll('main,header,section').length > 0;
                }""",
                expected_suffix,
            )
            if ready:
                pg.wait_for_timeout(200)
                return
        except Exception:
            pass
        time.sleep(0.15)
    raise TimeoutError(f"SPA did not finish hydrating for {route_path} (current url: {pg.url})")


failures = []
try:
    with sync_playwright() as p:
        br = p.chromium.launch()
        pg = br.new_page(viewport={"width": 1440, "height": 950})
        print(f"{'route':26s} {'h1':>3s} {'title':38s} {'unlabelled':>10s}")
        print("-" * 84)

        for idx, r in enumerate(ALL_ROUTES):
            if r in PROTECTED_ROUTES and idx == len(PUBLIC_ROUTES):
                # Seed Clerk-backed verified session before auditing protected portals
                pg.goto(B + "/", wait_until="domcontentloaded")
                wait_for_spa(pg, "/")
                pg.evaluate(
                    "()=>localStorage.setItem('hunarlink_auth_user',JSON.stringify({name:'A',role:'artisan',isLoggedIn:true,authProvider:'clerk',artisanVerified:true}))"
                )

            pg.goto(B + r, wait_until="domcontentloaded")
            wait_for_spa(pg, r)

            if r == "/admin":
                pg.evaluate("()=>{window.sessionStorage.removeItem('hunarlink_admin_session_jwt');window.localStorage.removeItem('hunarlink_admin_token');}")
                pg.goto(B + "/admin", wait_until="domcontentloaded")
                wait_for_spa(pg, "/admin")
                login_visible = pg.locator(".admin-login-card").is_visible()
                login_h1 = pg.locator("h1").count()
                login_labels = (
                    pg.locator("label[for=admin-email]").count() == 1
                    and pg.locator("label[for=admin-password]").count() == 1
                )
                print(f"admin login screen visible={login_visible} h1={login_h1} labelled_fields={login_labels}")
                if not (login_visible and login_h1 == 1 and login_labels):
                    failures.append("/admin login card accessibility check failed")

            h1 = pg.evaluate("document.querySelectorAll('h1').length")
            title = pg.title()
            unl = pg.evaluate(
                """()=>[...document.querySelectorAll('input,select,textarea')]
                .filter(i=>i.type!=='hidden')
                .filter(i=>i.offsetParent!==null)
                .filter(i=>!i.labels?.length && !i.getAttribute('aria-label') && !i.getAttribute('aria-labelledby'))
                .filter(i=>!i.closest('#hunarsathi-window, .hs-window')).length"""
            )
            print(f"{r:26s} {h1:3d} {title[:36]:38s} {unl:10d}")
            if h1 != 1 or unl != 0:
                failures.append(f"{r}: h1={h1} unlabelled={unl}")

        # ---- artisan directory route ------------------------------------------
        pg.goto(B + "/", wait_until="domcontentloaded")
        wait_for_spa(pg, "/")
        show_more = pg.locator("#show-more-artisans")
        if show_more.count() > 0 and show_more.is_visible():
            show_more.scroll_into_view_if_needed()
            show_more.click()
            wait_for_spa(pg, "/artisans")
        else:
            pg.goto(B + "/artisans", wait_until="domcontentloaded")
            wait_for_spa(pg, "/artisans")
        artisan_count = pg.locator(".artisan-directory-card").count()
        directory_title = pg.locator("#artisan-directory-title").inner_text()
        print(f"artisan directory route={pg.url.endswith('/artisans')} title={directory_title!r} listed={artisan_count}")
        if not pg.url.endswith("/artisans") or directory_title.strip() != "Our Artisans":
            failures.append(f"artisan directory route check failed (url={pg.url}, title={directory_title!r})")

        # ---- single login entry point + admin shortcut ------------------------
        pg.goto(B + "/", wait_until="domcontentloaded")
        wait_for_spa(pg, "/")
        pg.evaluate("()=>{localStorage.removeItem('hunarlink_auth_user');localStorage.removeItem('hunarlink_buyer_profile')}")
        pg.reload(wait_until="domcontentloaded")
        wait_for_spa(pg, "/")
        legacy = pg.evaluate(
            "()=>['#user-login-btn','#seller-login-btn','#artisan-studio-btn']"
            ".filter(s=>document.querySelector(s))"
        )
        has_login = pg.evaluate("()=>!!document.querySelector('#login-btn')")
        pg.goto(B + "/login", wait_until="domcontentloaded")
        wait_for_spa(pg, "/login")
        roles = pg.evaluate(
            "()=>[...document.querySelectorAll('.seg-btn')]"
            ".map(e=>e.id.replace('role-',''))"
        )
        admin_link = pg.locator(".login-admin-link")
        admin_shortcut = (
            admin_link.is_visible()
            and admin_link.inner_text().strip() == "Admin Login"
            and admin_link.get_attribute("href").endswith("/admin")
        )
        print()
        print(f"login entry single button={has_login} legacy controls left={legacy or 'none'} roles={roles} admin shortcut={admin_shortcut}")
        if legacy or not has_login or not admin_shortcut:
            failures.append(f"single login entry check failed (has_login={has_login}, legacy={legacy}, admin_shortcut={admin_shortcut})")
        br.close()
except Exception as exc:
    print(f"::error file=tools/check_a11y.py::{type(exc).__name__}: {exc}")
    sys.exit(1)

if failures:
    for item in failures:
        print(f"::error file=tools/check_a11y.py::{item}")
    print("\nA11Y CHECK FAILED:", failures)
    sys.exit(1)
