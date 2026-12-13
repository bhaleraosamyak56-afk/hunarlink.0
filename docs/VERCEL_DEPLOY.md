# Deploying to Vercel

The repository is built for two hosts at once: GitHub Pages serves it from
`/hunarlink.0/`, Vercel serves it from `/`. `app/vite.config.js` picks the right
base by itself — when Vercel builds, it sets `VERCEL=1` and the build switches
to a root base and writes to `dist/`. Nothing has to be toggled by hand, and a
`VITE_BASE` environment variable overrides the prefix if you ever need to.

## Project settings

`vercel.json` at the repository root carries everything, so the dashboard can
stay on defaults:

| Setting | Value |
| --- | --- |
Two variants ship, because the Vercel projects here do not agree on their Root
Directory. Whichever you have, the file matching it takes effect:

| Project Root Directory | Config used | Build Command | Output Directory |
| --- | --- | --- | --- |
| repository root (empty) | `/vercel.json` | `npm --prefix app run build` | `app/dist` |
| `app` | `/app/vercel.json` | `npm run build` | `dist` |

Framework preset: **none** — the build is a static Vite SPA. The Vite config
writes to `app/dist` when it sees `VERCEL=1`, which satisfies both cases: an
output directory outside the project root is rejected by Vercel, and that is
what a repo-root project pointing at `../dist` would ask for.

Note that this is different from the Pages flow, which runs
`npm run build:root --prefix app` and copies `dist/` to the repository root with
`tools/sync_build.py`. `sync_build.py` detects a Vercel-built `dist/` (no
`/hunarlink.0/` prefix) and refuses to copy `index.html` over the Pages root, so
running it after a Vercel build cannot break the Pages site.

## Routing

`vercel.json` rewrites any extensionless path to `/index.html` so the React
router owns deep links such as `/artisans` or `/category/pashmina`. Real files
(`/assets/*`, `/brand/*`, `/img/*`, `/fonts/*`, `*.html`, the sitemap) are served
as-is, which matters for `/googlece0dcc83823a3c4b.html` — the Search Console
proof must come back 200, not the SPA shell.

## Search Console verification

The proof file lives in `app/public/googlece0dcc83823a3c4b.html`, so every build
emits it at the site root. Two things stop verification from working even when
the file is present:

1. **Verify the production URL/domain, not a deployment URL.** Addresses like
   `hunarlink-0-duhus3ak5-hunar-link.vercel.app` are immutable per-deployment
   aliases; a new deploy makes a new one, and the property you verified is left
   pointing at an old build. Use the project's production alias
   (`hunarlink-0-hunar-link.vercel.app`) or a custom domain.
2. **Turn off Deployment Protection for whatever host Google fetches.**
   Vercel's *Vercel Authentication* setting answers every request with a login
   page, so Googlebot receives a 401 and verification fails no matter what the
   file contains. Preview deployments with protection on are not verifiable
   properties; the production domain should be public.

The homepage also carries `<meta name="google-site-verification">` as an
alternative, but only one method is needed. If the token changes, update both
the file name/content and the meta tag together.

## SEO files: origin is configurable

`sitemap.xml` and `robots.txt` are generated with **absolute** URLs. Every
`<loc>` must be fully qualified or the sitemap is invalid, and the `Sitemap:`
line in robots.txt must be absolute too. The origin comes from
`VITE_SITE_ORIGIN` (default `https://hunarlink.in`):

```bash
# in the Vercel project's Environment Variables once a domain is live
VITE_SITE_ORIGIN=https://hunarlink.in
```

Until the default domain actually serves the site, Google is being pointed at
an origin that does not resolve yet. Submitting the sitemap in Search Console
before that will fail with "couldn't fetch"; set this variable to the live host
if you want to submit now, then switch it when the domain is attached.
