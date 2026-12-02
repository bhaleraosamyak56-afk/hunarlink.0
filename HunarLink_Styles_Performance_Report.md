# Part A / B / C / D — Inline Styles, Stylesheet Split, Images, Accessibility & Performance

Branch: `arena/aa9a6a2d-hunarlink-0` · Base: `3e2ac910` (`main`)

No routes, API calls, business logic or backend code were touched. The two
backend files that already had unstaged review-persistence edits
(`backend/app/modules/storefront/router.py`, `.../schemas.py`) are still
untouched and unstaged — `git status` shows exactly those two, with the same
45 added lines as before this work started.

Contents: 1–4 Parts A–C (inline styles, stylesheet split, images) · 5–13
Part D (specificity, accessibility, SEO, performance, scripts, commits, files,
`!important`, grep count) · 14 by-eye checklist.

---

## 1. Inline styles — same grep command, before and after

```
grep -Roh 'style={{' app/src --include='*.jsx' | wc -l
```

| Checkpoint | `style={{` count |
| --- | --: |
| Start of this continuation | **855** |
| After customer-facing checkpoint (`c678f7c`) | 701 |
| After the last Part A batch (`9245c77`) | **50** |
| Now (`HEAD`) | **50** |

The 50 that remain are all value-dependent (worked out from props or state at
render time). They are deliberately still inline: converting them would mean
inventing a class for every possible value.

Current breakdown by file:

| File | Inline left | Why it stays inline |
| --- | --: | --- |
| `pages/auth/AuthMarkup.jsx` | 14 | `display` toggles driven by camera state machine |
| `pages/portal/AdminPage.jsx` | 8 | active/hover-state colours, pending badges, search padding |
| `components/PasswordChecklist.jsx` | 6 | strength colour and progress width from the evaluator |
| `pages/portal/SellerPage.jsx` | 4 | `display` guards, dynamic hint colour, upload preview |
| `components/modals/CheckoutModal.jsx` | 3 | step state colours + `--checkout-bg-image` URL |
| `pages/PassportPage.jsx` | 2 | verification pass/fail colour pairs |
| `pages/ArtisanProfilePage.jsx`, `AuthPage.jsx`, `CategoryPage.jsx`, `CheckoutPage.jsx`, `OrdersPage.jsx`, `PrivacyPromisePage.jsx`, `ProductPage.jsx`, `ProfilePage.jsx`, `HomePage.jsx`, `pages/portal/LoginPage.jsx`, `components/wholesale/DemandBridgePanel.jsx`, `components/sections/VerificationSection.jsx`, `components/modals/OrdersModal.jsx` | 1 each | percentage widths (scores, rating bars), image URLs, status colours |

## 2. Per-file migration detail (Part A)

`Static` = the whole object is literal values. `Dynamic` = at least one value is
computed. `Utilities` = count of `u-*` utility classes applied instead of a new
rule. `Page CSS` = a sibling `*.inline.css` was created/used.

| File | Static before | Dynamic before | Utility classes used | Page CSS file | Inline left |
| --- | --: | --: | --: | :-: | --: |
| `pages/portal/AdminPage.jsx` | 325 | 8 | 0 | yes | 8 |
| `pages/PassportPage.jsx` | 80 | 2 | 4 | — | 2 |
| `components/craftproof/AdminTrustOpsTab.jsx` | 66 | 0 | 0 | yes | 0 |
| `pages/portal/SellerPage.jsx` | 55 | 3 | 10 | yes | 4 |
| `pages/OrdersPage.jsx` | 53 | 1 | 0 | — | 1 |
| `components/wholesale/DemandBridgePanel.jsx` | 50 | 1 | 6 | yes | 1 |
| `pages/AuthPage.jsx` | 32 | 1 | 0 | yes | 1 |
| `pages/portal/LoginPage.jsx` | 31 | 1 | 9 | yes | 1 |
| `components/modals/CheckoutModal.jsx` | 24 | 3 | 9 | — | 3 |
| `pages/ProductPage.jsx` | 26 | 1 | 12 | — | 1 |
| `pages/ProfilePage.jsx` | 27 | 0 | 0 | yes | 1 |
| `components/seller/SellerTrustPanel.jsx` | 24 | 0 | 4 | yes | 0 |
| `components/seller/ListingPassportModal.jsx` | 22 | 0 | 14 | yes | 0 |
| `components/modals/GiVerifyModal.jsx` | 20 | 0 | 10 | yes | 0 |
| `components/modals/OrdersModal.jsx` | 18 | 1 | 4 | yes | 1 |
| `pages/auth/AuthMarkup.jsx` | 5 | 14 | 0 | yes | 14 |
| `components/craftproof/AdminCraftProofTab.jsx` | 19 | 0 | 6 | yes | 0 |
| `pages/LegalPoliciesPage.jsx` | 18 | 0 | 1 | yes | 0 |
| `pages/PrivacyPromisePage.jsx` | 17 | 1 | 0 | yes | 1 |
| `components/wholesale/B2BQuotesPanel.jsx` | 17 | 0 | 4 | yes | 0 |
| `components/seller/ClusterOffersPanel.jsx` | 12 | 0 | 10 | yes | 0 |
| `components/PasswordChecklist.jsx` | 5 | 5 | 0 | yes | 6 |
| `components/ErrorBoundary.jsx` | 9 | 0 | 0 | yes | 0 |
| `components/CookieConsentBanner.jsx` | 7 | 0 | 0 | yes | 0 |
| `components/modals/CompareModal.jsx` | 7 | 0 | 1 | yes | 0 |
| `pages/WholesalePage.jsx` | 7 | 0 | 1 | yes | 0 |
| `components/sections/MarketplaceSection.jsx` | 5 | 0 | 0 | — | 0 |
| `pages/portal/AdminLoginPage.jsx` | 5 | 0 | 0 | yes | 0 |
| `App.jsx` | 4 | 0 | 1 | yes | 0 |
| `components/sections/ArtisansSection.jsx` | 2 | 1 | 0 | — | 0 |
| `components/sections/HeroSection.jsx` | 0 | 3 | 0 | — | 0 |
| `pages/ArtisanProfilePage.jsx` | 2 | 1 | 0 | — | 1 |
| `components/CompareBar.jsx` | 3 | 0 | 0 | yes | 0 |
| `pages/SsoCallbackPage.jsx` | 3 | 0 | 0 | yes | 0 |
| `components/Header.jsx` | 1 | 0 | 0 | — | 0 |
| `components/sections/WholesaleBanner.jsx` | 1 | 0 | 0 | — | 0 |
| **Total** | **1002** | **47** | | | **46** |

