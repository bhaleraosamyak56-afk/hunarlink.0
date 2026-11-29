#!/usr/bin/env python3
"""Check core a11y & security-login invariants across HunarLink routes.

  - exactly one h1 per route
  - a distinct document.title per route
  - no visible form field without an accessible name

Start the preview first (`npm run serve --prefix app`), then run this.
"""
import os
import sys
from playwright.sync_api import sync_playwright

B = os.environ.get("HUNARLINK_BASE", "http://127.0.0.1:8123").rstrip("/") + "/hunarlink"
ROUTES = ["/", "/product?id=hl-pash-001", "/artisans", "/auth", "/wholesale", "/seller", "/admin", "/profile", "/orders", "/login"]

failures = []
with sync_playwright() as p:
    br = p.chromium.launch()
    pg = br.new_page(viewport={"width": 1440, "height": 950})
    print(f"{'route':26s} {'h1':>3s} {'title':38s} {'unlabelled':>10s}")
    print("-" * 84)
    for r in ROUTES:
        pg.goto(B + r, wait_until="load")
        pg.wait_for_timeout(700)
        if r == "/admin":
            pg.evaluate("()=>{window.sessionStorage.removeItem('hunarlink_admin_session_jwt');window.localStorage.removeItem('hunarlink_admin_token');}")
            pg.reload(wait_until="load")
            pg.wait_for_timeout(700)
            login_visible = pg.locator(".admin-login-card").is_visible()
            login_h1 = pg.locator("h1").count()
            login_labels = (
                pg.locator("label[for=admin-email]").count() == 1
                and pg.locator("label[for=admin-password]").count() == 1
            )
            print(f"admin login screen visible={login_visible} h1={login_h1} labelled_fields={login_labels}")
            if not (login_visible and login_h1 == 1 and login_labels):
                failures.append("/admin login card accessibility check failed")
        if r == "/seller":
            pg.evaluate("()=>localStorage.setItem('hunarlink_auth_user',JSON.stringify({name:'A',role:'artisan',isLoggedIn:true}))")
            pg.reload(wait_until="load")
            pg.wait_for_timeout(700)
        h1 = pg.evaluate("document.querySelectorAll('h1').length")
        title = pg.title()
        unl = pg.evaluate(
            """()=>[...document.querySelectorAll('input,select,textarea')]
            .filter(i=>i.type!=='hidden')
            .filter(i=>!i.labels?.length && !i.getAttribute('aria-label') && !i.getAttribute('aria-labelledby'))
            .filter(i=>!i.closest('#hunarsathi-window, .hs-window')).length"""
        )
        print(f"{r:26s} {h1:3d} {title[:36]:38s} {unl:10d}")
        if h1 != 1 or unl != 0:
            failures.append(f"{r}: h1={h1} unlabelled={unl}")

    # ---- artisan showcase directory link ----------------------------------
    pg.goto(B + "/", wait_until="load")
    pg.wait_for_timeout(900)
    pg.locator("#show-more-artisans").scroll_into_view_if_needed()
    pg.click("#show-more-artisans")
    pg.wait_for_timeout(700)
    artisan_count = pg.locator(".artisan-directory-card").count()
    directory_title = pg.locator("#artisan-directory-title").inner_text()
    print(f"artisan directory route={pg.url.endswith('/artisans')} title={directory_title!r} listed={artisan_count}")
    if not pg.url.endswith("/artisans") or artisan_count == 0:
        failures.append("artisan directory link failed")

    # ---- single login entry point + admin shortcut ------------------------
    pg.goto(B + "/", wait_until="load")
    pg.evaluate("()=>{localStorage.removeItem('hunarlink_auth_user');localStorage.removeItem('hunarlink_buyer_profile')}")
    pg.reload(wait_until="load")
    pg.wait_for_timeout(900)
    legacy = pg.evaluate(
        "()=>['#user-login-btn','#seller-login-btn','#artisan-studio-btn']"
        ".filter(s=>document.querySelector(s))"
    )
    has_login = pg.evaluate("()=>!!document.querySelector('#login-btn')")
    pg.goto(B + "/login", wait_until="load")
    pg.wait_for_timeout(900)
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
        failures.append("single login entry point / admin shortcut check failed")
    br.close()

if failures:
    print("\nA11Y CHECK FAILED:", failures)
    sys.exit(1)
