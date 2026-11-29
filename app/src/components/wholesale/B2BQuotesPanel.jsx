import React, { useCallback, useEffect, useState } from 'react';
import { useClerkBridge } from '../../data/clerkConfig.js';
import {
  acceptB2BQuote,
  canAttemptBackend,
  createB2BRfq,
  fetchB2BOrders,
  fetchB2BRfqs,
  submitB2BQuote
} from '../../services/apiClient.js';

const inr = (n) => '₹' + Number(n || 0).toLocaleString('en-IN');

export default function B2BQuotesPanel({ toast, isDealerOrAdmin = false }) {
  const { getToken, isSignedIn } = useClerkBridge();
  const [rfqs, setRfqs] = useState([]);
  const [orders, setOrders] = useState([]);
  const [loading, setLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [busyQuoteId, setBusyQuoteId] = useState('');
  const [error, setError] = useState('');

  const [title, setTitle] = useState('Diwali Corporate Gifting — Handcrafted Walnut & Pashmina Hampers');
  const [companyName, setCompanyName] = useState('');
  const [city, setCity] = useState('New Delhi');
  const [categorySlug, setCategorySlug] = useState('kashmir-pashmina');
  const [itemDescription, setItemDescription] = useState(
    'Custom monogrammed gift box with GI-certified Pashmina stole and walnut keepsake'
  );
  const [quantity, setQuantity] = useState('50');
  const [targetUnitPrice, setTargetUnitPrice] = useState('4500');
  const [targetDate, setTargetDate] = useState('');
  const [notes, setNotes] = useState('');

  const [quoteForm, setQuoteForm] = useState({
    rfqId: '',
    productVariantId: '',
    itemTitle: '',
    quotedQty: '50',
    unitPrice: '4200',
    leadDays: '14',
    terms: 'GI-tagged gift packaging included'
  });

  const loadData = useCallback(async () => {
    if (!canAttemptBackend() || !isSignedIn || !getToken) return;
    setLoading(true);
    setError('');
    try {
      const token = await getToken();
      if (!token) return;
      const [rfqRes, orderRes] = await Promise.all([
        fetchB2BRfqs(token).catch(() => ({ items: [] })),
        fetchB2BOrders(token).catch(() => ({ items: [] }))
      ]);
      setRfqs(rfqRes.items || []);
      setOrders(orderRes.items || []);
    } catch (err) {
      setError(err?.message || 'Unable to load B2B quote desk.');
    } finally {
      setLoading(false);
    }
  }, [getToken, isSignedIn]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  async function handleCreateRfq(e) {
    e.preventDefault();
    if (!canAttemptBackend()) {
      if (toast) toast('Start FastAPI backend to submit live DB corporate gifting RFQs.', 'info');
      return;
    }
    if (!isSignedIn || !getToken) {
      if (toast) toast('Please sign in first to submit a corporate gifting RFQ.', 'error');
      return;
    }
    setSubmitting(true);
    setError('');
    try {
      const token = await getToken();
      await createB2BRfq(
        {
          title: title.trim(),
          company_name: companyName.trim() || undefined,
          business_city: city.trim() || undefined,
          target_delivery_date: targetDate || undefined,
          requirements_notes: notes.trim() || undefined,
          items: [
            {
              category_slug: categorySlug || undefined,
              item_description: itemDescription.trim(),
              requested_quantity: Number(quantity) || 20,
              unit_of_measure: 'PCS',
              target_unit_price: Number(targetUnitPrice) > 0 ? Number(targetUnitPrice) : undefined,
              requires_gi_verified: true
            }
          ]
        },
        token
      );
      if (toast) toast('Corporate gifting RFQ submitted to verified HunarLink dealers!', 'success');
      await loadData();
    } catch (err) {
      setError(err?.message || 'Could not submit B2B RFQ.');
    } finally {
      setSubmitting(false);
    }
  }

  async function handleAcceptQuote(quoteId) {
    if (!getToken) return;
    setBusyQuoteId(quoteId);
    setError('');
    try {
      const token = await getToken();
      const res = await acceptB2BQuote(
        quoteId,
        { payment_method: 'RAZORPAY_STANDARD' },
        token
      );
      if (toast) toast(`Quote converted into Wholesale Order ${res.order_number}!`, 'success');
      await loadData();
    } catch (err) {
      setError(err?.message || 'Could not accept quote.');
    } finally {
      setBusyQuoteId('');
    }
  }

  async function handleDealerQuoteSubmit(e) {
    e.preventDefault();
    if (!getToken || !quoteForm.rfqId || !quoteForm.productVariantId) return;
    setSubmitting(true);
    setError('');
    try {
      const token = await getToken();
      await submitB2BQuote(
        quoteForm.rfqId,
        {
          lead_time_days: Number(quoteForm.leadDays) || 14,
          terms_notes: quoteForm.terms.trim() || undefined,
          items: [
            {
              product_variant_id: quoteForm.productVariantId.trim(),
              item_title_snapshot: quoteForm.itemTitle.trim() || 'Corporate Gifting Assortment',
              quoted_quantity: Number(quoteForm.quotedQty) || 20,
              unit_price: Number(quoteForm.unitPrice) || 1000
            }
          ]
        },
        token
      );
      if (toast) toast('Formal B2B dealer quote submitted!', 'success');
      await loadData();
    } catch (err) {
      setError(err?.message || 'Could not submit dealer quote.');
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="wp-card" style={{ marginTop: 22 }}>
      <div className="wp-card-head">
        <div>
          <h3>Corporate Gifting &amp; Formal B2B Quote Desk</h3>
          <p className="wp-card-sub">
            Request formal multi-unit dealer quotations (`wholesale_rfqs`) and convert accepted quotes
            directly into audited B2B orders (`wholesale_orders`).
          </p>
        </div>
        <span className="wp-tab-badge">{rfqs.length} RFQs</span>
      </div>

      {error && (
        <div
          style={{
            marginBottom: 12,
            padding: '10px 12px',
            borderRadius: 8,
            background: '#fef2f2',
            color: '#991b1b',
            fontSize: '0.84rem'
          }}
        >
          {error}
        </div>
      )}

      <form onSubmit={handleCreateRfq} style={{ display: 'grid', gap: 12, marginBottom: 20 }}>
        <div className="wp-form-grid" style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: 10 }}>
          <div>
            <label htmlFor="b2b-rfq-title" className="wp-label">RFQ / Gifting Campaign Title *</label>
            <input
              id="b2b-rfq-title"
              type="text"
              className="wp-input"
              required
              value={title}
              onChange={(e) => setTitle(e.target.value)}
            />
          </div>
          <div>
            <label htmlFor="b2b-rfq-company" className="wp-label">Company / Organization</label>
            <input
              id="b2b-rfq-company"
              type="text"
              className="wp-input"
              placeholder="e.g. Chinar Heritage Hospitality Pvt Ltd"
              value={companyName}
              onChange={(e) => setCompanyName(e.target.value)}
            />
          </div>
          <div>
            <label htmlFor="b2b-rfq-city" className="wp-label">Delivery City</label>
            <input
              id="b2b-rfq-city"
              type="text"
              className="wp-input"
              value={city}
              onChange={(e) => setCity(e.target.value)}
            />
          </div>
          <div>
            <label htmlFor="b2b-rfq-date" className="wp-label">Target Delivery Date</label>
            <input
              id="b2b-rfq-date"
              type="date"
              className="wp-input"
              value={targetDate}
              onChange={(e) => setTargetDate(e.target.value)}
            />
          </div>
        </div>

        <div className="wp-form-grid" style={{ display: 'grid', gridTemplateColumns: '2fr 1fr 1fr 1fr', gap: 10 }}>
          <div>
            <label htmlFor="b2b-rfq-desc" className="wp-label">Gift Box / Assortment Specification *</label>
            <input
              id="b2b-rfq-desc"
              type="text"
              className="wp-input"
              required
              value={itemDescription}
              onChange={(e) => setItemDescription(e.target.value)}
            />
          </div>
          <div>
            <label htmlFor="b2b-rfq-cat" className="wp-label">Craft Category</label>
            <select
              id="b2b-rfq-cat"
              className="wp-select"
              value={categorySlug}
              onChange={(e) => setCategorySlug(e.target.value)}
            >
              <option value="kashmir-pashmina">Kashmir Pashmina</option>
              <option value="walnut-woodcarving">Walnut Woodcarving</option>
              <option value="papier-mache">Papier-Mâché</option>
              <option value="kashmiri-carpets">Kashmiri Carpets</option>
            </select>
          </div>
          <div>
            <label htmlFor="b2b-rfq-qty" className="wp-label">Quantity (Units) *</label>
            <input
              id="b2b-rfq-qty"
              type="number"
              min="1"
              className="wp-input"
              required
              value={quantity}
              onChange={(e) => setQuantity(e.target.value)}
            />
          </div>
          <div>
            <label htmlFor="b2b-rfq-price" className="wp-label">Target Price / Unit (₹)</label>
            <input
              id="b2b-rfq-price"
              type="number"
              min="100"
              className="wp-input"
              value={targetUnitPrice}
              onChange={(e) => setTargetUnitPrice(e.target.value)}
            />
          </div>
        </div>

        <div>
          <label htmlFor="b2b-rfq-notes" className="wp-label">Branding, GI Certificate &amp; Packaging Notes</label>
          <input
            id="b2b-rfq-notes"
            type="text"
            className="wp-input"
            placeholder="Custom ribbon, CraftProof QR tag per box, GST invoice requirements..."
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
          />
        </div>

        <div>
          <button type="submit" className="wp-btn-sm" disabled={submitting}>
            {submitting ? 'Submitting RFQ…' : 'Submit Corporate Gifting RFQ'}
          </button>
        </div>
      </form>

      {isDealerOrAdmin && rfqs.length > 0 && (
        <form
          onSubmit={handleDealerQuoteSubmit}
          style={{
            padding: 12,
            borderRadius: 10,
            background: '#faf7f2',
            border: '1px solid rgba(0,0,0,0.08)',
            marginBottom: 16,
            display: 'grid',
            gap: 8
          }}
        >
          <strong style={{ fontSize: '0.86rem' }}>Dealer / Admin Quote Response</strong>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(170px, 1fr))', gap: 8 }}>
            <select
              aria-label="Select target RFQ for quote"
              className="wp-select"
              value={quoteForm.rfqId}
              onChange={(e) => setQuoteForm((p) => ({ ...p, rfqId: e.target.value }))}
              required
            >
              <option value="">Select RFQ…</option>
              {rfqs.map((r) => (
                <option key={r.rfq_id} value={r.rfq_id}>
                  {r.rfq_number} — {r.title}
                </option>
              ))}
            </select>
            <input
              type="text"
              aria-label="Product variant UUID"
              className="wp-input"
              placeholder="Product Variant ID (UUID)"
              value={quoteForm.productVariantId}
              onChange={(e) => setQuoteForm((p) => ({ ...p, productVariantId: e.target.value }))}
              required
            />
            <input
              type="number"
              aria-label="Quoted quantity"
              className="wp-input"
              min="1"
              value={quoteForm.quotedQty}
              onChange={(e) => setQuoteForm((p) => ({ ...p, quotedQty: e.target.value }))}
              required
            />
            <input
              type="number"
              aria-label="Quoted unit price in INR"
              className="wp-input"
              min="1"
              value={quoteForm.unitPrice}
              onChange={(e) => setQuoteForm((p) => ({ ...p, unitPrice: e.target.value }))}
              required
            />
          </div>
          <button type="submit" className="wp-btn-sm outline" disabled={submitting} style={{ width: 'fit-content' }}>
            Submit Dealer Quote
          </button>
        </form>
      )}

      {loading ? (
        <p style={{ fontSize: '0.85rem', opacity: 0.7 }}>Loading B2B RFQs…</p>
      ) : rfqs.length > 0 ? (
        <div className="wp-queue-list">
          {rfqs.map((rfq) => (
            <div key={rfq.rfq_id} className="wp-req-item">
              <div className="wp-req-top">
                <div>
                  <div className="wp-req-id">{rfq.rfq_number}</div>
                  <div className="wp-req-title">{rfq.title}</div>
                </div>
                <span className={`wp-status-pill${rfq.rfq_status === 'QUOTE_ACCEPTED' ? ' approved' : ''}`}>
                  {rfq.rfq_status}
                </span>
              </div>
              {rfq.items?.map((it) => (
                <div key={it.rfq_item_id} style={{ fontSize: '0.82rem', color: 'var(--text-700)', marginBottom: 4 }}>
                  {it.requested_quantity} {it.unit_of_measure} &times; {it.item_description}
                  {it.target_unit_price ? ` (Target ${inr(it.target_unit_price)}/unit)` : ''}
                </div>
              ))}
              {rfq.quotes?.length > 0 && (
                <div style={{ marginTop: 8, display: 'grid', gap: 6 }}>
                  {rfq.quotes.map((q) => (
                    <div
                      key={q.quote_id}
                      style={{
                        padding: '8px 10px',
                        borderRadius: 8,
                        background: '#f5f2eb',
                        display: 'flex',
                        justifyContent: 'space-between',
                        alignItems: 'center',
                        flexWrap: 'wrap',
                        gap: 8,
                        fontSize: '0.82rem'
                      }}
                    >
                      <div>
                        <strong>{q.quote_number}</strong> &middot; {q.dealership_name || 'Verified Dealer'} &middot;{' '}
                        <strong>{inr(q.total_amount)}</strong> ({q.lead_time_days}d lead) &middot;{' '}
                        <span>{q.quote_status}</span>
                        {q.wholesale_order_number && (
                          <span> &rarr; Order <strong>{q.wholesale_order_number}</strong></span>
                        )}
                      </div>
                      {q.quote_status === 'SUBMITTED' && (
                        <button
                          type="button"
                          className="wp-btn-sm"
                          disabled={busyQuoteId === q.quote_id}
                          onClick={() => handleAcceptQuote(q.quote_id)}
                        >
                          {busyQuoteId === q.quote_id ? 'Converting…' : 'Accept Quote & Convert to Order'}
                        </button>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </div>
          ))}
        </div>
      ) : null}

      {orders.length > 0 && (
        <div style={{ marginTop: 16 }}>
          <h4 style={{ margin: '0 0 8px' }}>Converted B2B Wholesale Orders ({orders.length})</h4>
          <div style={{ display: 'grid', gap: 6 }}>
            {orders.map((o) => (
              <div
                key={o.wholesale_order_id}
                style={{
                  padding: '8px 10px',
                  borderRadius: 8,
                  background: '#ecfdf5',
                  fontSize: '0.82rem',
                  display: 'flex',
                  justifyContent: 'space-between',
                  flexWrap: 'wrap',
                  gap: 8
                }}
              >
                <span>
                  <strong>{o.order_number}</strong> ({o.order_source})
                </span>
                <span>
                  {inr(o.total_amount)} &middot; {o.payment_status} &middot; {o.fulfilment_status}
                </span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