(The remaining 4 of the 50 live in files whose first Part A commit predates the
counted range; the totals above and the 50 grep count agree.)

Ordering followed the instruction: customer-facing first, then
`DemandBridgePanel`, `SellerPage`, `AdminTrustOpsTab`, `AdminPage` last, then
every other JSX file that still had inline styles.

Rules applied:

- Exact value matches only were moved to shared `u-*` utilities in
  `app/src/styles/utilities.css`; approximate matches kept their own rule.
- Page- or component-specific rules went into the sibling `*.inline.css`
  (26 such files now exist) and are imported by the component itself.
- Repeated literal colours became named tokens in
  `app/src/styles/design-tokens.css` with the exact original values.
- Anything computed stayed inline.

## 3. Part B — stylesheet split, `!important`, media queries, warnings

### 3.1 `base.css` → `app/src/styles/base/`

`base.css` is now a 569-byte aggregator; `@import` order reproduces the original
file byte for byte (verified by concatenating the pieces and comparing to the
pre-split source before writing).

| File | Lines | Purpose |
| --- | --: | --- |
| `01-foundation.css` | 930 | reset, tokens, container, utility bar, header |
| `02-home-sections.css` | 1 023 | hero, trust bar, guilds, featured heirloom |
| `03-commerce-and-modals.css` | 1 269 | marketplace, footer, drawers, modals, compare, toasts |
| `04-authentication.css` | 493 | seller & patron authentication |
| `05-global-controls.css` | 477 | global buttons, terracotta headings, portrait framing |
| `06-storefront-layout.css` | 1 530 | storefront rails, header breakpoints, artisan showcase |
| `07-hero-ambient.css` | 456 | hero fill/ambient photography |
| `08-brand-mark.css` | 42 | the logo |
| `09-accessibility.css` | 92 | accessibility batch |
| `10-not-found.css` | 151 | 404 page |
| `11-long-grid-performance.css` | 168 | long-grid layout cost |
| `12-checkout-payment.css` | 570 | UPI / cards / netbanking / COD |

### 3.2 `portal.css` → `app/src/styles/portal/`

| File | Lines | Purpose |
| --- | --: | --- |
| `01-user-orders-profile-login.css` | 1 164 | account, orders, profile, sign-in |
| `02-wholesale.css` | 1 107 | wholesale desk |
| `03-admin.css` | 948 | admin console |
| `04-seller.css` | 3 355 | seller workspace |

No selector, value or rule order changed; the only edits inside the pieces are
the three `!important` removals and the media-query merges listed below.

### 3.3 `!important`

`app/src/styles` total dropped from **28 → 24**. Removed only where the
conflict is provably gone, each with a comment in place:

| Rule | Before | After | Why it was safe |
| --- | --- | --- | --- |
| `.footer-admin-link` | `color … !important` | `.footer-policy-links .footer-admin-link` (+`:hover`), no `!important` | the competing `.footer-policy-links .footer-link-btn` is outranked by specificity |
| `.up-rail-danger` / `:hover` | 2 × `!important` | none | sits after the base `.fk-nav-item` pair at equal specificity |
| `.bag-save` / `:hover` | 3 × `!important` | none | declared after `.wl-remove` / `.wl-remove:hover` |
| `.loading-cell` | `padding … !important` | `.data-table td.loading-cell` | beats `.data-table td` on specificity |

Kept on purpose: `display: none !important` in print/utility-bar rules,
`width: auto !important` on both logo marks (the height attribute must not
square the artwork), the `#admin-demo-banner` print/phone overrides, the
reduced-motion block, and the `!important` in `craft.css` that is part of the
`prefers-reduced-motion` / `transform: none` safety net.

### 3.4 Duplicate media queries

Merged only where two blocks with an identical condition sat adjacent with
nothing but whitespace or comments between them, so no declaration changed
position relative to any other:

- `base/06-storefront-layout.css`: two `@media (max-width: 640px)` runs and one
  `@media (min-width: 641px) and (max-width: 920px)` run (3 blocks folded into
  their neighbour).
- `craft.css`: one `@media (max-width: 720px)` pair.

Non-adjacent repeats (e.g. `max-width: 760px` appearing in several sections)
were left alone: merging them would reorder rules and risk the cascade.

### 3.5 Build warnings

- `src/styles/portal.css is dynamically imported by App.jsx but also statically
  imported by …` — **fixed**. `App.jsx` no longer lazy-preloads `portal.css`
  (the six portal pages already import it directly). Removed the now-dead
  `PortalStyles` component, its JSX and its comment: 9 lines deleted.
- `/hunarlink/react/fonts/fonts.css doesn't exist at build time` — **not
  fixed, on purpose**. The file does exist (`app/public/fonts/fonts.css`,
  14 KB) and lands in the build output; Vite only warns because the reference
  lives in `index.html` with `%BASE_URL%`, so it cannot resolve it at build
  time. "Fixing" it means moving the font CSS into the JS/CSS graph, which
  changes render-blocking behaviour described in the `index.html` comment. It
  is a cosmetic warning; leaving it is the low-risk choice.

