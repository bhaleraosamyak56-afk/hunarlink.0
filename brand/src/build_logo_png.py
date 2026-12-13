#!/usr/bin/env python3
"""Build the HunarLink logo lockups and render them to PNG.

Why this exists
---------------
The app and the favicons use `img/brand/logo.svg` -- the interlock mark that
`app/tools/make_logo.py` traced from the original artwork. That file is the
mark only; "HunarLink" on screen is live text sitting next to it in the header.
Anywhere a single flat PNG is needed -- a deck, an invoice, a partner press kit,
a WhatsApp profile picture -- there was nothing to hand out. This produces it.

The mark is not re-drawn or re-traced here: the two paths are read out of
`img/brand/logo.svg` verbatim, so the PNGs and the SVG can never drift apart.
Only the wordmark is generated, by shaping "HunarLink" with HarfBuzz in the same
Cormorant Garamond 600 the site uses for `.brand-title`, and outlining the glyphs
so the PNG needs no font installed on the viewer's machine.

Palette comes from `app/src/styles/design-tokens.css` (`--color-primary-900`,
`--color-ivory`) plus the gold stops already baked into logo.svg.

Outputs (brand/png/)
    hunarlink-logo.png            mark + wordmark, transparent, 2400px wide
    hunarlink-logo-light.png      same on the ivory page colour
    hunarlink-logo-dark.png       mark + wordmark, cream on forest
    hunarlink-logo-stacked.png    mark over wordmark, transparent
    hunarlink-wordmark.png        wordmark only, transparent
    hunarlink-mark-1024.png       mark only, transparent
    hunarlink-mark-512.png        mark only, transparent
    hunarlink-app-icon-1024.png   1024px forest tile, gold + cream mark

Needs `sharp` for rasterising (set SHARP_CWD to the directory it is installed
in; it defaults to /tmp/sharpy). Run from the repo root:
    npm i --prefix /tmp/sharpy sharp
    pip install fonttools uharfbuzz --break-system-packages
    python3 brand/src/build_logo_png.py
"""
from __future__ import annotations

import os
import re
import subprocess
import tempfile

import uharfbuzz as hb
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SVG = os.path.join(ROOT, "img", "brand", "logo.svg")
FONT = os.path.join(ROOT, "fonts", "CormorantGaramond-600-normal-latin.woff2")
OUT = os.path.join(ROOT, "brand", "png")
SHARP_CWD = os.environ.get("SHARP_CWD", "/tmp/sharpy")

# design-tokens.css
FOREST = "#112A20"
IVORY = "#F7F5EE"
GOLD_LIGHT = "#F2D98A"
WORD = "HunarLink"
CAP = 625  # Cormorant Garamond sCapHeight, per 1000 upm


class Mark:
    """The traced mark, read straight out of the SVG the app ships."""

    def __init__(self):
        svg = open(SVG, encoding="utf-8").read()
        vb = re.search(r'viewBox="0 0 ([\d.]+) ([\d.]+)"', svg)
        self.w, self.h = float(vb.group(1)), float(vb.group(2))
        paths = re.findall(r'<path d="([^"]+)"', svg)
        if len(paths) != 2:
            raise SystemExit("logo.svg: expected 2 paths, found %d" % len(paths))
        self.gold, self.green = paths
        grads = re.findall(r"<linearGradient.*?</linearGradient>", svg, re.S)
        self.grad_defs = "<defs>%s%s</defs>" % (grads[0], grads[1])

    def layered(self, gold, green):
        """Gold painted under the green interlock: the stacking the original
        artwork uses wherever the two bands cross."""
        return (
            '<g fill="%s"><path d="%s"/></g>'
            '<g fill="%s" opacity="0.97"><path d="%s"/></g>'
            % (gold, self.gold, green, self.green)
        )

    def sheen(self):
        return (
            '<g fill="url(#hg)"><path d="%s"/></g>'
            '<g fill="url(#hd)" opacity="0.97"><path d="%s"/></g>'
            % (self.gold, self.green)
        )


