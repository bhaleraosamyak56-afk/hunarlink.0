import React, { useEffect, useState } from 'react';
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

/* Each collage card cross-fades through a small pool of photographs, and every
   photograph carries its OWN caption. The caption has to travel with the image:
   a carpet captioned "Kani Shawl" or a shawl captioned "Walnut Wood Carving" is
   a false product claim in a marketplace whose whole argument is GI-verified
   provenance, not a cosmetic mismatch.

   The copy below was written after looking at each file, not inferred from the
   filename:
     image_1  pashmina shawl draped over a woman
     image_2  Kani shawl on a mannequin, floral field and striped border
     image_3  carved walnut chest in an archway
     image_4  papier-mache lacquered bowl, blue floral
     image_5  green hand-knotted carpet, woman seated beside it
     image_6  printed shawl worn over a kurta

   `id` must match a row in the seed dataset, because the card links straight to
   /product?id=<id> and resolves its price from the live catalogue. The product
   the card opens stays fixed to the card, so the first photograph in each pool
   is the one that genuinely depicts that product. */
const BENTO = [
  {
    shots: [
      {
        id: 'hl-gi-02',
        img: 'image_2.jpg',
        alt: 'Kani shawl on a mannequin, floral field with a striped border',
        pill: 'GI Certified \u00b7 Kani',
        kicker: 'Kani Masterweave \u2022 Srinagar',
        name: 'Kani Shawl'
      },
      {
        id: 'hl-gi-11',
        img: 'image_5.jpg',
        alt: 'Green hand-knotted Kashmiri carpet in an arched alcove',
        pill: 'Hand-Knotted \u00b7 Silk',
        kicker: 'Loom-Woven \u2022 400 Knots',
        name: 'Kashmiri Carpet'
      }
    ],
    main: true
  },
  {
    shots: [
      {
        id: 'hl-gi-12',
        img: 'image_3.jpg',
        alt: 'Carved walnut wood chest in a stone archway',
        pill: 'GI Walnut',
        kicker: '300-Yr Seasoned Timber',
        name: 'Walnut Wood Carving'
      },
      {
        id: 'hl-gi-01',
        img: 'image_6.jpg',
        alt: 'Pashmina shawl worn over a cream kurta',
        pill: 'GI Pashmina',
        kicker: 'Hand-Spun \u2022 Srinagar',
        name: 'Kashmir Pashmina'
      }
    ]
  },
  {
    shots: [
      {
        id: 'hl-gi-17',
        img: 'image_4.jpg',
        alt: 'Papier-mache lacquered bowl painted with blue and gold flowers',
        pill: '24K Naqash',
        kicker: 'Hand-Painted Lacquer',
        name: 'Kashmir Paper Machie'
      },
      {
        id: 'hl-gi-01',
        img: 'image_1.jpg',
        alt: 'Pashmina shawl with a paisley border draped over a woman',
        pill: 'GI Pashmina',
        kicker: 'Hand-Spun \u2022 Srinagar',
        name: 'Kashmir Pashmina'
      }
    ]
  }
];

/* How long each photograph holds before the card cross-fades to the next. */
const SLIDE_MS = 5000;