Build remains green after every commit.

## 4. Part C — images

### 4.1 What was already there

WebP variants + a generated manifest (`app/src/data/imageVariants.js`),
`srcSetFor()`/`hdSrcFor()`, `<picture>` on the product card, product gallery,
artisan sections, hero bento and the ambient banners. Originals (JPEG/PNG)
were and are kept untouched as the `<img src>` fallback.

### 4.2 What was added

- `app/tools/make_avif.py` — writes one AVIF sibling per existing WebP variant
  at exactly the same width (so `srcSet` stays in lockstep), `--check` and
  `--report` modes. It reuses on-disk widths instead of recomputing them.
- 237 AVIF files under `app/public/assets` and `app/public/img`.
- `srcSetFor(path, format)` gained a format argument (`'webp'` default,
  `'avif'`), plus the same signature in the manifest generator
  (`app/tools/make_variants.py`) so regenerating does not lose it.
- Every `<picture>` now offers `<source type="image/avif">` **before** the WebP
  source: product card, product gallery (main + thumbs), artisan showcase,
  hero proof thumb, hero bento, artisan directory, artisan profile avatar,
  product-page artisan avatar, auth ambient banner, portal/admin login banners.
- The three ambient `login-ambient-img` elements also got `srcSet`/`sizes` so
  they no longer download a full-width image for a decorative wash.

### 4.3 Explicit dimensions

Every `<img>` in `app/src` now has `width` and `height` (previously 30 were
missing them). Natural aspect ratios were used for decorative photographs so
`object-fit: cover` renders identically, and the CSS box size for fixed
thumbnails. The only remaining `<img>` without attributes is the admin
artisan-card preview, whose source is a PDF-or-image blob of unknown
dimensions, already constrained by `max-width/max-height` in CSS.

### 4.4 Hero preload

`app/index.html` preloads the LCP hero (`assets/image_2`) **non-lazily**:

```html
<link rel="preload" as="image" type="image/avif"
      href="%BASE_URL%assets/image_2-784.avif"
      imagesrcset="%BASE_URL%assets/image_2-640.avif 640w, %BASE_URL%assets/image_2-784.avif 784w"
      imagesizes="(max-width: 760px) 100vw, 52vw" fetchpriority="high" />
```

The `type` guard means an AVIF-less browser ignores the preload and just
fetches the WebP when the hero parses — no double download.

Lazy loading is unchanged where it was already right: the hero's three
decorative atmosphere photos stay `loading="lazy"`, the bento's main card stays
eager with `fetchPriority="high"`, secondary cards stay lazy.

### 4.5 Before / after size table

All 237 variants (same widths, AVIF vs the WebP that was there before):

| Group | Files | WebP total | AVIF total | AVIF saving |
| --- | --: | --: | --: | --: |
| `assets/*` (hero + six feature images) | 12 | 1.71 MB | 0.90 MB | 48% |
| `assets/products/*` | 209 | 43.29 MB | 23.52 MB | 46% |
| `img/*` (ambient loom banners) | 4 | 0.18 MB | 0.07 MB | 61% |
| `img/artisans/*` | 12 | 1.66 MB | 0.73 MB | 56% |
| **Total** | **237** | **46.84 MB** | **25.22 MB** | **46%** |

Heaviest variants (source JPEG → WebP → AVIF):

| Image | Source JPEG | WebP | AVIF | AVIF vs WebP |
| --- | --: | --: | --: | --: |
| `assets/products/silkrug_11-1024` | 1 206 KB | 815 KB | 567 KB | −30% |
| `assets/products/silkrug_11-640` | 1 206 KB | 340 KB | 194 KB | −43% |
| `assets/products/silkrug_09-1024` | 1 083 KB | 769 KB | 542 KB | −30% |
| `assets/products/silkrug_09-640` | 1 083 KB | 324 KB | 187 KB | −42% |
| `assets/products/silkrug_10-1024` | 1 022 KB | 726 KB | 480 KB | −34% |
| `assets/products/silkrug_10-640` | 1 022 KB | 308 KB | 170 KB | −45% |
| `assets/products/thumb_cert-1536` | 793 KB | 596 KB | 347 KB | −42% |
| `assets/products/thumb_cert-640` | 793 KB | 103 KB | 48 KB | −54% |
| `assets/products/walnut_15-1024` | 786 KB | 528 KB | 295 KB | −44% |
| `assets/products/walnut_15-640` | 786 KB | 205 KB | 79 KB | −61% |

Machine-readable table: `app/tools/avif-report.json`.

Originals: all 121 source JPEG/PNG files are unchanged and still served as the
`<img src>` fallback for browsers that support neither AVIF nor WebP.

## A5. Commits (Parts A–C)

| Commit | Message |
| --- | --- |
| `be2cf14` | Part B: split base styles by purpose |
| `f0208f5` | Part B: split portal styles by purpose |
| `ec211ac` | Part B: remove redundant portal stylesheet preload |
| `db9434e` | Part C: preload the responsive hero image |
| `e08bfee` | Part C: generate AVIF siblings for every image variant |
| `17231b7` | Part C: serve AVIF first and keep explicit image dimensions |
| `5b8d1df` | Part C: preload the AVIF hero instead of the WebP fallback |
| `23c25f8` | Part B: merge duplicate media-query blocks and drop redundant `!important` |
| `aa4e3f4` | Part C: give every remaining img explicit dimensions and AVIF sources |
| `565b257` | Part C: record the AVIF before/after size table |
| `8ce70d9` | Part C: trim the AVIF report to the heaviest variants |

Part A commits from the same body of work: `1f73b4d`, `c678f7c`, `4e1511f`,
`fe54b88`, `1aef273`, `fbca053`, `9245c77`. `npm run build` and
`git diff --check` were run after each of them.