class Offset:
    """Pen that shifts every point, so each shaped glyph lands in one path."""

    def __init__(self, pen, dx, dy):
        self.pen, self.dx, self.dy = pen, dx, dy

    def _p(self, p):
        return (p[0] + self.dx, p[1] + self.dy)

    def moveTo(self, p):
        self.pen.moveTo(self._p(p))

    def lineTo(self, p):
        self.pen.lineTo(self._p(p))

    def curveTo(self, *ps):
        self.pen.curveTo(*[self._p(p) for p in ps])

    def qCurveTo(self, *ps):
        self.pen.qCurveTo(*[self._p(p) for p in ps])

    def closePath(self):
        self.pen.closePath()

    def endPath(self):
        self.pen.endPath()

    def addComponent(self, name, transform):
        pass


def wordmark(weight=600):
    """Outline HunarLink. Returns (path_d, advance_width) in font units.

    Shaping goes through HarfBuzz rather than plain fontTools glyph walking, so
    the kerning pairs ('Hu', 'na', 'Li', 'nk') are applied the way the browser
    applies them. Penning glyphs without kerning is what makes hand-built
    wordmarks look loose.
    """
    inst = instancer.instantiateVariableFont(TTFont(FONT), {"wght": weight})
    tmp = os.path.join(tempfile.gettempdir(), "hunarlink-wordmark.ttf")
    inst.flavor = None  # else it writes WOFF2 and HarfBuzz sees no sfnt tables
    inst.save(tmp)

    font = hb.Font(hb.Face(hb.Blob.from_file_path(tmp)))
    buf = hb.Buffer()
    buf.add_str(WORD)
    buf.guess_segment_properties()
    hb.shape(font, buf, {})

    gs = inst.getGlyphSet()
    x = 0
    parts = []
    for info, pos in zip(buf.glyph_infos, buf.glyph_positions):
        pen = SVGPathPen(gs)
        gs[inst.getGlyphName(info.codepoint)].draw(
            Offset(pen, x + pos.x_offset, pos.y_offset)
        )
        parts.append(pen.getCommands())
        x += pos.x_advance
    return " ".join(parts), x


def doc(w, h, body, defs=""):
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="%.4f" height="%.4f" '
        'viewBox="0 0 %.4f %.4f">%s%s</svg>' % (w, h, w, h, defs, body)
    )


def word_group(paint, x, baseline, scale, path):
    """Glyph outlines come out of the font in y-up font units, so the group
    flips y and the baseline lands where the caller asked for it (y-down)."""
    return (
        '<g transform="translate(%.3f %.3f) scale(%.6f -%.6f)">'
        '<path fill="%s" d="%s"/></g>' % (x, baseline, scale, scale, paint, path)
    )


def horizontal(mark, word_paint, gold=None, green=None):
    """Mark left, wordmark right.

    The wordmark is sized so its cap height is 62% of the mark's height: the
    traced mark is tall and airy, and matching cap-to-cap makes the lockup sit
    level instead of the text floating in the middle of a tall canvas.

    `gold`/`green` left as None keeps the mark's own gradients, which is what
    the light lockups want; the dark one passes flat stops because the deep
    gold and forest both disappear against #112A20.
    """
    wp, wadv = wordmark()
    word_scale = (mark.h * 0.62) / CAP
    gap = mark.h * 0.14
    wm_w = wadv * word_scale
    W = mark.w + gap + wm_w
    H = mark.h
    body = mark.layered(gold, green) if gold else mark.sheen()
    body += word_group(word_paint, mark.w + gap, H / 2 + (CAP * word_scale) / 2,
                       word_scale, wp)
    return W, H, body