export default function HeroSection() {
  const navigate = useNavigate();
  const { openModal, openDrawer, productById } = useStore();

  /* Each photograph resolves its own product from the live catalogue, so the
     price and the card it opens always describe what is on screen. A shared
     per-card id meant the carpet slide showed the Kani shawl's price and opened
     the Kani product. */
  const productFor = (shot) => productById(shot.id);
  const openBentoProduct = (shot) => {
    const match = productFor(shot);
    const targetId = match ? match.id : shot.id;
    navigate(`/product?id=${encodeURIComponent(targetId)}`);
  };
  const [place, setPlace] = useState(0);
  /* Which photograph each collage card is currently showing. One index shared
     by all three, so the collage changes together instead of three images
     flicking at unrelated moments. */
  const [slide, setSlide] = useState(0);
  /* Bumped on every change so React remounts the <img>. Reusing the element
     would swap the pixels with no transition; remounting lets the CSS fade
     the incoming photograph in. */
  const [fadeKey, setFadeKey] = useState(0);

  const reducedMotion = useReducedMotion();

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

  /* Five seconds per photograph, cycling the collage. Suppressed under
     prefers-reduced-motion: the point of that setting is that things stop
     moving, so each card simply keeps its first image. */
  useEffect(() => {
    if (reducedMotion) return undefined;
    const longest = Math.max(...BENTO.map((b) => b.shots.length));
    if (longest < 2) return undefined;
    const t = setInterval(() => {
      setSlide((i) => i + 1);
      setFadeKey((k) => k + 1);
    }, SLIDE_MS);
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
              <picture>
                {srcSetFor('assets/image_1.jpg') && (
                  <>
                    <source type="image/avif" srcSet={srcSetFor('assets/image_1.jpg', 'avif')} sizes="120px" />
                    <source type="image/webp" srcSet={srcSetFor('assets/image_1.jpg')} sizes="120px" />
                  </>
                )}
                <img
                  src={asset('assets/image_1.jpg')}
                  alt="Registered Kashmiri Artisans"
                  className="proof-thumb"
                  width="54"
                  height="34"
                loading="eager" decoding="async" />
              </picture>
              <div>
                <div className="proof-title">2,400+ Registered Artisans</div>
                <div className="proof-sub">
                  Direct payout to geo-verified workshops across Srinagar, Budgam &amp; Anantnag
                </div>
              </div>
            </div>
            </div>
          </div>

          <div className="hero-bento">
            {BENTO.map((b) => {
              /* The photograph and everything printed over it move together:
                 image, badge, kicker and title all come from the same entry, so
                 the card can never caption one craft with another's name. */
              const shot = b.shots[slide % b.shots.length];
              const price = productFor(shot)?.price;
              return (
              <button
                type="button"
                key={b.id}
                className={`bento-card${b.main ? ' bento-main' : ''}`}
                onClick={() => openBentoProduct(shot)}
              >
                {/* One <picture> per card, keyed on the cycle so React builds
                    a fresh element for each photograph. Reusing it would swap
                    the pixels with no transition; remounting lets the fade-in
                    on .bento-shot play. Nested <picture> would be invalid HTML,
                    so the sources live here rather than in a wrapper.

                    The main card is preloaded from index.html with the same
                    imagesrcset/imagesizes, so the browser reuses that request
                    on first paint. That match only holds if the <img> and the
                    preload agree on fetchpriority, otherwise the file is
                    fetched twice -- which is why only the main card keeps
                    eager/high and the rest stay lazy. */}
                <picture className="bento-shot" key={`${b.shots[0].id}-${fadeKey}`}>
                  {srcSetFor(`assets/${shot.img}`) && (
                    <>
                      <source
                        type="image/avif"
                        srcSet={srcSetFor(`assets/${shot.img}`, 'avif')}
                        sizes={b.main ? '(max-width: 760px) 100vw, 52vw' : '(max-width: 760px) 50vw, 32vw'}
                      />
                      <source
                        type="image/webp"
                        srcSet={srcSetFor(`assets/${shot.img}`)}
                        sizes={b.main ? '(max-width: 760px) 100vw, 52vw' : '(max-width: 760px) 50vw, 32vw'}
                      />
                    </>
                  )}
                  <img
                    src={asset(`assets/${shot.img}`)}
                    alt={shot.alt}
                    width={b.main ? '640' : '320'}
                    height={b.main ? '300' : '210'}
                    loading={b.main ? 'eager' : 'lazy'}
                    decoding={b.main ? 'sync' : 'async'}
                    fetchPriority={b.main ? 'high' : undefined}
                  />
                </picture>
                <div className="bento-overlay">
                  <span className="bento-top-pill">
                    {shot.pill}
                    {price ? ` \u2022 ${formatINR(price)}` : ''}
                  </span>
                  <div>
                    <span className="bento-kicker">{shot.kicker}</span>
                    <div className="bento-name">{shot.name}</div>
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
              <div className="trust-value">2,400+</div>
              <div className="trust-label">Direct Valley Artisans</div>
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
