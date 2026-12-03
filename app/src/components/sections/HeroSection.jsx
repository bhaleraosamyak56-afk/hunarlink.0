import React, { useEffect, useMemo, useState } from 'react';
import { srcSetFor, hdSrcFor } from '../../data/imageVariants.js';
import { useNavigate } from 'react-router-dom';
import useReducedMotion from '../../hooks/useReducedMotion.js';
import { useStore } from '../../state/StoreContext.jsx';
import { asset, formatINR } from '../../utils/legacy.js';
import { IconBadgeCheck, IconMapPin, IconRupeeCoin, IconSearchScan, IconShield } from '../../components/LineIcons.jsx';
import { scrollToSection } from '../../utils/scrollToSection.js';

/* ==========================================================================
   HeroSection
   --------------------------------------------------------------------------
   Left column: credential ribbon, overline, the rotating location pill, the
   headline, two calls to action, and the artisan proof row. Right column: the
   three-card bento collage. Below: the four-KPI trust bar.

   The location pill cycles through five phrases — a plain interval, with the
   active class swapped rather than the text rewritten.
   ========================================================================== */

const PLACES = [
  'Jammu & Kashmir',
  'Kashmir Handicrafts',
  'GI-Certified Crafts',
  'Handmade in Srinagar',
  'Pashmina \u00b7 Walnut \u00b7 Kani'
];

const BENTO = [
  /* `id` must match a row in the seed dataset, because the card links straight
     to /product?id=<id> and resolves its price from the live catalogue. These
     were pointing at the old 96-product SKUs, which no longer exist. */
  {
    id: 'hl-gi-02',
    img: 'image_2.jpg',
    alt: 'Kani Shawl',
    main: true,
    pill: 'GI Certified \u00b7 Kani',
    kicker: 'Kani Masterweave \u2022 Srinagar',
    name: 'Kani Shawl'
  },
  {
    id: 'hl-gi-12',
    img: 'image_3.jpg',
    alt: 'Kashmir Walnut Wood Carving',
    pill: 'GI Walnut',
    kicker: '300-Yr Seasoned Timber',
    name: 'Walnut Wood Carving'
  },
  {
    id: 'hl-gi-17',
    img: 'image_4.jpg',
    alt: 'Kashmir Paper Machie',
    pill: '24K Naqash',
    kicker: 'Hand-Painted Lacquer',
    name: 'Kashmir Paper Machie'
  }
];

