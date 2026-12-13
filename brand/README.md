# HunarLink brand assets

Everything here is generated or derived from the artwork the site already
ships. Nothing is a redraw — the mark is the one `app/tools/make_logo.py`
traced into `img/brand/logo.svg`, and the wordmark is the real Cormorant
Garamond 600 that `.brand-title` uses, shaped and outlined rather than typed.

## Files

| File | Use |
| --- | --- |
| `png/hunarlink-logo.png` | primary lockup: mark + wordmark, transparent, 2400 px |
| `png/hunarlink-logo-light.png` | same lockup on `--color-ivory` (#F7F5EE) |
| `png/hunarlink-logo-dark.png` | cream wordmark + lightened mark on forest |
| `png/hunarlink-logo-stacked.png` | mark over wordmark, transparent, for square-ish slots |
| `png/hunarlink-wordmark.png` | wordmark alone, transparent |
| `png/hunarlink-mark-1024.png` | the interlock mark alone, transparent, gradients intact |
| `png/hunarlink-mark-512.png` | same at 512 px |
| `png/hunarlink-app-icon-1024.png` | forest tile with the mark inside the maskable safe area |
| `favicon-32/48/180/192/512.png` | tab and home-screen icons used by `index.html` |
| `../img/brand/logo.svg`, `logo-mono.svg` | vector source the app renders |

## Colours

Taken from `app/src/styles/design-tokens.css`, not eyeballed:

- forest `#112A20` — `--color-primary-900`, wordmark + app-icon tile
- deep forest `#0B1E16` — `--color-primary-950`
- ivory `#F7F5EE` — `--color-ivory`, the wordmark on dark
- gold `#B68D2C` — `--color-accent-600` (the mark's own gradient runs
  `#F2D98A → #D9AE4A → #B8871F` from `logo.svg`)

## Rules of thumb

- Keep clear space around the lockup equal to the width of the mark's top-left
  green block. Nothing should crowd it.
- Use the light lockup on ivory/white, the dark lockup on forest. Do not put the
  forest wordmark on the gold colour, or the gradient mark on a mid-tone — the
  gold band disappears.
- Below roughly 120 px wide, use `hunarlink-mark-512.png` and set the name in
  live text instead of the lockup: the serifs on the wordmark clog at that size.
- The app icon is a maskable 1024 px tile: the mark sits inside the middle 64%,
  so circular and squircle crops never clip it.

## Rebuilding

```bash
npm i --prefix /tmp/sharpy sharp
pip install fonttools uharfbuzz --break-system-packages
python3 brand/src/build_logo_png.py
```

`SHARP_CWD` points at wherever `sharp` is installed. If `img/brand/logo.svg`
is ever re-traced, rerun this and the PNGs follow it automatically.