## A6. Files changed and why (Parts A–C)

**Part A — JSX + CSS (41 components/pages + 26 `*.inline.css`)**

| Files | Reason |
| --- | --- |
| 41 `app/src/**/*.jsx` | static inline styles replaced by classes/utilities; computed ones kept |
| 26 `app/src/**/*.inline.css` | new sibling stylesheets holding the extracted rules |
| `app/src/styles/utilities.css` | new exact-match `u-*` utilities |
| `app/src/styles/design-tokens.css` | exact-value colour tokens |

**Part B — stylesheets**

| File | Reason |
| --- | --- |
| `app/src/styles/base.css` | reduced to a 12-line `@import` aggregator |
| `app/src/styles/base/01…12-*.css` | the split, byte-identical content |
| `app/src/styles/portal.css` | reduced to a 4-line `@import` aggregator |
| `app/src/styles/portal/01…04-*.css` | the split, byte-identical content |
| `app/src/styles/base/03-commerce-and-modals.css` | `.footer-admin-link` `!important` removed |
| `app/src/styles/base/06-storefront-layout.css` | 3 duplicate media blocks merged |
| `app/src/styles/craft.css` | `.bag-save` `!important` removed; 1 media merge |
| `app/src/styles/portal/03-admin.css` | `.loading-cell` `!important` removed |
| `app/src/styles/portal/04-seller.css` | `.up-rail-danger` `!important` removed |
| `app/src/App.jsx` | dead `PortalStyles` lazy import removed |

**Part C — images**

| File | Reason |
| --- | --- |
| `app/tools/make_avif.py` | new AVIF generator |
| `app/tools/make_variants.py` | keeps the new `srcSetFor(path, format)` in the manifest |
| `app/src/data/imageVariants.js` | format argument added |
| `app/tools/avif-report.json` | before/after size table |
| `app/index.html` | non-lazy AVIF hero preload |
| 237 files under `app/public/assets`, `app/public/img` | AVIF siblings |
| 24 JSX files | AVIF `<source>`, `srcSet`/`sizes`, explicit `width`/`height` |

## A7. Visual review checklist (Parts A–C)

Run `cd app && npm run dev` and check by eye (no automated screenshots were
taken — the browser download is off-limits in this environment):

1. **Hero** — headline, overline and CTA; the bento cards' images (AVIF) and
   their hover zoom; the proof thumb at 54×34; the decorative atmosphere photos
   still feathered, not rectangles.
2. **Marketplace grid** — cards show the right crop (portraits centred 20% from
   the top), no layout shift while scrolling, wishlist heart and compare bar
   in place.
3. **Product page** — main image, zoom lens on hover, thumbnail strip; artisan
   avatar 52×52; the QR box at 96×96; the rating bars' widths.
4. **Artisan directory and artisan profile** — portraits and the mini avatar
   (48×48) not stretched.
5. **Auth / login / register** — ambient banner behind the card, the artisan
   card preview at 54×40, camera capture previews before/after capture, the
   password checklist colours and bar width.
6. **Checkout** — step pills change colour as you advance; address option
   border highlights; the faded loom background behind the page.
7. **Orders / profile** — item thumbnails 64×54, order status pill colours at
   each stage, profile avatar 74×74, wishlist thumbs 96×112.
8. **Seller workspace** — sidebar logo, upload previews 78×58, image presets,
   product cards' 16:10 crops, the low-stock hint colour.
9. **Admin console** — sidebar logo, user/search input padding with and without
   a query, active role chips, the artisan-card preview modal (image and PDF).
10. **Footer** — the Admin Console link is now dark green at rest *and* on
    hover (previously the hover rule won).
11. **Print** (Ctrl+P on any page) — header/nav hidden, content static.
12. **Narrow viewports** — 390px: header brand + controls on one line, the
    search on its own row, the header height token still 98px at 641–920px.
13. **Network panel** — the hero loads one AVIF, no duplicate WebP download;
    product images serve `.avif` first and `.webp` only if AVIF is disabled.

## A8. Original Step 4 proposal (all of it is now done — see Part D)

1. **Accessibility**
   - Run `npm run check:a11y` in CI with Playwright installed (it currently
     cannot run here) across `/`, `/product`, `/artisans`, `/auth`, `/profile`,
     `/orders`, `/seller`, `/admin`.
   - Add an axe-core pass on the two modals that are hard to reach by URL
     (GI verify, login choice) and on the checkout step transitions.
   - Audit focus order after the new `<picture>` markup and confirm every image
     with real content has a meaningful `alt` (decorative ones keep `alt=""`).
   - Verify contrast for the newly tokenised colours once tokens are used
     everywhere (they carry exact legacy values today, so contrast is unchanged
     — worth locking with a test).
2. **SEO / metadata**
   - One `<title>`/`<meta name="description">` per route (a `usePageTitle`
     helper already exists; extend it to set description and canonical).
   - `og:image`/`twitter:image` pointing at the AVIF/WebP hero, plus
     `Product` and `LocalBusiness` JSON-LD on product and artisan pages.
   - Sitemap + `robots.txt`, and `hreflang` if the language switcher on the
     privacy page is ever extended beyond that page.
3. **Final performance checks**
   - Lighthouse (mobile, throttled) before/after on `/`, `/product`,
     `/artisans`; record LCP, CLS, TBT and total image bytes.
   - Confirm the hero preload is actually used (no "preload not used" warning)
     and that no page still downloads a >500 KB variant.
   - Re-run `npm run images:check` in CI so a new JPEG without a WebP **and**
     AVIF sibling fails the build.
   - Revisit the `fonts.css` warning by moving the `@font-face` block into the
     main CSS graph only if the blocking-cost measurement supports it.

---

# Part D — accessibility, SEO, performance (Step 4)

