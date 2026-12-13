#!/usr/bin/env python3
"""Copy the built site from dist/ to the repository root, which is what GitHub
Pages publishes.

This is the portable equivalent of sync-build.ps1, and it is the one to use if
you are not on Windows. Both scripts must stay in step: they copy the same
things, and they are the only step that puts a new bundle in front of visitors.

Why this exists: `npm run build:root` writes a complete site to dist/, but
Pages serves the repo root. Without this copy the root keeps an older
index.html pointing at an older bundle, and the live site either shows the
previous release or nothing at all. That failure mode is silent — the deploy
goes green while the page 404s every script.

Usage, from the repository root:
    npm run build:root --prefix app
    python3 tools/sync_build.py

The Vercel deploy builds with VITE_BASE=/ into dist/, which serves fine at
https://<project>.vercel.app/ but would 404 every asset if committed to the
root (the root index.html carries /hunarlink.0/). So the index.html-based
steps self-check: if dist/index.html has no /hunarlink.0/ prefix, those steps
are skipped with a warning and only the shared static files are copied.
Pass --allow-other-base to copy anyway, e.g. when deliberately moving the
site to a new prefix.

Add --dry-run to see what would change without touching anything.

What is copied
    dist/index.html, dist/404.html      -> ./index.html, ./404.html
    dist/assets/*.js|css                -> assets/
    dist/robots.txt, sitemap.xml, ...   -> ./
    dist/assets, dist/img and dist/brand images (webp, avif, jpg, png, svg)
                                        -> the matching folder at the root

What is NOT copied
    Backend, docs and source stay where they are. Only the site moves.

AVIF matters here: the React app asks for .avif first and falls back to .webp.
The PowerShell version predates the AVIF work and copies only .webp/.jpg, so a
run through it publishes a site whose <picture> elements have no AVIF sibling.
This script copies both, and fails loudly if the build has no AVIF at all.
"""
from __future__ import annotations

import argparse
import re
import shutil
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DIST = REPO_ROOT / "dist"

# Images live in the same subfolders at the root as they do under public/.
IMAGE_DIRS = ["assets", "assets/products", "img", "img/artisans"]
IMAGE_EXTS = {".webp", ".avif", ".jpg", ".jpeg", ".png", ".svg"}
HASHED_BUILD = re.compile(r"^[A-Za-z0-9_-]+-[A-Za-z0-9_-]{6,}\.(js|css)$")