def stacked(mark, word_paint, gold=None, green=None):
    mark_h = 1000.0
    s = mark_h / mark.h
    mark_w = mark.w * s
    word_scale = 0.4
    wp, wadv = wordmark()
    wm_w = wadv * word_scale
    W = max(mark_w, wm_w)
    gap = mark_h * 0.1
    H = mark_h + gap + CAP * word_scale
    body = '<g transform="translate(%.3f 0) scale(%.6f)">%s</g>' % (
        (W - mark_w) / 2,
        s,
        mark.layered(gold, green) if gold else mark.sheen(),
    )
    body += word_group(word_paint, (W - wm_w) / 2,
                       mark_h + gap + CAP * word_scale, word_scale, wp)
    return W, H, body


def render(name, svg_text, width, background=None, outdir=OUT, height=None):
    """Rasterise with sharp (librsvg inside), keeping alpha."""
    os.makedirs(outdir, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", suffix=".svg", delete=False) as fh:
        fh.write(svg_text)
        tmp = fh.name
    dst = os.path.join(outdir, name)
    bg = background or {"r": 0, "g": 0, "b": 0, "alpha": 0}
    js = (
        "const sharp=require('sharp');"
        "sharp(%r,{limitInputPixels:false})"
        ".resize({width:%d%s,fit:'contain',background:%r})"
        ".png({compressionLevel:9}).toFile(%r).then(()=>0);"
        % (tmp, width, (",height:%d" % height) if height else "", bg, dst)
    )
    try:
        subprocess.run(
            ["node", "-e", js], check=True, cwd=SHARP_CWD,
            stdout=subprocess.DEVNULL,
        )
    finally:
        os.unlink(tmp)
    print("  %-32s %5dpx  %8d B" % (name, width, os.path.getsize(dst)))


def main():
    mark = Mark()
    print("mark %.0f x %.0f" % (mark.w, mark.h))

    # 1. mark only, gradients intact -- identical to what the app renders
    render("hunarlink-mark-1024.png", doc(mark.w, mark.h, mark.sheen(), mark.grad_defs), 1024)
    render("hunarlink-mark-512.png", doc(mark.w, mark.h, mark.sheen(), mark.grad_defs), 512)

    # 2. primary lockup -- the mark keeps its own sheen, the wordmark is a
    #    flat forest so the type stays crisp at small sizes and in print.
    W, H, body = horizontal(mark, FOREST, None, None)
    render("hunarlink-logo.png", doc(W, H, body, mark.grad_defs), 2400)
    render("hunarlink-logo-light.png", doc(W, H, body, mark.grad_defs), 2400,
           background={"r": 0xF7, "g": 0xF5, "b": 0xEE, "alpha": 1})

    Wd, Hd, bodyd = horizontal(mark, IVORY, GOLD_LIGHT, "#4A8C6C")
    render("hunarlink-logo-dark.png", doc(Wd, Hd, bodyd), 2400,
           background={"r": 0x11, "g": 0x2A, "b": 0x20, "alpha": 1})

    # 3. stacked lockup, for square-ish placements
    Ws, Hs, bodys = stacked(mark, FOREST)
    render("hunarlink-logo-stacked.png",
           doc(Ws, Hs, bodys, mark.grad_defs), 1600)

    # 4. wordmark alone
    wp, wadv = wordmark()
    render("hunarlink-wordmark.png",
           doc(wadv, 1000, word_group(FOREST, 0, 924, 1.0, wp)), 2400)

    # 5. app icon: forest tile with the mark inside the 80% maskable safe area
    pad = 1024 * 0.18
    s = (1024 - 2 * pad) / mark.w
    icon = doc(
        1024, 1024,
        '<rect width="1024" height="1024" fill="%s"/>'
        '<g transform="translate(%.2f %.2f) scale(%.6f)">%s</g>'
        % (
            FOREST, pad, (1024 - mark.h * s) / 2, s,
            mark.layered(GOLD_LIGHT, IVORY),
        ),
    )
    render("hunarlink-app-icon-1024.png", icon, 1024,
           background={"r": 0x11, "g": 0x2A, "b": 0x20, "alpha": 1})



if __name__ == "__main__":
    main()