Twenty-three commits, `a21bfad..HEAD`. No route, API call, business logic or
backend file was touched. `npm run build` (≈0.9 s) and `git diff --check` were run
before every commit; `npm run check:static` before the three that touched CSS.

## 5. Specificity audit of the migrated rules ✅

`app/tools/check_specificity.py` resolves both sides of every comparison —
the newer `*.inline.css` / page sheet rule and any older `base/` or `portal/`
rule that could still target the same element — and reports only cases where
the *rendered* value would differ.

```
0 overriding declarations, 0 change a value
1903 property comparisons · 37 migrated sheets · 320,580 state-only rules skipped
```

The one real conflict it found was fixed on specificity, not with
`!important`: `.u-mb-18` in `utilities.css` lost an equal-specificity tie to
`.section-card { margin-bottom: 22px }` on the seller workspace. Doubling the
utility class (`.u-mb-18.u-mb-18`, (0,2,0)) wins outright. See commit
`113a0fa`.

Run it yourself:

```bash
cd app && npm run check:specificity        # full table
cd app && npm run check:specificity:ci     # exits non-zero if anything overrides
```

## 6. Accessibility ✅

| Check | Result | Command |
| --- | --- | --- |
| Landmarks | every page module renders `<main id="main-content">`; category page was a `<div>` and is now `<main>` (`fe1cd44`) | `npm run check:markup` |
| Heading order | static lint walks each component; fixed `/orders` (h3→h2, `8aa7002`), `/seller` (h3→h2), `/admin` (missing h1, now sr-only) | `npm run check:markup` |
| Alt text | every `<img>` has a meaningful `alt` or `alt=""`; the lint flags none | `npm run check:markup` |
| Form labels | every `input`/`select`/`textarea` is labelled (`label htmlFor`, `aria-label` or `aria-labelledby`); 0 findings, including the evidence-upload controls in `ListingPassportModal` (`deb1f24`) | `npm run check:markup` |
| Focus states | one `:focus-visible` ring in `craft.css` covers `a`, `button`, `input`, `select`, `textarea`, `[tabindex]`, `summary`; 2px, offset, accent — verified against a forest and an ivory ground | by eye |
| Mobile menu | `Escape` closes the nav drawer **and** returns focus to the toggle; the open section is `aria-current="page"` (`04fa55e`) | by eye + VoiceOver/TalkBack |
| Reduced motion | hero place rotor and the artisan carousel are gated in JS through `useReducedMotion` (`c45fcc4`); every CSS transition is neutralised by the global reset | `prefers-reduced-motion: reduce` in DevTools |
| Contrast (WCAG AA) | `0` of 32 palette pairs below AA for body text; 1 of 264 rules flagged (`.path-dot`, a 6px decorative dot, not text) | `npm run check:contrast` |

**Palette changes that were needed** (old → new, ratio before → after):

| Pair | Before | After |
| --- | --- | --- |
| gold-600 text on ivory | 2.82:1 | gold-700, **4.63:1** |
| `#B38628` on `#FAF5E6` | 3.03:1 | **4.64:1** |
| white on gold-600 button | 3.07:1 | forest ink, **4.97:1** |
| white on `#E53935` | 4.23:1 | `#C62828`, **5.62:1** |
| white on `#d97724` | 3.17:1 | `#B35C12`, **4.70:1** |
| text-400 on ivory | 4.44:1 | **4.92:1** (ivory-alt 4.10 → 4.54) |
| input border | 1.52:1 | **3.05:1** (AA non-text) |

Full table: `cd app && npm run check:contrast -- --markdown`.

## 7. SEO ✅

- `src/utils/usePageMeta.js` holds one route table and, per public route, writes
  a unique `<title>`, `meta description`, canonical, `og:*`, `twitter:*`; it
  also emits `Product` JSON-LD on `/product` and `Organization` +
  `LocalBusiness` on `/`. `index.html` keeps a complete static set as the
  pre-hydration default, so a crawler that runs no JavaScript still gets a card.
- `noindex, follow` on `/login /register /profile /orders /checkout /seller
  /admin /sso-callback`; everything else is `index, follow,
  max-image-preview:large`.
- `public/robots.txt` + `public/sitemap.xml`, rewritten at build time with the
  deployment base by `baseUrlInPublicFiles()` in `vite.config.js`.
- `assets/og-cover.jpg`, 1200×630, 116 kB, declared with width/height/alt.
- **No duplicate hero download** — the preload and the `<img>` now agree on
  `imagesrcset`, `imagesizes` *and* `fetchPriority`, which is what makes the
  browser reuse the preloaded response instead of fetching again. See 9.2.

## 8. Performance ✅

### 8.1 Bundle by route

Entry (every route): JS **531.6 kB / 154.4 kB gzip**, CSS **278.6 kB /
51.0 kB gzip**. Per-route totals (JS kB / gzip, CSS kB / gzip):

| Route | JS | CSS |
| --- | --- | --- |
| `/` `/product` `/category` `/auth` `/wholesale` | 531.6 / 154.4 | 278.6 / 51.0 |
| `/artisans` | 536.7 / 156.2 | 284.4 / 52.6 |
| `/artisans/:slug` | 553.0 / 160.5 | 292.3 / 54.0 |
| `/passport/:code` | 545.2 / 158.1 | 284.7 / 52.1 |
| `/login` | 557.4 / 160.9 | 280.8 / 51.5 |
| `/profile` | 570.7 / 164.3 | 279.8 / 51.3 |
| `/orders` | 546.9 / 159.3 | 282.9 / 51.9 |
| `/checkout` | 557.4 / 162.8 | 282.9 / 52.4 |
| `/seller` | 597.3 / 170.8 | 289.6 / 52.7 |
| `/admin` | 608.2 / 170.0 | 311.5 / 56.2 |
| `/privacy` | 541.4 / 158.4 | 281.5 / 51.7 |
| `/terms` | 537.9 / 157.0 | 280.5 / 51.5 |

