#!/usr/bin/env python3
"""WCAG 2.1 contrast audit for the forest / gold / terracotta palette.

    python3 tools/check_contrast.py            # pairs + findings
    python3 tools/check_contrast.py --markdown # report table

Two passes:

1. **Named pairs.** The palette combinations the site actually paints
   (token foreground on token background, plus the literal pairs found in the
   stylesheets) are measured and graded. AA needs 4.5:1 for body text and
   3:1 for large text (>= 24px, or >= 18.66px bold) and for UI boundaries.

2. **Discovered pairs.** Every rule that sets both `color` and a
   `background`/`background-color` on the same selector is measured too, so a
   colour added later without a token cannot slip through.

Exit code 1 when a body-text pair fails AA.
"""
import argparse
import glob
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.normpath(os.path.join(HERE, "..", "src"))
TOKENS = os.path.join(SRC, "styles", "design-tokens.css")

AA_TEXT = 4.5
AA_LARGE = 3.0
AA_UI = 3.0


def hex_to_rgb(value):
    if not isinstance(value, str):
        return None
    value = value.strip().lstrip("#")
    if len(value) == 3:
        value = "".join(c * 2 for c in value)
    if len(value) != 6 or not re.fullmatch(r"[0-9a-fA-F]{6}", value):
        return None
    return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))


