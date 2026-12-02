#!/usr/bin/env python3
"""Generate AVIF siblings for every existing responsive WebP variant.

    python3 tools/make_avif.py            # write missing AVIF files
    python3 tools/make_avif.py --check    # report missing AVIF files only
    python3 tools/make_avif.py --report   # write tools/avif-report.json

Why
---
make_variants.py already writes a WebP tier for each display width. AVIF
encodes the same pixels in roughly half the bytes at these sizes, so every
<picture> can offer AVIF first and fall back to WebP, then to the JPEG source.

This tool deliberately reuses the widths that are already on disk instead of
recomputing them, so an AVIF file always matches its WebP sibling's width and
the srcSet stays in lockstep.

Source JPEGs are never modified or removed.
"""
import argparse
import concurrent.futures
import glob
import json
import os
import re
import shutil
import subprocess
import sys

if not (shutil.which("convert") and shutil.which("identify")):
    sys.exit("ImageMagick (convert/identify) is required.")

PUBLIC = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "public"))
REPORT = os.path.normpath(os.path.join(os.path.dirname(__file__), "avif-report.json"))

TARGETS = ["assets/products", "assets", "img/artisans", "img"]
SKIP_NAMES = {"artisan-loom-source.jpg"}

QUALITY_THUMB = 50
QUALITY_HD = 58
MAX_HD_WIDTH = 1920

VARIANT_RE = re.compile(r"^(?P<stem>.+)-(?P<width>\d+)\.webp$")
CHECK_ONLY = False


def source_for(directory, stem):
    for ext in (".jpg", ".jpeg", ".png"):
        path = os.path.join(PUBLIC, directory, stem + ext)
        if os.path.exists(path):
            return path
    return None


def image_width(path):
    out = subprocess.check_output(["identify", "-format", "%w", path], text=True)
    return int(out.strip())


def encode(src, actual, width, out):
    is_native = width >= actual
    quality = QUALITY_HD if is_native else QUALITY_THUMB
    if CHECK_ONLY:
        return out
    cmd = [
        "convert", src, "-colorspace", "sRGB",
        "-resize", f"{width}x",
        "-strip",
        "-quality", str(quality),
        out,
    ]
    subprocess.check_call(cmd, stderr=subprocess.DEVNULL)
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--report", action="store_true")
    args = parser.parse_args()

    global CHECK_ONLY
    CHECK_ONLY = args.check

    jobs = []
    rows = []
    for directory in TARGETS:
        for webp in sorted(glob.glob(os.path.join(PUBLIC, directory, "*-*.webp"))):
            match = VARIANT_RE.match(os.path.basename(webp))
            if not match:
                continue
            stem, width = match.group("stem"), int(match.group("width"))
            src = source_for(directory, stem)
            if not src or os.path.basename(src) in SKIP_NAMES:
                continue
            if width > MAX_HD_WIDTH:
                continue
            out = webp[: -len(".webp")] + ".avif"
            jobs.append((src, width, out, webp))
            rows.append(
                {
                    "image": f"{directory}/{stem}-{width}",
                    "webp_bytes": os.path.getsize(webp),
                }
            )

    if CHECK_ONLY:
        missing = [out for _, _, out, _ in jobs if not os.path.exists(out)]
        for out in missing:
            print(f"  MISSING  {os.path.relpath(out, PUBLIC)}")
        print(f"checked {len(jobs)} variants, {len(missing)} missing")
        return 1 if missing else 0

    widths = {src: image_width(src) for src, _, _, _ in jobs}
    workers = min(8, (os.cpu_count() or 2) * 2)
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as ex:
        futures = {
            ex.submit(encode, src, widths[src], width, out): out
            for src, width, out, _ in jobs
        }
        for future in concurrent.futures.as_completed(futures):
            future.result()

    for row in rows:
        stem, width = row["image"].rsplit("-", 1)
        path = os.path.join(PUBLIC, stem + "-" + width + ".avif")
        row["avif_width"] = int(width)
        row["avif_bytes"] = os.path.getsize(path)

    webp_total = sum(r["webp_bytes"] for r in rows)
    avif_total = sum(r["avif_bytes"] for r in rows)
    print(
        f"wrote {len(rows)} AVIF variants: {webp_total / 1048576:.2f} MB WebP -> "
        f"{avif_total / 1048576:.2f} MB AVIF "
        f"({100 - avif_total * 100 / webp_total:.0f}% smaller)"
    )

    if args.report:
        # Only the heaviest variants are kept: the point is a before/after
        # table for the report, not a second copy of the on-disk manifest.
        heaviest = sorted(rows, key=lambda r: -r["webp_bytes"])[:25]
        with open(REPORT, "w") as handle:
            json.dump(
                {
                    "variants": len(rows),
                    "webp_total_bytes": webp_total,
                    "avif_total_bytes": avif_total,
                    "heaviest": heaviest,
                },
                handle,
                indent=1,
            )
        print(f"report: {os.path.relpath(REPORT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