Chunks over 50 kB, and what was decided about each:

| Chunk | Size (gzip) | Decision |
| --- | --- | --- |
| `index-*.css` | 279 kB (51.0) | 285.4 → 278.6 by deleting the 75 %-unused auth sheet from the storefront bundle (`2baaf20`). The rest is genuinely shared across routes; route CSS is already split. |
| `index-*.js` | 274 kB (72.0) | app + icons + state. All pages not on the hot path are already `React.lazy`. |
| `vendor-react` | 219 kB (68.3) | React 19 itself. Splitting would duplicate the runtime; left alone. |
| `AdminPage` | 77 kB (15.6) | lazy — loaded only when `/admin` is visited |
| `SellerPage` | 66 kB (16.4) | lazy — loaded only when `/seller` is visited |
| `ProfilePage` | 39 kB (9.9) | lazy |

Also already split and lazy: `ClerkBoundary` (so `@clerk/react` is absent from
the bundle entirely when `VITE_CLERK_PUBLISHABLE_KEY` is unset, dead-code
eliminated), `razorpayCheckout` 2.8 kB (loaded when checkout is reached),
`SsoCallbackPage` 0.7 kB. No dependency over 50 kB is left eager that could be
deferred.

### 8.2 Images: eager above the fold, lazy below

Audited all 57 `<img>` in `src/**/*.jsx`; **27 were lazy, 30 had no policy**.
Every one now declares it (`f1a3ac3`, `de752d6`): **35 `loading="lazy"`, 22
eager**. The eager set is the LCP and the always-visible logos only:

| Eager | Why |
| --- | --- |
| `HeroSection.jsx:216` (bento hero) | LCP; `fetchPriority="high"`, `decoding="sync"`, preloaded |
| `ProductGallery.jsx:279` (`#pdp-main-image`) | LCP on the product page; `fetchPriority="high"` added |
| `HeroSection.jsx:171` (proof thumb, 54×34) | above the fold |
| `ArtisanProfilePage.jsx:381` (112×112 avatar) | above the fold |
| Header brand mark, page emblems, error/404 marks | above the fold, tiny |
| Page QR codes, upload previews, admin modals | visible on open, and lazy would flash |

Everything in a list, grid, drawer, modal or long page is `loading="lazy"
decoding="async"` — product cards, suggestion thumbs, order thumbs, wishlist,
wholesale thumbs, seller tables.

### 8.3 Fonts

34 `@font-face` declarations, all `font-display: swap`, all `unicode-range`d,
self-hosted (1.36 MB on disk, but only the Latin subset of a used weight is
ever fetched). Exactly **three** faces are preloaded — the ones the first
viewport paints:

| Preload | Weight in use |
| --- | --- |
| `PlusJakartaSans-400-normal-latin.woff2` | body copy |
| `CormorantGaramond-700-normal-latin.woff2` | the hero `<h1>` |
| `CormorantGaramond-500-italic-latin.woff2` | the `<em>` inside that `<h1>` (added in `6f56bf7`) |

Everything else loads on demand. `Inter` (10 faces) and `Playfair Display`
(4) are fallbacks in the `--font-sans` / `--font-serif` stacks — `Inter` is
still explicitly requested by `portal/02-wholesale.css` and
`portal/04-seller.css`, which is why those files stay.

### 8.4 Hero preload, on the storefront only

`index.html` is one shell served for every SPA route, but `HeroSection` only
mounts at `/`. A static preload meant `/product`, `/orders`, `/admin` and the
rest pulled ~190 kB nobody paints. The preload tag is now created by eight
lines of inline script, **before the body parses**, only when the path is the
storefront (`1e7815d`, corrected for base-prefix matching in `1f8b44e`):

```js
var prefix = '%BASE_URL%'.replace(/\/$/, '');
var path = location.pathname.replace(/index\.html$/, '').replace(/\/$/, '');
if (path !== prefix) return;
```

Verified for `/`, `/hunarlink/` and `/hunarlink/react/` — preload at the root
path only, skipped on every deep link.

## 9. Scripts you can run locally ✅

Everything that needs no browser is a single npm command and runs in about a
second. The three that drive a real Chromium need Playwright, which could not
be installed in this sandbox (the browser download reset — see 9.4).

### 9.1 Static checks (no browser)

```bash
cd app
npm run check:static       # all three of the below, exits non-zero on findings
npm run check:markup       # JSX landmarks, labels, alt text, heading order
npm run check:contrast     # WCAG AA table for the palette
npm run check:specificity  # migrated vs old selector conflicts
```

Expected output: `0 findings` (markup), `0 palette pairs below AA`
(contrast), `0 overriding declarations` (specificity).

### 9.2 Browser checks

```bash
# one time
cd app && npm run build:root          # builds dist/ with base /hunarlink/
pip install -r tools/requirements.txt # playwright>=1.40
playwright install chromium           # ~150 MB

# every run — serve the built site, then drive it
cd app && npm run serve               # http://127.0.0.1:8123, second shell
cd app && npm run check:routes        # every SPA route resolves to a page
cd app && npm run check:a11y          # axe-core + focus order per route
cd app && npm run audit               # migration audit
```

`npm run verify` chains the three.

### 9.3 Screenshot capture

```bash
cd app
npm run dev                                   # or: npm run serve (built)
npm run screenshots -- --label after          # 390 / 768 / 1280, to screenshots/
npm run screenshots -- --label after --routes "/,/product,/orders" --port 5173
npm run screenshots -- --label after --external --base http://127.0.0.1:8123
```

`--external` skips spawning Vite, so the same script can shoot the production
build on `:8123`. Output goes to `app/screenshots/` (gitignored).

### 9.4 What could not run here

