import React from 'react';
import { Link } from 'react-router-dom';
import { IconCheck, IconShield } from '../components/LineIcons.jsx';
import {
  CONTACT_EMAILS_VERIFIED,
  PRIVACY_EMAIL,
  SUPPORT_EMAIL,
  privacyMailto,
  supportMailto,
} from '../utils/contact.js';
/// Reuses the legal-policy stylesheet rather than introducing a second one: the
/// two pages are the same shape (eyebrow, title, intro, card grid, footer
/// actions), and a shared sheet keeps them looking like one family.
import './LegalPoliciesPage.inline.css';

const CHANNELS = [
  {
    heading: '1. Orders, Returns & Refunds',
    body: 'For anything about a specific order — a parcel that arrived damaged, an item that differs from its listing, a return you have already raised, or a refund you are waiting on — open the order in My Orders and use the return or dispute action there. Requests raised against an order enter the escrow workflow immediately and place the artisan payout on hold, which is the fastest route to a resolution. Quote your order number if you also write in.',
    action: { to: '/orders', label: 'Open My Orders' },
  },
  {
    heading: '2. Artisan & Seller Support',
    body: 'Artisans seeking verification, CraftProof passport help, payout queries, or listing corrections should write from the email address registered on their artisan account so the request can be matched to the correct seller profile. Verification decisions are made by administrators against the governance vault and cannot be expedited by writing in repeatedly.',
    action: null,
  },
  {
    heading: '3. Privacy & Data Principal Requests',
    body: 'Access, correction, erasure, and consent-withdrawal requests under the Digital Personal Data Protection Act are handled by the grievance officer. Statutory requests are acknowledged within 24 hours and resolved within 7 business days. You can also exercise consent and deletion controls yourself from your profile.',
    action: { to: '/privacy', label: 'Read the Privacy Promise' },
  },
  {
    heading: '4. Legal, Grievance & Abuse Reports',
    body: 'Counterfeit or misrepresented craft, falsified Artisan Cards, and intellectual-property complaints are treated as priority matters: they result in immediate listing review, and in confirmed cases listing removal and account suspension. Disputes are governed by the laws of India, with jurisdiction in Srinagar, Jammu & Kashmir.',
    action: { to: '/terms', label: 'Read the Terms of Service' },
  },
];

export default function ContactPage() {
  return (
    <main
      id="main-content"
      className="up-container pages-legalpoliciespage-static-001"
    >
      <div className="pages-legalpoliciespage-static-002">
        <div className="pages-legalpoliciespage-static-003">
          <IconShield size={14} />
          <span>COLLECTOR CARE &middot; GRIEVANCE REDRESSAL</span>
        </div>
        <h1 className="pages-legalpoliciespage-static-004">Contact HunarLink</h1>
        <p className="u-muted pages-legalpoliciespage-static-005">
          Policy Version 2026-11-v1 &middot; Acknowledgment within 24 hours
        </p>
        <p className="pages-legalpoliciespage-static-006">
          HunarLink is a direct-from-artisan marketplace. Routing your question
          to the right place gets it answered faster than a general enquiry, so
          the four channels below cover everything the platform handles.
        </p>
      </div>

      {!CONTACT_EMAILS_VERIFIED && (
        <div className="login-error" role="status">
          Mailboxes are pending activation: {SUPPORT_EMAIL} and {PRIVACY_EMAIL} are
          not yet confirmed to receive mail, so write-in replies are not guaranteed.
          Order, return and privacy actions inside the portal are unaffected.
        </div>
      )}

      <div className="pages-legalpoliciespage-static-007">
        <Link to="/terms" className="btn-orange-outline pages-legalpoliciespage-static-008">
          Terms of Service
        </Link>
        <Link to="/returns-policy" className="btn-orange-outline pages-legalpoliciespage-static-008">
          Returns &amp; Refunds SLA
        </Link>
        <Link to="/shipping-policy" className="btn-orange-outline pages-legalpoliciespage-static-008">
          Insured Shipping Policy
        </Link>
        <Link to="/privacy" className="btn-orange-outline pages-legalpoliciespage-static-008">
          Privacy &amp; DPDP Promise
        </Link>
      </div>

      <div className="pages-legalpoliciespage-static-009">
        {CHANNELS.map((ch) => (
          <section key={ch.heading} className="pages-legalpoliciespage-static-010">
            <h2 className="pages-legalpoliciespage-static-011">{ch.heading}</h2>
            <p className="pages-legalpoliciespage-static-012">{ch.body}</p>
            {ch.action ? (
              <p className="pages-legalpoliciespage-static-012 contact-action-row">
                <Link to={ch.action.to} className="btn-orange-outline pages-legalpoliciespage-static-008">
                  {ch.action.label}
                </Link>
              </p>
            ) : null}
          </section>
        ))}
      </div>

      <div className="pages-legalpoliciespage-static-013">
        <Link to="/orders" className="btn-primary-forest pages-legalpoliciespage-static-014">
          <IconCheck size={15} />
          Manage My Orders
        </Link>
        <Link to="/" className="btn-orange-outline pages-legalpoliciespage-static-008">
          Back to Storefront
        </Link>
      </div>
    </main>
  );
}
