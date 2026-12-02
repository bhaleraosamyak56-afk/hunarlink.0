import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { SUPPORT_EMAIL, supportMailto } from '../utils/contact.js';
import { useStore } from '../state/StoreContext.jsx';
import {
  IconBadgeCheck,
  IconMapPin,
  IconRupeeCoin,
  IconShield,
  IconTruck
} from './LineIcons.jsx';

/* ==========================================================================
   Footer
   --------------------------------------------------------------------------
   Assurance strip, five-column editorial layout (brand & collector desk,
   craft guilds, authenticity & portals, collector care, and The Valley
   Chronicle dispatch), and a compact single-row legal bar that stays clear
   of the floating HunarSathi assistant launcher.
   ========================================================================== */

const GUILD_LINKS = [
  { guild: 'pashmina', label: 'Pashmina, Kani & Sozni Textiles' },
  { guild: 'walnut', label: 'Walnut Wood Carving' },
  { guild: 'papier-mache', label: 'Papier-M\u00e2ch\u00e9 & Naqash' },
  { guild: 'silk-rugs', label: 'Silk-on-Silk Carpets' }
];

const PAYMENT_RAILS = ['UPI', 'Cards', 'RuPay', 'NetBanking', 'Razorpay'];

export default function Footer() {
  const navigate = useNavigate();
  const { openModal, toast } = useStore();
  const [email, setEmail] = useState('');
  const [subscribed, setSubscribed] = useState(false);

  const pickGuild = (guild) => {
    navigate(`/category/${guild}`);
  };

  const scrollToVerification = () => {
    navigate('/');
    setTimeout(
      () => document.getElementById('verification-section')?.scrollIntoView({ behavior: 'smooth' }),
      120
    );
  };

  return (
    <footer className="site-footer" id="site-footer">
      <div className="container">
        <div className="footer-assurance-strip" aria-label="Marketplace assurances">
          <div className="footer-assurance-item">
            <span className="footer-assurance-icon">
              <IconBadgeCheck size={16} />
            </span>
            <div>
              <strong>GI-Certified Authenticity</strong>
              <span>3-layer craft lab &amp; geo audit</span>
            </div>
          </div>
          <div className="footer-assurance-item">
            <span className="footer-assurance-icon">
              <IconRupeeCoin size={16} />
            </span>
            <div>
              <strong>0% Middleman Commission</strong>
              <span>Direct payouts to valley looms</span>
            </div>
          </div>
          <div className="footer-assurance-item">
            <span className="footer-assurance-icon">
              <IconTruck size={16} />
            </span>
            <div>
              <strong>Insured Dispatch from J&amp;K</strong>
              <span>Archival tamper-evident packaging</span>
            </div>
          </div>
          <div className="footer-assurance-item">
            <span className="footer-assurance-icon">
              <IconShield size={16} />
            </span>
            <div>
              <strong>Razorpay Secured Checkout</strong>
              <span>Server-verified UPI, cards &amp; COD</span>
            </div>
          </div>
        </div>

        <div className="footer-grid">
          <div className="footer-brand-col">
            <div className="brand-logo">
              <img
                src={`${import.meta.env.BASE_URL}img/brand/logo.svg`}
                alt="HunarLink"
                className="brand-mark brand-mark--footer"
                width="40"
                height="46"
                loading="lazy"
              />
              <span className="brand-text-wrap">
                <span className="brand-title">HunarLink</span>
                <span className="brand-subtitle">Valley Craft Guild</span>
              </span>
            </div>
            <p className="footer-brand-desc">
              Connecting Jammu &amp; Kashmir&apos;s geo-verified looms and carving workshops directly
              with discerning collectors and hospitality partners worldwide&mdash;with zero
              middleman cut.
            </p>
            <div className="footer-badges-row">
              <span className="footer-mini-badge">
                <IconBadgeCheck size={12} />
                <span>GI Certified Partner</span>
              </span>
              <span className="footer-mini-badge">
                <IconMapPin size={12} />
                <span>Srinagar &amp; Budgam Clusters</span>
              </span>
            </div>
            <div className="footer-contact-block">
              {supportMailto ? (
                <a className="footer-contact-link" href={supportMailto}>
                  {SUPPORT_EMAIL}
                </a>
              ) : (
                /* No verified mailbox yet: show the address for reference but do
                   not offer a mailto: that would bounce. */
                <span className="footer-contact-link" title="Mailbox pending activation">
                  {SUPPORT_EMAIL}
                </span>
              )}
              <span className="footer-contact-sep" aria-hidden="true">
                &middot;
              </span>
              <button
                type="button"
                className="footer-contact-link"
                onClick={() => navigate('/contact')}
              >
                Contact &amp; Support
              </button>
            </div>
          </div>

          <div>
            <div className="footer-col-title">Craft Guilds</div>
            <ul className="footer-links-list">
              {GUILD_LINKS.map((g) => (
                <li key={g.guild}>
                  <button
                    type="button"
                    className="footer-link-btn"
                    onClick={() => pickGuild(g.guild)}
                  >
                    {g.label}
                  </button>
                </li>
              ))}
              <li>
                <button
                  type="button"
                  className="footer-link-btn"
                  onClick={() => navigate('/artisans')}
                >
                  Meet Our Master Artisans
                </button>
              </li>
            </ul>
          </div>

          <div>
            <div className="footer-col-title">Provenance &amp; Portals</div>
            <ul className="footer-links-list">
              <li>
                <button
                  type="button"
                  className="footer-link-btn"
                  onClick={scrollToVerification}
                >
                  Valley Verification Flow
                </button>
              </li>
              <li>
                <button
                  type="button"
                  className="footer-link-btn"
                  onClick={() => openModal('giVerify', { giId: 'GI-JK-PASH-8821' })}
                >
                  GI Registry Lookup
                </button>
              </li>
              <li>
                <button
                  type="button"
                  className="footer-link-btn"
                  onClick={() => navigate('/auth?mode=register&role=artisan')}
                >
                  Register as an Artisan
                </button>
              </li>
              <li>
                <button type="button" className="footer-link-btn" onClick={() => navigate('/login')}>
                  Artisan &amp; Seller Portal
                </button>
              </li>
              <li>
                <button
                  type="button"
                  className="footer-link-btn"
                  onClick={() => navigate('/wholesale')}
                >
                  B2B Hospitality Trade Desk
                </button>
              </li>
            </ul>
          </div>

          <div>
            <div className="footer-col-title">Collector Care</div>
            <ul className="footer-links-list">
              <li>
                <button
                  type="button"
                  className="footer-link-btn"
                  onClick={() => navigate('/orders')}
                >
                  Track Orders &amp; CraftProof
                </button>
              </li>
              <li>
                <button
                  type="button"
                  className="footer-link-btn"
                  onClick={() => navigate('/shipping-policy')}
                >
                  Insured Transit &amp; Shipping
                </button>
              </li>
              <li>
                <button
                  type="button"
                  className="footer-link-btn"
                  onClick={() => navigate('/returns-policy')}
                >
                  Returns &amp; Refunds SLA
                </button>
              </li>
              <li>
                <button
                  type="button"
                  className="footer-link-btn"
                  onClick={() => navigate('/privacy')}
                >
                  Privacy &amp; DPDP Promise
                </button>
              </li>
              <li>
                <button
                  type="button"
                  className="footer-link-btn"
                  onClick={() => navigate('/terms')}
                >
                  Terms of Service
                </button>
              </li>
              <li>
                <button
                  type="button"
                  className="footer-link-btn"
                  onClick={() => navigate('/contact')}
                >
                  Contact &amp; Support
                </button>
              </li>
            </ul>
          </div>

          <div className="footer-newsletter-col">
            <div className="footer-newsletter-card">
              <div className="footer-col-title">The Valley Chronicle</div>
              <p className="footer-newsletter-desc">
                Seasonal dispatches on newly completed Kani loom pieces, GI lab monographs, and
                master artisan stories.
              </p>
              <form
                className="newsletter-form"
                id="newsletter-form"
                onSubmit={(e) => {
                  e.preventDefault();
                  if (!email.trim()) return;
                  toast('Subscribed to The Valley Chronicle', 'success');
                  setSubscribed(true);
                  setEmail('');
                }}
              >
                <input
                  type="email"
                  id="newsletter-email"
                  aria-label="Your email address for The Valley Chronicle"
                  className="newsletter-input"
                  required
                  placeholder="Enter collector email..."
                  value={email}
                  onChange={(e) => {
                    setEmail(e.target.value);
                    if (subscribed) setSubscribed(false);
                  }}
                />
                <button type="submit" className="btn-subscribe">
                  Subscribe
                </button>
              </form>
              {subscribed ? (
                <p className="footer-newsletter-note is-confirmed" role="status">
                  Confirmed — seasonal craft dispatches enabled for your inbox.
                </p>
              ) : (
                <p className="footer-newsletter-note">
                  Curated monthly dispatches only &middot; Unsubscribe anytime
                </p>
              )}
              <div className="footer-payment-rails" aria-label="Accepted payment methods">
                {PAYMENT_RAILS.map((rail) => (
                  <span key={rail} className="footer-payment-chip">
                    {rail}
                  </span>
                ))}
              </div>
            </div>
          </div>
        </div>

        <div className="footer-bottom-bar">
          <div className="footer-copyright">
            &copy; 2026 HunarLink Valley Craft Guild &middot; Srinagar, Jammu &amp; Kashmir. All
            rights reserved.
          </div>
          <nav className="footer-policy-links" aria-label="Footer legal and governance links">
            <button
              type="button"
              className="footer-link-btn"
              onClick={() => openModal('giVerify', { giId: 'GI-JK-PASH-8821' })}
            >
              GI Charter
            </button>
            <span className="footer-legal-dot" aria-hidden="true">
              &middot;
            </span>
            <button type="button" className="footer-link-btn" onClick={() => navigate('/privacy')}>
              Privacy &amp; DPDP
            </button>
            <span className="footer-legal-dot" aria-hidden="true">
              &middot;
            </span>
            <button type="button" className="footer-link-btn" onClick={() => navigate('/terms')}>
              Terms
            </button>
            <span className="footer-legal-dot" aria-hidden="true">
              &middot;
            </span>
            <button
              type="button"
              className="footer-link-btn"
              onClick={() => navigate('/shipping-policy')}
            >
              Shipping
            </button>
            <span className="footer-legal-dot" aria-hidden="true">
              &middot;
            </span>
            <button
              type="button"
              className="footer-link-btn"
              onClick={() => navigate('/returns-policy')}
            >
              Returns
            </button>
            <span className="footer-legal-dot" aria-hidden="true">
              &middot;
            </span>
            <button
              type="button"
              className="footer-link-btn footer-admin-link"
              onClick={() => navigate('/admin')}
            >
              Admin Console
            </button>
          </nav>
        </div>
      </div>
    </footer>
  );
}