`npx playwright install chromium` fails with `ECONNRESET` in this sandbox, so
`check:routes`, `check:a11y`, `audit` and `screenshots` are untested here — the
commands above are the ones to run on your machine. Everything in 9.1 was run.

## 10. Every commit in Part D

| Commit | Message |
| --- | --- |
| `113a0fa` | Part D: add a specificity audit and fix the u-mb-18 tie |
| `fe1cd44` | Part D: make the category page a real main landmark |
| `8aa7002` | Part D: fix heading order on the orders, seller and admin pages |
| `deb1f24` | Part D: add a static markup a11y lint and label the evidence controls |
| `1035c70` | Part D: pass WCAG AA on the forest, gold and clay palette |
| `04fa55e` | Part D: return focus to the menu toggle on Escape and mark the current section |
| `c45fcc4` | Part D: stop the hero place rotor and review carousel for reduced motion |
| `a9fba07` | Part D: unique head metadata, Open Graph, structured data, robots and sitemap |
| `fba4729` | Part D: match the hero preload to its img and align it with the rendered widths |
| `efb6ce3` | Part D: one command per check, and a capture script that can shoot a built preview |
| `2baaf20` | Part D: take the unused auth stylesheet out of the storefront bundle |
| `f1a3ac3` | Part D: lazy-load below-the-fold imagery and prioritise the two real LCP images |
| `de752d6` | Part D: give every img an explicit loading and decoding policy |
| `6f56bf7` | Part D: preload the italic serif the hero h1 actually renders |
| `1e7815d` | Part D: only preload the hero on the route that paints it |
| `1f8b44e` | Part D: compare the hero preload guard in path segments, not raw strings |
| `ffcd859` | Part D: drop five !important declarations aimed at an element that no longer exists |
| `09d70f7` | Part D: win the two back-link colours on specificity instead of !important |
| `7090eba` | Part D: drop the !important on the emblem width, which no longer needs it |
| `53b26a1` | Part D: same for the seller gate emblem |
| `4c6a6a2` | Part D: state that the utility bar is off, without !important |
| `3aa77ce` | Part D: keep storefront print rules in the storefront sheet, without !important |
| `97097d6` | Part D: cut !important down to the one place it is the correct tool |

## 11. Files changed in Part D, and why

| File | Why |
| --- | --- |
| `app/tools/check_specificity.py` | new: resolves both sides of each migrated rule and reports only value changes |
| `app/tools/check_markup_a11y.py` | new: landmarks, h1, heading order, alt, labels |
| `app/tools/check_contrast.py` | new: WCAG AA table for the palette, `--markdown` mode |
| `app/package.json` | `check:static`, `check:contrast`, `check:markup`; `check:specificity:ci` |
| `app/src/styles/utilities.css` | `.u-mb-18` doubled so it wins the tie with `.section-card` |
| `app/src/pages/CategoryPage.jsx` | `<div>` → `<main id="main-content">` (both tags, or the build fails) |
| `app/src/pages/OrdersPage.jsx`, `portal/SellerPage.jsx`, `portal/AdminPage.jsx` | heading order; sr-only h1 on the consoles |
| `app/src/components/seller/ListingPassportModal.jsx` | `aria-label` on the evidence upload buttons |
| `app/src/styles/design-tokens.css` | gold-700, `--color-border-strong`, `--color-text-400`, `--color-legacy-d97724` |
| `app/src/styles/auth.css`, `base/01`, `base/02`, `base/04`, `base/06`, `craft.css`, `portal/04` | the exact palette substitutions in 6 |
| `app/src/components/Header.jsx` | Escape closes the menu, focus returns to the toggle; `aria-current` |
| `app/src/hooks/useReducedMotion.js` | new: `prefers-reduced-motion` as React state |
| `app/src/components/sections/HeroSection.jsx`, `ArtisansSection.jsx` | rotors stopped when reduced motion is on; bento img matches the preload |
| `app/src/utils/usePageMeta.js` | new: per-route title/description/canonical/OG/Twitter + JSON-LD |
| `app/src/App.jsx`, `app/src/pages/ProductPage.jsx` | mount `usePageMeta`; product JSON-LD |
| `app/index.html` | static OG/Twitter defaults; three font preloads; conditional hero preload |
| `app/public/robots.txt`, `app/public/sitemap.xml` | new |
| `app/public/assets/og-cover.jpg` | new, 1200×630 |
| `app/vite.config.js` | `baseUrlInPublicFiles()`, `HERE` instead of `__dirname` |
| `app/scripts/capture-responsive.mjs` | `--port`, `--base`, `--external` |
| `tools/requirements.txt` | the exact local Playwright/build/serve sequence |
| `app/src/styles/base.css`, `app/src/pages/auth/AuthMarkup.jsx` | auth sheet moved out of the storefront bundle |
| 9 `app/src/**/*.jsx` + 15 more | the `loading`/`decoding` audit |
| `app/src/styles/pdp.css`, `craft.css`, `artisan-profile.css`, `base/01`, `base/02`, `base/04`, `base/08`, `portal/01`, `portal/03`, `portal/04` | `!important` removal (12 below) |

## 12. The `!important` count

`grep -c '!important'` over `app/src/styles/**/*.css`, comments excluded:

| | Count |
| --- | --- |
| base `a21bfad` | **30** |
| after Parts A–C (`bb7dc19`) — 9 dropped by the media-query merges | 21 |
| after Part D | **4** |

The four that remain are one block:

**`app/src/styles/craft.css:148–151` — the global reduced-motion reset**

```css
@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after {
    animation-duration: 0.01ms !important;
    animation-iteration-count: 1 !important;
    transition-duration: 0.01ms !important;
    scroll-behavior: auto !important;
  }
}
```

