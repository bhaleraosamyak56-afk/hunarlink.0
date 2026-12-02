import { useEffect } from 'react';
import { useLocation } from 'react-router-dom';

/* ==========================================================================
   usePageMeta — one source of truth for everything in <head>
   --------------------------------------------------------------------------
   Before this, every route inherited the single <title> and description from
   index.html. That is fine for the storefront and wrong for the rest: 15
   routes shared one description, none had a canonical URL, and a shared
   product link previewed as the homepage on every social platform.

   This hook owns, per route:
     - <title>                    unique, <= 60 characters where possible
     - <meta name="description">  unique, 70-160 characters
     - <link rel="canonical">     the route's own URL, query string dropped
     - og:title / og:description / og:type / og:url / og:image / og:site_name
     - twitter:card / twitter:title / twitter:description / twitter:image
     - <meta name="robots">       noindex on private and transactional routes
     - a JSON-LD block            Organization on the storefront, Product on a
                                  product page, when the data exists

   Everything it writes is tagged with data-hl-meta so the next navigation can
   remove exactly what the previous page added instead of the whole <head>.
   Pages that already set their own dynamic title (a product name, an artisan
   name) can keep doing so: they run after this and win.
   ========================================================================== */

const SITE = 'HunarLink';
const SITE_NAME = 'HunarLink — Valley Craft Guild';
const DEFAULT_TITLE = 'HunarLink — GI-Certified Kashmiri Handicrafts Marketplace';
const BRAND_DESCRIPTION =
  'HunarLink connects verified Jammu & Kashmir master artisans directly with collectors worldwide. GI-certified Pashmina, Kani, walnut wood, silk rugs and papier-mâché, with zero middleman cut.';
const OG_IMAGE = 'assets/og-cover.jpg'; /* 1200x630, the size social parsers want */
const THEME = '#0B3A26';

/* Deployment base. GitHub Pages serves the built app at /hunarlink/, the dev
   server at /. Read it from Vite so the canonical URL never points at a path
   the site is not actually served from. */
const BASE = (import.meta.env.BASE_URL || '/').replace(/\/+$/, '/');

export function absoluteUrl(pathname) {
  const origin =
    typeof window !== 'undefined' && window.location.origin
      ? window.location.origin
      : 'https://hunarlink.in';
  return `${origin}${BASE.replace(/\/$/, '')}${pathname === '/' ? '/' : pathname}`;
}

/* Per-route copy, plus whether the route may be indexed. Private consoles and
   transactional pages carry real user data, so they are noindex, follow: they
   should not appear in a search result, but the links out of them still count. */