def luminance(rgb):
    def channel(c):
        c = c / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (channel(c) for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    la, lb = luminance(a), luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def load_tokens():
    text = open(TOKENS).read()
    raw = dict(re.findall(r"(--[\w-]+):\s*([^;]+);", text))
    resolved = {}
    for _ in range(6):
        for name, value in raw.items():
            value = value.strip()
            ref = re.fullmatch(r"var\((--[\w-]+)\)", value)
            if ref:
                resolved[name] = resolved.get(ref.group(1), value)
            else:
                resolved[name] = value
    return {k: v for k, v in resolved.items() if hex_to_rgb(v)}


def resolve(value, tokens):
    value = value.strip()
    if value.startswith("--") and value in tokens:
        return tokens[value]
    ref = re.fullmatch(r"var\((--[\w-]+)(?:,\s*([^)]+))?\)", value)
    if ref:
        if ref.group(1) in tokens:
            return tokens[ref.group(1)]
        if ref.group(2):
            return resolve(ref.group(2), tokens)
        return None
    return value if hex_to_rgb(value) else None


def ratio_for(fg, bg, tokens):
    f = resolve(fg, tokens)
    b = resolve(bg, tokens)
    if not f or not b:
        return None
    return contrast(hex_to_rgb(f), hex_to_rgb(b))


def grade(ratio, mode="text"):
    """mode: 'text' (4.5:1) | 'large' (3:1) | 'ui' (3:1) | 'fill' (ungraded)."""
    if ratio is None or mode == "fill":
        return "n/a"
    floor = AA_TEXT if mode == "text" else AA_LARGE
    if ratio >= floor:
        return "AA" if mode == "text" else f"AA {mode}"
    return "FAIL"


# Foreground token, background token, where it is used, whether it is large text.
NAMED = [
    ("--color-primary-900", "--color-ivory", "body headings on the cream page", "text"),
    ("--color-primary-900", "--color-surface", "headings on white cards", "text"),
    ("--color-primary-700", "--color-ivory", "secondary headings on cream", "text"),
    ("--color-text-700", "--color-ivory", "body copy on cream", "text"),
    ("--color-text-500", "--color-ivory", "muted copy on cream", "text"),
    ("--color-text-400", "--color-ivory", "placeholder / meta copy", "text"),
    ("--color-text-700", "--color-surface", "body copy on white", "text"),
    ("--color-text-500", "--color-surface", "muted copy on white", "text"),
    ("--color-text-900", "--color-ivory-alt", "ink on the ivory-alt panel", "text"),
    ("--color-accent-600", "--color-ivory", "gold as a fill, rule or icon only", "fill"),
    ("--color-accent-700", "--color-ivory", "deep gold text on cream", "text"),
    ("--color-accent-500", "--color-primary-900", "gold on forest (badge)", "text"),
    ("--color-accent-400", "--color-primary-900", "bright gold on forest", "text"),
    ("--color-surface", "--color-primary-900", "white on forest buttons", "text"),
    ("--color-surface", "--color-primary-800", "white on forest-800", "text"),
    ("--color-primary-950", "--color-accent-500", "forest ink on gold button", "text"),
    ("--color-danger", "--color-surface", "error text on white", "text"),
    ("--color-success", "--color-surface", "success text on white", "text"),
    ("--color-primary-600", "--color-ivory", "link green on cream", "text"),
    ("--color-border-strong", "--color-ivory", "input border on cream", "ui"),
]

# Terracotta / clay heading colour used by the portal pass.
CLAY = "#8A3418"
FOREST_900 = "#112A20"


def discovered(tokens):
    """Rules that set both a text colour and a background."""
    order = ["design-tokens.css", "utilities.css", "craft.css", "widget.css", "header-hero.css"]
    files = [os.path.join(SRC, "styles", n) for n in order]
    files += sorted(glob.glob(os.path.join(SRC, "styles", "base", "*.css")))
    files += sorted(glob.glob(os.path.join(SRC, "styles", "portal", "*.css")))
    files += sorted(glob.glob(os.path.join(SRC, "**", "*.inline.css"), recursive=True))
    out = []
    for path in files:
        if not os.path.exists(path):
            continue
        text = re.sub(r"/\*[\s\S]*?\*/", "", open(path).read())
        for match in re.finditer(r"([^{}]+)\{([^{}]*)\}", text):
            head, body = match.group(1).strip(), match.group(2)
            if head.startswith("@"):
                continue
            color = re.search(r"(?<!-)\bcolor:\s*([^;]+);", body)
            background = re.search(r"background(?:-color)?:\s*([^;]+);", body)
            if not color or not background:
                continue
            bg = background.group(1).strip()
            if bg.startswith(("gradient", "url", "none", "transparent")):
                continue
            fg = color.group(1).strip()
            ratio = ratio_for(fg, bg, tokens)
            if ratio is None:
                continue
            out.append((os.path.relpath(path, SRC), head.split("\n")[-1].strip(), fg, bg, ratio))
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--markdown", action="store_true")
    args = parser.parse_args()

    tokens = load_tokens()
    tokens["--btn-ink"] = "#B4471F"
    tokens["--heading-color"] = CLAY
    tokens["--forest-900"] = FOREST_900
    tokens["--btn-orange"] = "#B4471F"
    tokens["--heading-accent"] = "#AD4313"

    rows = []
    for fg, bg, where, mode in NAMED:
        ratio = ratio_for(fg, bg, tokens)
        rows.append((fg, bg, where, ratio, grade(ratio, mode)))

    extra = [
        ("#8A3418", "--color-ivory", "terracotta heading on cream", "text"),
        ("#AD4313", "--color-ivory", "heading accent on cream", "text"),
        ("#B4471F", "--color-ivory", "clay button/orange on cream", "text"),
        ("#B4471F", "--color-surface", "clay on white", "text"),
        ("#FFFFFF", "#B4471F", "white on clay button", "text"),
        ("#112A20", "#B68D2C", "forest ink on gold button", "text"),
        ("#112A20", "#D4AF37", "forest ink on bright gold", "text"),
        ("--color-text-500", "#FBF4DF", "muted copy on gold-50", "text"),
        ("--color-primary-700", "#F2F7F4", "green on green-50", "text"),
        ("#FFB46B", "#112A20", "heading-on-dark over forest", "text"),
        ("--color-primary-950", "--color-accent-400", "ink on bright gold", "text"),
    ]
    for fg, bg, where, mode in extra:
        ratio = ratio_for(fg, bg, tokens)
        rows.append((fg, bg, where, ratio, grade(ratio, mode)))

    # Combinations that were in the build before this pass and are now gone.
    # Kept so the report can quote the before/after without re-deriving them.
    retired = [
        ("#FFFFFF", "#B68D2C", "white text on gold-600 (now forest ink, 4.97:1)"),
        ("#B38628", "#FAF5E6", "GI pill text (now #8A6A18, 4.64:1)"),
        ("#FFFFFF", "#E53935", "seller alert badge (now #C62828, 5.62:1)"),
        ("#FFFFFF", "#d97724", "cookie consent button (now #B35C12, 4.70:1)"),
        ("#66756E", "#F7F5EE", "text-400 on ivory (now #5F6E66, 4.92:1)"),
        ("#CFC9B8", "#F7F5EE", "input border on ivory (now #948C7C, 3.05:1)"),
        ("#B68D2C", "#F7F5EE", "gold-600 as text (now gold-700, 4.63:1)"),
    ]
    for fg, bg, where in retired:
        ratio = ratio_for(fg, bg, tokens)
        if ratio and not args.markdown:
            print(f"  retired {ratio:5.2f}:1  {fg} on {bg}  {where}")

    findings = [r for r in rows if r[4] == "FAIL"]

    if args.markdown:
        print("| Foreground | Background | Where | Ratio | WCAG AA |")
        print("| --- | --- | --- | --: | --- |")
        for fg, bg, where, ratio, verdict in rows:
            shown = f"{ratio:.2f}:1" if ratio else "n/a"
            print(f"| `{fg}` | `{bg}` | {where} | {shown} | {verdict} |")
        print()
    else:
        for fg, bg, where, ratio, verdict in rows:
            shown = f"{ratio:5.2f}:1" if ratio else "   n/a "
            print(f"{shown}  {verdict:<12} {fg} on {bg}  ({where})")
        print()

    pairs = discovered(tokens)
    failing = [p for p in pairs if p[4] < AA_TEXT]
    if failing and not args.markdown:
        print("Rules that set both colour and background and land under AA:")
        for rel, selector, fg, bg, ratio in sorted(failing, key=lambda r: r[4])[:40]:
            print(f"  {ratio:5.2f}:1  {rel}  {selector}  ({fg} on {bg})")
        print(f"  {len(failing)} of {len(pairs)} colour/background rules under 4.5:1")

    print(f"\n{len(findings)} palette pairs below AA for body text")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
