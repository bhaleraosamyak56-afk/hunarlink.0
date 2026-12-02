# Part A / B / C — Inline-Style Migration, Stylesheet Split, Image Optimization

Branch: `arena/aa9a6a2d-hunarlink-0` · Base: `3e2ac910` (`main`)

No routes, API calls, business logic or backend code were touched. The two
backend files that already had unstaged review-persistence edits
(`backend/app/modules/storefront/router.py`, `.../schemas.py`) are still
untouched and unstaged.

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

## 5. Commits (this continuation)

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

## 6. Files changed and why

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

## 7. Visual review checklist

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

## 8. Step 4 proposal (not implemented)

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