const ROUTES = {
  '/': {
    title: DEFAULT_TITLE,
    description: BRAND_DESCRIPTION,
    index: true
  },
  '/artisans': {
    title: 'Our Artisans — Verified Kashmiri Master Craftspeople · HunarLink',
    description:
      'Meet the GI-verified Kashmiri artisans behind HunarLink: pashmina weavers, kani shawl makers, walnut carvers and papier-mâché painters, each with a public craft passport.',
    index: true
  },
  '/wholesale': {
    title: 'Wholesale Desk — Kashmiri Craft at Trade Volume · HunarLink',
    description:
      'Order GI-certified Kashmiri pashmina, silk rugs and walnut craft in trade volumes. Verified provenance, artisan-direct pricing and export paperwork for retail buyers.',
    index: true
  },
  '/auth': {
    title: 'Artisan Sign In & GI Verification · HunarLink',
    description:
      'Sign in to the HunarLink artisan workspace, submit GI certification and workshop evidence, and publish a verified public craft passport for your workshop.',
    index: true
  },
  '/product': {
    title: 'Craft Passport Product · HunarLink',
    description:
      'A single GI-certified Kashmiri craft piece with its provenance record: making technique, workshop, material purity and the artisan who made it.',
    index: true
  },
  '/category': {
    title: 'Craft Category · HunarLink',
    description:
      'Browse one Kashmiri craft category — filter by valley cluster, technique and price, with provenance and GI verification on every listing.',
    index: true
  },
  '/privacy': {
    title: 'Privacy & DPDP Promise · HunarLink',
    description:
      'How HunarLink handles your data under India’s Digital Personal Data Protection Act: what is collected, why, how long it is kept and how to have it deleted.',
    index: true
  },
  '/terms': {
    title: 'Terms of Service · HunarLink',
    description:
      'The terms that govern buying Kashmiri craft on HunarLink, selling as a verified artisan, and using the GI verification and craft passport services.',
    index: true
  },
  '/returns-policy': {
    title: 'Returns & Refunds SLA · HunarLink',
    description:
      'The returns window, condition rules and refund timeline for GI-certified craft bought on HunarLink, including made-to-order and personalised pieces.',
    index: true
  },
  '/shipping-policy': {
    title: 'Insured Shipping Policy · HunarLink',
    description:
      'How HunarLink ships fragile Kashmiri craft: insured carriage, packaging standards, dispatch times and what happens if a piece arrives damaged.',
    index: true
  },
  '/login': { title: 'Sign In · HunarLink', description: 'Sign in to your HunarLink collector account.', index: false },
  '/register': { title: 'Create Account · HunarLink', description: 'Create a HunarLink collector account.', index: false },
  '/profile': { title: 'My Profile · HunarLink', description: 'Your HunarLink collector profile, addresses and saved pieces.', index: false },
  '/orders': { title: 'My Orders · HunarLink', description: 'Your HunarLink orders, tracking and craft passports.', index: false },
  '/checkout': { title: 'Insured Acquisition Checkout · HunarLink', description: 'Complete your HunarLink acquisition.', index: false },
  '/seller': { title: 'Artisan Portal · HunarLink', description: 'The HunarLink artisan workspace.', index: false },
  '/admin': { title: 'Admin Console · HunarLink', description: 'The HunarLink admin console.', index: false },
  '/sso-callback': { title: 'Signing in… · HunarLink', description: 'Completing sign-in.', index: false }
};

const LEGACY = /\.html$/;

function normalise(pathname) {
  if (pathname === '/index.html') return '/';
  if (LEGACY.test(pathname)) return pathname.replace(/\.html$/, '');
  return pathname;
}

function copyFor(pathname) {
  const path = normalise(pathname);
  if (ROUTES[path]) return { path, ...ROUTES[path] };
  if (path.startsWith('/artisans/')) {
    const slug = decodeURIComponent(path.slice('/artisans/'.length)).replace(/\/+$/, '');
    const name = slug
      .split('-')
      .filter(Boolean)
      .map((w) => w.charAt(0).toUpperCase() + w.slice(1))
      .join(' ');
    return {
      path,
      title: name ? `${name} — Verified Workshop · HunarLink` : 'Artisan Workshop · HunarLink',
      description: name
        ? `${name} is a GI-verified Kashmiri craft workshop on HunarLink. See the pieces, the technique, the certification and the craft passport.`
        : BRAND_DESCRIPTION,
      index: true
    };
  }
  if (path.startsWith('/category/')) {
    const label = decodeURIComponent(path.slice('/category/'.length)).replace(/-/g, ' ');
    return {
      path,
      title: label ? `${label.replace(/\b\w/g, (c) => c.toUpperCase())} · HunarLink` : ROUTES['/category'].title,
      description: `Browse ${label || 'Kashmiri craft'} on HunarLink, with GI verification, provenance and artisan-direct pricing on every listing.`,
      index: true
    };
  }
  return { path, title: SITE_NAME, description: BRAND_DESCRIPTION, index: false };
}

function setMeta(attr, key, content) {
  let node = document.head.querySelector(`meta[${attr}="${key}"]`);
  if (!node) {
    node = document.createElement('meta');
    node.setAttribute(attr, key);
    document.head.appendChild(node);
  }
  node.setAttribute('content', content);
  node.dataset.hlMeta = '1';
  return node;
}

function setProp(key, content) {
  return setMeta('property', key, content);
}