def copy(src: Path, dst_dir: Path, dry: bool, report: list[str]) -> None:
    if not src.exists():
        return
    dst = dst_dir / src.name
    same = dst.exists() and dst.read_bytes() == src.read_bytes()
    if same:
        return
    report.append(f"{'would copy' if dry else 'copied'} {src.relative_to(REPO_ROOT)} -> {dst.relative_to(REPO_ROOT)}")
    if not dry:
        dst_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true", help="report what would change, copy nothing")
    ap.add_argument("--allow-other-base", action="store_true",
                    help="copy index.html/404.html/category.html even when dist was built for a different base")
    args = ap.parse_args()
    dry = args.dry_run

    if not (DIST / "index.html").is_file():
        print("dist/index.html not found. Run: npm run build:root --prefix app", file=sys.stderr)
        return 2

    avif_count = len(list(DIST.rglob("*.avif")))
    if avif_count == 0:
        # The app requests AVIF before WebP. Shipping a build without it means
        # every <picture> silently falls back and the AVIF work is wasted.
        print("dist has no .avif files - the build is stale. Run: npm run build:root --prefix app", file=sys.stderr)
        return 2

    report: list[str] = []

    # 0. Which base was this build made for? The root site lives under
    #    /hunarlink.0/; a Vercel build uses / and must not overwrite it.
    dist_index_text = (DIST / "index.html").read_text()
    root_build = "/hunarlink.0/assets/" in dist_index_text
    if not root_build and not args.allow_other_base:
        print(
            "warning: dist/index.html was built for a different base (no "
            "/hunarlink.0/ prefix) - likely the Vercel build. Skipping "
            "index.html, 404.html, category.html and the image/bundle copy so "
            "the GitHub Pages root is not broken. Run the Pages build with: "
            "npm run build:root --prefix app",
            file=sys.stderr,
        )

    # 1. Entry documents. 404.html is the file Pages serves for every deep
    #    link, and it carries the deployment prefix, so it must be refreshed
    #    with the same care as index.html.
    if root_build or args.allow_other_base:
        for name in ("index.html", "404.html"):
            copy(DIST / name, REPO_ROOT, dry, report)

    # 2. Hashed bundles. Old ones are pruned so the folder cannot grow without
    #    bound and so a stale bundle cannot be served from a stale reference.
    assets_dir = REPO_ROOT / "assets"
    if not dry:
        assets_dir.mkdir(exist_ok=True)
    #    The keep-set is "everything this build produced", not "everything
    #    index.html mentions": route chunks (AdminPage, SellerPage, ...) are
    #    imported dynamically and appear in no HTML file at all, so a
    #    reference-based prune deletes live code and re-copies it next run.
    current = {b.name for b in (DIST / "assets").glob("*") if b.is_file()}
    if root_build or args.allow_other_base:
        for old in sorted(assets_dir.iterdir()) if assets_dir.is_dir() else []:
            if old.is_file() and HASHED_BUILD.match(old.name) and old.name not in current:
                report.append(f"{'would remove' if dry else 'removed'} stale assets/{old.name}")
                if not dry:
                    old.unlink()

    if root_build or args.allow_other_base:
        for bundle in sorted((DIST / "assets").glob("*")):
            if bundle.is_file() and bundle.suffix in {".js", ".css"}:
                copy(bundle, assets_dir, dry, report)

    # 3. Small root documents the build regenerates with the deployment prefix.
    #    robots.txt and sitemap.xml now carry ABSOLUTE urls, so they are only
    #    correct for the build that produced them: a Vercel-built pair (root
    #    origin, no prefix) would tell Google to crawl the wrong paths on Pages.
    #    They are copied only from a Pages build; site.webmanifest stays
    #    relative, so it is safe either way.
    small = ["site.webmanifest"]
    if root_build or args.allow_other_base:
        small = ["robots.txt", "sitemap.xml"] + small
    for name in small:
        copy(DIST / name, REPO_ROOT, dry, report)

    # 3b. Search Console / site ownership proofs (google<hash>.html and
    #     friends). They live in app/public so Vite emits them at the site
    #     root, and the Pages root has to receive them too or verification
    #     passes on the Vercel deploy and silently fails on the Pages one.
    for proof in sorted(DIST.glob("google*.html")):
        copy(proof, REPO_ROOT, dry, report)

    # 4. Images, in both formats, into the same folders the root already uses.
    for rel in IMAGE_DIRS:
        src_dir = DIST / rel
        if not src_dir.is_dir():
            continue
        dst_dir = REPO_ROOT / rel
        for img in sorted(src_dir.iterdir()):
            if img.is_file() and img.suffix.lower() in IMAGE_EXTS:
                copy(img, dst_dir, dry, report)

    # 5. category.html is a second entry point. Pages serves files, not client
    #    routes, so /hunarlink.0/category/<slug> needs a document carrying the
    #    slug in a <base href>. Regenerating it here keeps it in lockstep with
    #    the bundle hash; when it drifts it points at a pruned file and 404s.
    dist_index = (DIST / "index.html").read_text()
    old_title = "<title>HunarLink \u2014 GI-Certified Kashmiri Handicrafts Marketplace</title>"
    new_title = ('<title>HunarLink \u2014 Craft Categories</title>\n'
                 '    <base href="/hunarlink.0/category/">')
    category = REPO_ROOT / "category.html"
    if not (root_build or args.allow_other_base):
        pass
    elif old_title in dist_index:
        wanted = dist_index.replace(old_title, new_title)
        if not category.exists() or category.read_text() != wanted:
            report.append(f"{'would write' if dry else 'wrote'} category.html")
            if not dry:
                category.write_text(wanted)
    else:
        print("warning: title not found in dist/index.html; category.html not regenerated", file=sys.stderr)

    for line in report:
        print(line)
    print(f"\n{len(report)} change(s){' (dry run, nothing written)' if dry else ''}.")
    print(f"avif in build: {avif_count}. Root index.html now references: "
          f"{(REPO_ROOT / 'index.html').read_text().count('assets/index-')} index bundle(s).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