export default function HeroSection() {
  const navigate = useNavigate();
  const { openModal, openDrawer, productById, catalogue, artisans, dbSyncStatus } = useStore();
  const [place, setPlace] = useState(0);
  const [featureIndex, setFeatureIndex] = useState(0);
  const [carouselPaused, setCarouselPaused] = useState(false);
  const reducedMotion = useReducedMotion();

  const liveFeatures = useMemo(() => {
    const seenImages = new Set();
    return catalogue
      .filter((product) => product?.id && product?.title && product?.image)
      .filter((product) => {
        const imageKey = String(product.image).trim();
        if (!imageKey || seenImages.has(imageKey)) return false;
        seenImages.add(imageKey);
        return true;
      })
      .map((product) => ({
        id: product.id,
        image: product.image,
        alt: product.title,
        pill: `${product.giStatus === 'GI_VERIFIED' ? 'GI Verified · ' : ''}${product.guildLabel || 'Valley Craft'}`,
        kicker: `${product.artisan || 'Verified Artisan'} · ${product.district || 'Jammu & Kashmir'}`,
        name: product.title,
        price: product.price
      }));
  }, [catalogue]);

  const featurePool = useMemo(() => {
    const fallbackFeatures = BENTO.map((item) => {
      const product = productById(item.id);
      return product
        ? {
            id: product.id,
            image: product.image || `assets/${item.img}`,
            alt: product.title || item.alt,
            pill: product.guildLabel || item.pill,
            kicker: `${product.artisan || item.kicker} · ${product.district || 'Jammu & Kashmir'}`,
            name: product.title || item.name,
            price: product.price
          }
        : { ...item, image: `assets/${item.img}` };
    });
    if (liveFeatures.length >= 3) return liveFeatures;
    const unusedFallbacks = fallbackFeatures.filter(
      (fallback) => !liveFeatures.some((live) => live.id === fallback.id || live.image === fallback.image)
    );
    return [...liveFeatures, ...unusedFallbacks];
  }, [liveFeatures, productById]);

  const visibleFeatures = Array.from({ length: 3 }, (_, slot) =>
    featurePool[(featureIndex + slot) % featurePool.length]
  );
  const openBentoProduct = (id) => {
    const match = productById(id);
    navigate(`/product?id=${encodeURIComponent(match?.id || id)}`);
  };

  useEffect(() => {
    setFeatureIndex(0);
  }, [featurePool.length]);

  useEffect(() => {
    if (reducedMotion || carouselPaused || featurePool.length <= 1) return undefined;
    const timer = window.setInterval(() => {
      setFeatureIndex((index) => (index + 1) % featurePool.length);
    }, 4000);
    return () => window.clearInterval(timer);
  }, [carouselPaused, featurePool.length, reducedMotion]);

  /* The place names rotate every 2.6s. Under prefers-reduced-motion the list
     is a static first entry instead of a loop — the text is already exposed to
     screen readers in full through the sr-only line below. */
  useEffect(() => {
    if (reducedMotion) {
      setPlace(0);
      return undefined;
    }
    const t = setInterval(() => setPlace((i) => (i + 1) % PLACES.length), 2600);
    return () => clearInterval(t);
  }, [reducedMotion]);

  const scrollTo = (id) => scrollToSection(id);

  return (
    <section className="hero-section" id="hero-section">
      {/* Craftsmen at work, low opacity, behind the whole hero. Decorative
          only: aria-hidden, and the hero copy sits on translucent panels so
          the only thing the photograph touches directly is empty margin. */}
      {/* Decorative craft photographs are lazy-loaded, non-blocking images;
          the headline remains the primary content and the images are hidden
          from assistive technology. */}
      <div className="hero-atmosphere" aria-hidden="true">
        <img className="ha-img ha-1" src={hdSrcFor('img/artisans/artisan-02.jpg')} alt="" loading="lazy" decoding="async" width="1024" height="1536" />
        <img className="ha-img ha-2" src={hdSrcFor('img/artisans/artisan-03.jpg')} alt="" loading="lazy" decoding="async" width="1024" height="1536" />
        <img className="ha-img ha-3" src={hdSrcFor('img/artisans/artisan-05.jpg')} alt="" loading="lazy" decoding="async" width="1024" height="1536" />
      </div>
      <div className="container">
        <div className="hero-grid">
          <div className="hero-left">
            <div className="hero-copy">
            <div className="cred-ribbon">
              <span className="cr-dot" aria-hidden="true" />
              <b>GI-Certified</b>
              <span className="cr-sep" aria-hidden="true">
                &#9670;
              </span>
              <b>Razorpay Protected</b>
              <span className="cr-sep" aria-hidden="true">
                &#9670;
              </span>
              <b>Shipped Worldwide</b>
            </div>

            <div className="hero-overline">
              GI-CERTIFIED VALLEY CRAFT MARKETPLACE
            </div>

            <div className="hero-location-pill">
              <span className="pill-pin" aria-hidden="true" />
              <span className="loc-rotor" aria-hidden="true">
                {PLACES.map((p, i) => (
                  <span
                    key={p}
                    className={`loc-item${i === place ? ' is-active' : ''}`}
                  >
                    {p}
                  </span>
                ))}
              </span>
              <span className="sr-only">
                Srinagar, Jammu &amp; Kashmir — Kashmir handicrafts, GI-certified crafts, pashmina,
                walnut and Kani
              </span>
            </div>

            <h1 className="hero-title">
              Explore Timeless <em>Indian Crafts</em>
            </h1>

            <div className="hero-cta-row">
              <button
                type="button"
                className="btn-primary-forest"
                id="hero-explore-btn"
                onClick={() => scrollTo('marketplace-section')}
              >
                <span>Explore Crafts</span>
                <span>&rarr;</span>
              </button>
              <button
                type="button"
                className="btn-outline-ivory"
                id="hero-verify-btn"
                onClick={() => openModal('giVerify', { giId: 'GI-JK-PASH-8810' })}
              >
                <span><IconShield size={15} /></span>
                <span>Verify GI Tag / QR</span>
              </button>
            </div>

            <div className="hero-artisan-proof">
              <img
                src={artisans[0]?.portrait_url || asset('assets/image_1.jpg')}
                alt="Featured HunarLink artisan"
                className="proof-thumb"
                width="66"
                height="48"
                loading="lazy"
                decoding="async"
              />
              <div>
                <div className="proof-title">
                  {dbSyncStatus === 'ready' && artisans.length > 0
                    ? `${artisans.length} Featured Artisans`
                    : dbSyncStatus === 'loading'
                      ? 'Loading artisan directory…'
                      : 'Discover Valley Artisans'}
                </div>
                <div className="proof-sub">
                  Meet verified makers and workshops across Jammu &amp; Kashmir
                </div>
              </div>
            </div>
            </div>
          </div>

          <div className="hero-bento">
            {visibleFeatures.map((b, slot) => {
              const webpSrcSet = srcSetFor(b.image);
              const avifSrcSet = srcSetFor(b.image, 'avif');
              const isMain = slot === 0;
              return (
                <button
                  type="button"
                  key={`feature-slot-${slot}`}
                  className={`bento-card${isMain ? ' bento-main' : ''}`}
                  onClick={() => openBentoProduct(b.id)}
                  onMouseEnter={() => setCarouselPaused(true)}
                  onMouseLeave={() => setCarouselPaused(false)}
                  onFocus={() => setCarouselPaused(true)}
                  onBlur={(event) => {
                    if (!event.currentTarget.parentElement?.contains(event.relatedTarget)) setCarouselPaused(false);
                  }}
                  aria-label={`View ${b.name}`}
                >
                  <picture key={`${b.id}-${b.image}`} className="bento-picture">
                    {avifSrcSet && <source type="image/avif" srcSet={avifSrcSet} sizes={isMain ? '(max-width: 760px) 100vw, 52vw' : '(max-width: 760px) 50vw, 32vw'} />}
                    {webpSrcSet && <source type="image/webp" srcSet={webpSrcSet} sizes={isMain ? '(max-width: 760px) 100vw, 52vw' : '(max-width: 760px) 50vw, 32vw'} />}
                    <img
                      src={asset(b.image)}
                      alt={b.alt}
                      width={isMain ? '640' : '320'}
                      height={isMain ? '300' : '210'}
                      loading={isMain ? 'eager' : 'lazy'}
                      decoding="async"
                      fetchPriority={isMain ? 'high' : undefined}
                    />
                  </picture>
                  <div className="bento-overlay">
                    <span className="bento-top-pill">
                      {b.pill}{b.price ? ` · ${formatINR(b.price)}` : ''}
                    </span>
                    <div>
                      <span className="bento-kicker">{b.kicker}</span>
                      <div className="bento-name">{b.name}</div>
                    </div>
                  </div>
                </button>
              );
            })}
          </div>
        </div>

        <div className="trust-bar">
          <button
            type="button"
            className="trust-item"
            onClick={() => scrollTo('artisan-showcase-section')}
          >
            <div className="trust-icon-box"><IconBadgeCheck size={16} /></div>
            <div>
              <div className="trust-value">{dbSyncStatus === 'ready' ? (artisans.length || 'Meet') : '—'}</div>
              <div className="trust-label">Featured Valley Artisans</div>
            </div>
          </button>

          <button
            type="button"
            className="trust-item"
            onClick={() => openModal('giVerify', { giId: 'GI-JK-PASH-8821' })}
          >
            <div className="trust-icon-box"><IconMapPin size={15} /></div>
            <div>
              <div className="trust-value">100% Origin</div>
              <div className="trust-label">Geo-Tagged Looms</div>
            </div>
          </button>

          <button
            type="button"
            className="trust-item"
            onClick={() => scrollTo('verification-section')}
          >
            <div className="trust-icon-box"><IconSearchScan size={15} /></div>
            <div>
              <div className="trust-value">3-Layer GI</div>
              <div className="trust-label">Automated Lab Audit</div>
            </div>
          </button>

          <button
            type="button"
            className="trust-item"
            onClick={() => openDrawer('cart')}
          >
            <div className="trust-icon-box"><IconRupeeCoin size={18} /></div>
            <div>
              <div className="trust-value">Zero Cut</div>
              <div className="trust-label">Direct Artisan Payouts</div>
            </div>
          </button>
        </div>
      </div>
    </section>
  );
}
