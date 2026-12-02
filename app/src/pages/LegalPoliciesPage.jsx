import React from 'react';
import { Link } from 'react-router-dom';
import { IconCheck, IconShield } from '../components/LineIcons.jsx';
import { PRIVACY_EMAIL, SUPPORT_EMAIL } from '../utils/contact.js';
import './LegalPoliciesPage.inline.css';

const POLICIES = {
  terms: {
    eyebrow: 'STATUTORY MARKETPLACE TERMS',
    title: 'Terms of Service & Artisan Marketplace Charter',
    updated: 'Policy Version 2026-11-v1 · Effective November 2026',
    intro:
      'These Terms of Service govern buyer acquisitions, wholesale inquiries, and verified artisan listings on HunarLink Valley Craft Guild.',
    sections: [
      {
        heading: '1. Marketplace Role & Verified Artisans',
        body: 'HunarLink operates a direct-from-artisan marketplace connecting verified Jammu & Kashmir craft producers with collectors and B2B buyers. Only administrators verified against HunarLink’s governance vault may approve GI or Standard artisan profiles.'
      },
      {
        heading: '2. Pricing, Taxes & Server-Authoritative Checkout',
        body: 'All retail prices are displayed in Indian Rupees (INR). Promotional coupons, subtotal calculations, and Razorpay gateway order amounts are validated exclusively server-side. Applicable GST components are recorded per SKU and seller category.'
      },
      {
        heading: '3. Craft Authenticity & Prohibited Conduct',
        body: 'Misrepresenting machine-made goods as GI-certified handcraft, uploading falsified Artisan Cards, or bypassing ASIGS safety and CraftProof verification workflows results in immediate listing removal and account suspension.'
      },
      {
        heading: '4. Governing Law & Grievance Redressal',
        body: `Disputes are governed by the laws of India with jurisdiction in Srinagar, Jammu & Kashmir. Statutory notices and Data Principal requests may be addressed to ${PRIVACY_EMAIL} (acknowledgment within 24 hours, resolution within 7 business days).`
      }
    ]
  },
  returns: {
    eyebrow: 'COLLECTOR PROTECTION & SLA',
    title: 'Returns, Cancellations & Refunds Policy',
    updated: 'Policy Version 2026-11-v1 · Razorpay Refund SLA Compliant',
    intro:
      'Every bespoke craft shipped via HunarLink undergoes CraftProof verification and insured dispatch. Below are transparent timelines for order cancellation, damaged transit claims, and refunds.',
    sections: [
      {
        heading: '1. Order Cancellation Window',
        body: 'Orders may be cancelled prior to artisan dispatch confirmation via your Orders dashboard. Custom-commissioned or bespoke loom pieces enter production upon confirmation and cannot be cancelled once weaving or carving begins.'
      },
      {
        heading: '2. 7-Day Returns & Authenticity Guarantee',
        body: 'Collectors may raise a return or replacement request within 7 calendar days of delivery if an item arrives damaged in transit, materially differs from the verified listing, or fails CraftProof provenance inspection (supported by unboxing photos).'
      },
      {
        heading: '3. Refund Processing & Timelines',
        body: 'Approved refunds for Razorpay UPI, card, or netbanking payments are initiated strictly back to the original payment source within 2 business days of inspection and typically settle within 5–7 working days per banking rails.'
      },
      {
        heading: '4. Non-Returnable Items',
        body: 'Handcrafted works showing intentional natural hand-loom texture variations consistent with CraftProof documentation, or items damaged after delivery due to improper care, are not eligible for return.'
      }
    ]
  },
  shipping: {
    eyebrow: 'INSURED LOGISTICS & DISPATCH',
    title: 'Insured Transit & Shipping Policy',
    updated: 'Policy Version 2026-11-v1 · Domestic & Collector Dispatch',
    intro:
      'Artisan heirlooms are packaged in moisture-resistant archival wrapping and dispatched via insured courier partners from Jammu & Kashmir craft clusters.',
    sections: [
      {
        heading: '1. Dispatch & Preparation Lead Times',
        body: 'Ready-to-ship verified catalog works dispatch within 2–4 business days of payment capture. Made-to-order Kani weaves, Sozni embroidery, or carved walnut pieces display estimated craft days on the product page prior to checkout.'
      },
      {
        heading: '2. Transit Insurance & Tracking',
        body: 'All shipments include insured transit protection up to the invoice value. Tracking references are surfaced in your My Orders timeline once the artisan hands over the parcel.'
      },
      {
        heading: '3. Delivery Inspection & Damaged Parcels',
        body: 'If outer tamper-evident seals appear broken on arrival, please photograph the parcel before opening and notify support within 48 hours via your order detail page.'
      }
    ]
  }
};

export default function LegalPoliciesPage({ kind = 'terms' }) {
  const doc = POLICIES[kind] || POLICIES.terms;

  return (
    <main
      id="main-content"
      className="up-container pages-legalpoliciespage-static-001">
      <div className="pages-legalpoliciespage-static-002" >
        <div className="pages-legalpoliciespage-static-003">
          <IconShield size={14} />
          <span>{doc.eyebrow}</span>
        </div>
        <h1 className="pages-legalpoliciespage-static-004" >
          {doc.title}
        </h1>
        <p className="u-muted pages-legalpoliciespage-static-005" >
          {doc.updated}
        </p>
        <p className="pages-legalpoliciespage-static-006" >{doc.intro}</p>
      </div>

      <div className="pages-legalpoliciespage-static-007" >
        <Link
          to="/terms"
          className={`${kind === 'terms' ? 'btn-orange' : 'btn-orange-outline'} pages-legalpoliciespage-static-008`}>
          Terms of Service
        </Link>
        <Link
          to="/returns-policy"
          className={`${kind === 'returns' ? 'btn-orange' : 'btn-orange-outline'} pages-legalpoliciespage-static-008`}>
          Returns &amp; Refunds SLA
        </Link>
        <Link
          to="/shipping-policy"
          className={`${kind === 'shipping' ? 'btn-orange' : 'btn-orange-outline'} pages-legalpoliciespage-static-008`}>
          Insured Shipping Policy
        </Link>
        <Link to="/privacy" className="btn-orange-outline pages-legalpoliciespage-static-008" >
          Privacy &amp; DPDP Promise
        </Link>
        <Link to="/contact" className="btn-orange-outline pages-legalpoliciespage-static-008" >
          Contact &amp; Support
        </Link>
      </div>

      <div className="pages-legalpoliciespage-static-009" >
        {doc.sections.map((sec) => (
          <section
            key={sec.heading} className="pages-legalpoliciespage-static-010">
            <h2 className="pages-legalpoliciespage-static-011" >
              {sec.heading}
            </h2>
            <p className="pages-legalpoliciespage-static-012" >
              {sec.body}
            </p>
          </section>
        ))}
      </div>

      <div className="pages-legalpoliciespage-static-013" >
        <Link
          to="/orders"
          className="btn-primary-forest pages-legalpoliciespage-static-014">
          <IconCheck size={15} />
          Manage My Orders
        </Link>
        <Link to="/" className="btn-orange-outline pages-legalpoliciespage-static-008" >
          Back to Storefront
        </Link>
      </div>
    </main>
  );
}