function setLink(rel, href, extra = {}) {
  let node = document.head.querySelector(`link[rel="${rel}"]:not([data-hl-meta="0"])`);
  if (rel === 'canonical') node = document.head.querySelector('link[rel="canonical"]');
  if (!node) {
    node = document.createElement('link');
    node.rel = rel;
    document.head.appendChild(node);
  }
  node.href = href;
  Object.entries(extra).forEach(([k, v]) => node.setAttribute(k, v));
  node.dataset.hlMeta = '1';
  return node;
}

function setJsonLd(id, data) {
  let node = document.getElementById(id);
  if (!data) {
    if (node) node.remove();
    return;
  }
  if (!node) {
    node = document.createElement('script');
    node.type = 'application/ld+json';
    node.id = id;
    document.head.appendChild(node);
  }
  node.textContent = JSON.stringify(data);
}

function organisationSchema(url) {
  return {
    '@context': 'https://schema.org',
    '@type': 'Organization',
    name: 'HunarLink',
    alternateName: 'HunarLink Valley Craft Guild',
    url,
    logo: new URL('img/brand/logo.svg', url).href,
    description: BRAND_DESCRIPTION,
    areaServed: 'Worldwide',
    address: {
      '@type': 'PostalAddress',
      addressLocality: 'Srinagar',
      addressRegion: 'Jammu & Kashmir',
      addressCountry: 'IN'
    },
    sameAs: []
  };
}

/* A Product block is only emitted where the data actually exists: a title, a
   price and a currency. Anything less and the rich result is invalid, which is
   worse than having none. */
export function productSchema(product, url) {
  if (!product || !product.title || !(Number(product.price) > 0)) return null;
  const image = product.image
    ? new URL(String(product.image).replace(/^\/+/, ''), url).href
    : undefined;
  const schema = {
    '@context': 'https://schema.org',
    '@type': 'Product',
    name: product.title,
    description:
      product.description ||
      `${product.title} — handmade ${product.guildLabel || 'Kashmiri craft'} by ${product.artisan || 'a verified artisan'} on HunarLink.`,
    sku: String(product.id || product.legacyCode || ''),
    brand: { '@type': 'Brand', name: 'HunarLink' },
    offers: {
      '@type': 'Offer',
      price: Number(product.price),
      priceCurrency: 'INR',
      availability: product.inStock === false
        ? 'https://schema.org/OutOfStock'
        : 'https://schema.org/InStock',
      url
    }
  };
  if (image) schema.image = [image];
  if (product.artisan) {
    schema.creator = { '@type': 'Person', name: product.artisan };
  }
  const rating = Number(product.rating);
  if (rating > 0) {
    schema.aggregateRating = {
      '@type': 'AggregateRating',
      ratingValue: rating,
      bestRating: 5,
      ratingCount: Number(product.reviewCount) || 1
    };
  }
  return schema;
}

export default function usePageMeta() {
  const { pathname } = useLocation();

  useEffect(() => {
    const { path, title, description, index } = copyFor(pathname);
    const canonical = absoluteUrl(path);
    const image = new URL(OG_IMAGE, absoluteUrl('/')).href;

    document.title = title;
    setMeta('name', 'description', description);
    setMeta('name', 'robots', index ? 'index, follow, max-image-preview:large' : 'noindex, follow');
    setLink('canonical', canonical);

    setProp('og:site_name', SITE);
    setProp('og:type', 'website');
    setProp('og:title', title);
    setProp('og:description', description);
    setProp('og:url', canonical);
    setProp('og:image', image);
    setProp('og:image:alt', 'HunarLink — GI-certified Kashmiri craft');
    setProp('og:locale', 'en_IN');

    setMeta('name', 'twitter:card', 'summary_large_image');
    setMeta('name', 'twitter:title', title);
    setMeta('name', 'twitter:description', description);
    setMeta('name', 'twitter:image', image);

    const themeColor = document.head.querySelector('meta[name="theme-color"]');
    if (themeColor) themeColor.setAttribute('content', THEME);

    setJsonLd('hl-jsonld-org', path === '/' ? organisationSchema(absoluteUrl('/')) : null);
    setJsonLd('hl-jsonld-product', null);
  }, [pathname]);
}