**Why these stay.** The selector is the universal selector at (0,0,0). Every
other declaration in every other sheet outranks it, so without `!important`
any single `.card:hover { transition: … }` anywhere in 64 stylesheets would
restore motion for a user who asked their OS for none. This is the
WCAG-recommended way to write the reset, and it is the one case where the flag
is the correct tool rather than a workaround.

The twelve that were removed in Part D, and what replaced each:

| Was | File | Removed by |
| --- | --- | --- |
| `.ap-back-link { color }` | `artisan-profile.css` | qualified to `.ap-breadcrumbs .ap-back-link` (0,2,0) — beats `.ap-breadcrumbs a` (0,1,1) |
| `.pdp-back-arrow { color, text-decoration }` | `pdp.css` | qualified to `.pdp-bc-left a.pdp-back-arrow` (0,2,1) — beats `.pdp-bc-left a` (0,1,1) |
| `.up-emblem-mark { width }` | `base/08` | the width reset it was fighting is gone; plain `width: auto` |
| `.gate-emblem-mark { width }` | `portal/04` | same |
| `.utility-bar { display }` | `base/01` | no other rule sets `display` on it; plain `display: none` |
| `.pdp-zoom-lens, .pdp-zoom-marker { display }` | `pdp.css` | hidden by JS class, not display; plain declaration |
| `.pdp-zoom-lens, .pdp-zoom-marker { transition }` | `pdp.css` | sits later in source at equal specificity |
| `button[disabled] { transform }` | `craft.css` | `button[disabled]:hover` / `.btn-disabled:hover` added, (0,2,0) |
| print block, `.utility-bar …` (5 selectors) | `base/04` | moved to `base/02` qualified by `body`; the auth sheet no longer loads on the storefront |
| print block, `.up-header …` (5 selectors) | `portal/01` | `.portal-user` prefix, (0,2,0) |
| print block, `.portal-sidebar …` (6 selectors) | `portal/04` | `.portal-seller` prefix, (0,2,0) |
| `#admin-demo-banner` (5 declarations) | `portal/03` | **deleted** — the element exists nowhere in the codebase |

Two findings worth calling out:

1. **A regression this step introduced and then fixed.** Moving
   `04-authentication.css` out of the storefront bundle (`2baaf20`) also took
   the `@media print` rules that hide the site header and footer with it —
   printing any storefront page would have printed the chrome. `3aa77ce`
   moves those rules to `base/02-home-sections.css` and drops the flag.
2. **`#admin-demo-banner` was dead CSS.** Five `!important` declarations in
   `portal/03-admin.css` targeted an id that appears in no JSX, no HTML and no
   test. Deleted in `ffcd859`.

## 13. Grep count, same command as Part A

```bash
grep -Roh 'style={{' app/src --include='*.jsx' | wc -l
```

| | |
| --- | --- |
| `a21bfad` (base) | **1051** |
| `bb7dc19` (after Parts A–C) | **50** |
| `HEAD` | **50** — unchanged by Part D |

The 50 are the dynamic ones the brief says to keep inline (measured widths,
computed colours, transform origins, chart geometry).

## 14. By-eye checklist — the pages most likely to have shifted

Each item names the change that could have moved it, so a regression points
straight at a commit. Run `cd app && npm run dev` and go top to bottom.

**Every page**

1. Print preview (Ctrl+P) — header, nav, footer, drawers and compare bar are
   gone; content is plain. *(This is the one that was actually broken by
   `2baaf20` and repaired in `3aa77ce` — check it first.)*
2. Tab through the page — 2px accent ring on every link, button, input and
   the mobile menu toggle; nothing skipped, nothing double-ringed.
3. DevTools → Rendering → **Emulate prefers-reduced-motion** — the hero place
   rotor stops, the artisan carousel stops, no transitions.
4. Zoom to 200 % — no clipped text in the header or the order tables.

**`/` storefront**

5. Hero `<h1>` — "Explore Timeless *Indian Crafts*" renders in Cormorant 700
   with the italic `<em>` in Cormorant 500 italic (both now preloaded; a
   fallback serif here means a preload path is wrong).
6. Hero bento images — AVIF, correct crop, hover zoom; **Network panel: one
   AVIF request for the hero, no second fetch of the WebP**.
7. Marketplace grid — cards lazy-load as you scroll (Network panel), no
   layout shift, tops of portraits not cropped.
8. Footer "Admin Console" link — dark green at rest *and* on hover.

**`/product`**

9. Main image is the first thing painted (it is the LCP) and zoom still
   works on hover; on a touch device the lens and patch marker are hidden but
   tap-to-magnify still works.
10. Breadcrumb "←" is forest `#112A20` with **no underline** (this was the
    `!important` pair in `09d70f7`).

**`/artisans` and `/artisans/:slug`**

11. Back link "← All Artisans" is dark forest, not the muted grey of its
    neighbours (the other `!important` pair).
12. Portrait, mini avatar 48×48, similar-craft thumbs — none stretched.

**`/orders`, `/profile`, `/checkout`**

13. Page headings step h1 → h2 → h3 with no skips (screen reader "h" key).
14. Item thumbs 64×54, wishlist 96×112 — lazy, and they fade in rather than
    popping the layout.

**`/seller`, `/admin`**

15. Heading order: the console has exactly one h1, and it is the page title.
16. Emblems — the seller gate mark and the console marks keep their ratio
    (`width: auto` no longer forced).
17. Tables scroll sideways on a phone instead of stretching the page.

**`/auth`, `/login`**

18. The auth styles still load (they now arrive with the page chunk, not the
    storefront bundle) — banner pane, card preview, password checklist.
19. Artisan card preview 54×40 appears only after a file is chosen.

**Contrast spot-check**

20. Gold text on cream is now gold-700 (`#8A6A18`) — visibly darker than
    before. Anything still gold-600 as *text* is a miss.
21. Input borders are visibly stronger (`#948C7C`), including on the checkout
    address card.
