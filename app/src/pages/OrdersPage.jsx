import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { useClerkBridge } from '../data/clerkConfig.js';
import {
  canAttemptBackend,
  decideReturnRequest,
  fetchMyReturns,
  submitReturnRequest
} from '../services/apiClient.js';
import { useStore } from '../state/StoreContext.jsx';
import { formatINR, asset } from '../utils/legacy.js';
import '../styles/portal.css';
import '../styles/orders-page.css';
import PortalScope from '../components/PortalScope.jsx';
import { IconHome, IconLogin, IconPackage, IconReceipt, IconSearchScan, IconShield, IconTruck, IconUser } from '../components/LineIcons.jsx';

/* ==========================================================================
   OrdersPage — live loom-to-door tracking
   --------------------------------------------------------------------------
   The same two-column workspace as the static build: account and filters on
   the left, one card per order on the right with a five-stage tracker, the
   delivery record, the Razorpay / COD breakdown, and an inline review form that writes
   straight into the same reviews key the seller portal reads.

   Filtering and searching were a full re-render of a string of markup; here
   they are two pieces of state and a derived list.
   ========================================================================== */

const ORDER_STAGES = [
  { label: 'Order Confirmed', desc: 'Confirmed via HunarLink Checkout' },
  { label: 'GI Seal Verified', desc: 'Lab purity & laser QR sealed' },
  { label: 'Packed at Loom', desc: 'Insured Kashmiri heirloom box' },
  { label: 'Out for Delivery', desc: 'Tracked insured transit' },
  { label: 'Delivered', desc: 'Verified by Buyer' }
];

/* Image paths arrive from three places — seeded orders, the checkout wizard and
   the seller portal — so they come in as bare asset paths, absolute paths, or
   full URLs. Resolve all three. */
const resolveImg = (src) => {
  if (!src) return asset('assets/image_1.jpg');
  if (/^https?:|^data:/.test(src)) return src;
  return asset(String(src).replace(/^\/+/, ''));
};

export default function OrdersPage() {
  const { user, orders, addReview, advanceOrder, toast } = useStore();
  const { getToken, isSignedIn } = useClerkBridge();
  const [filter, setFilter] = useState('all');
  const [query, setQuery] = useState('');
  const [drafts, setDrafts] = useState({});
  const [myReturns, setMyReturns] = useState([]);
  const [returnOpenOrderId, setReturnOpenOrderId] = useState('');
  const [returnReasonCode, setReturnReasonCode] = useState('DAMAGED_ON_ARRIVAL');
  const [returnDetails, setReturnDetails] = useState('');
  const [returnBusy, setReturnBusy] = useState(false);

  const signedIn = Boolean(user && user.isLoggedIn !== false);

  const loadReturns = useCallback(async () => {
    if (!canAttemptBackend() || !isSignedIn || !getToken) return;
    try {
      const token = await getToken();
      if (!token) return;
      const res = await fetchMyReturns(token);
      setMyReturns(res.items || []);
    } catch {
      // static preview or guest session
    }
  }, [getToken, isSignedIn]);

  useEffect(() => {
    loadReturns();
  }, [loadReturns]);

  async function handleFileReturn(e, order) {
    e.preventDefault();
    if (!returnDetails.trim() || returnDetails.trim().length < 10) {
      toast('Please describe the return or unboxing issue (min 10 characters).', 'error');
      return;
    }
    if (!canAttemptBackend() || !getToken) {
      /* This build runs without the FastAPI backend (see resolveApiBase in
         services/apiClient.js), so the request cannot be persisted. Saying only
         that is a dead end for the person looking at it, because the policy page
         promises a 7-day window and their clock is running. Record the claim
         locally so it is not lost, and hand them the channel that does reach a
         human. */
      setMyReturns((prev) => [
        {
          return_id: `LOCAL-${Date.now().toString(36).toUpperCase()}`,
          return_number: `LOCAL-${Date.now().toString(36).toUpperCase()}`,
          return_status: 'NOT_SUBMITTED',
          reason_code: returnReasonCode,
          reason_details: returnDetails.trim(),
          order_number: order.orderNumber || order.id,
          requested_refund_amount: null,
          currency_code: 'INR',
          created_at: new Date().toISOString(),
        },
        ...prev,
      ]);
      setReturnOpenOrderId('');
      setReturnDetails('');
      toast(
        'Saved on this device only — no server is connected in this preview. Use Contact & Support to send it, quoting your order number.',
        'info'
      );
      return;
    }
    setReturnBusy(true);
    try {
      const token = await getToken();
      if (!token) throw new Error('Please sign in first.');
      const targetOrderId = order.backendOrderId || order.id;
      await submitReturnRequest(
        {
          retail_order_id: targetOrderId,
          reason_code: returnReasonCode,
          reason_details: returnDetails.trim()
        },
        token
      );
      setReturnOpenOrderId('');
      setReturnDetails('');
      toast('Return request submitted & artisan payout placed ON_HOLD in escrow.', 'success');
      await loadReturns();
    } catch (err) {
      toast(err?.message || 'Could not submit return request.', 'error');
    } finally {
      setReturnBusy(false);
    }
  }

  async function handleCancelReturn(returnId) {
    if (!getToken) return;
    setReturnBusy(true);
    try {
      const token = await getToken();
      await decideReturnRequest(
        returnId,
        { target_status: 'CANCELLED', notes: 'Cancelled by buyer before pickup.' },
        token
      );
      toast('Return request cancelled.', 'success');
      await loadReturns();
    } catch (err) {
      toast(err?.message || 'Could not cancel return request.', 'error');
    } finally {
      setReturnBusy(false);
    }
  }

  const visible = useMemo(() => {
    let list = orders;
    if (filter === 'ontheway') list = list.filter((o) => (o.stage || 1) < 5);
    else if (filter === 'delivered') list = list.filter((o) => (o.stage || 1) >= 5);

    const q = query.trim().toLowerCase();
    if (q) {
      list = list.filter(
        (o) =>
          (o.id || '').toLowerCase().includes(q) ||
          (o.address || '').toLowerCase().includes(q) ||
          (o.items || []).some(
            (i) =>
              (i.title || '').toLowerCase().includes(q) ||
              (i.giId || '').toLowerCase().includes(q) ||
              (i.artisan || '').toLowerCase().includes(q)
          )
      );
    }
    return list;
  }, [orders, filter, query]);

  const submitReview = (e, order) => {
    e.preventDefault();
    const id = order.id;
    const d = drafts[id] || {};
    if (!d.text || !d.text.trim()) return;
    const productId = order.items?.[0]?.productId || 'craft-item';
    addReview(productId, {
      author: user?.fullName || user?.name || user?.email || 'Verified Buyer',
      rating: Number(d.rating) || 5,
      date: new Date().toLocaleDateString('en-IN', {
        day: '2-digit',
        month: 'short',
        year: 'numeric'
      }),
      comment: d.text.trim()
    });
    setDrafts((prev) => ({ ...prev, [id]: { ...prev[id], text: '' } }));
    toast("\u2605 Review submitted & synced directly to the artisan's Seller Portal!", 'success');
  };

  return (
    <>
      <PortalScope family="user" />
      <header className="up-header">
        <div className="up-header-inner">
          <Link to="/" className="up-brand">
            <img
              src={`${import.meta.env.BASE_URL}img/brand/logo.svg`}
              alt=""
              className="up-emblem-mark"
              width="33"
              height="38"
            loading="eager" decoding="async" />
            <div>
              <div className="up-brand-title">HunarLink</div>
              <div className="up-brand-sub">Live Order Tracking</div>
            </div>
          </Link>
          <nav className="up-nav-links">
            <Link to="/" className="up-nav-pill">
              <IconHome size={15} /> Storefront
            </Link>
            <Link to="/profile" className="up-nav-pill">
              <IconUser size={15} /> My Profile
            </Link>
            <Link to="/orders" className="up-nav-pill active">
              <IconPackage size={15} /> Track Orders
            </Link>
            {!signedIn && (
              <Link to="/login" className="up-nav-pill" id="nav-auth-pill">
                <IconLogin size={15} /> Sign in
              </Link>
            )}
          </nav>
        </div>
      </header>

      <main className="up-container orders-page" id="main-content">

        <h1 className="up-page-h1">Live Order Tracking</h1>
        <div className="orders-layout">
          <aside className="orders-filter-card">
            <div className="orders-static-001">
              <div className="orders-static-002">
                User Account
              </div>

              {signedIn ? (
                <div id="trk-identity">
                  <div

                    id="trk-user-name" className="orders-static-003">
                    {user?.fullName || user?.name || 'Verified Buyer'}
                  </div>
                  <div  id="trk-user-contact" className="orders-static-004">
                    {user?.email || ''}
                  </div>
                  <Link
                    to="/profile"
                    className="btn-link-edit orders-static-005">
                    &#9999;&#65039; Customize Profile &rarr;
                  </Link>
                </div>
              ) : (
                <div id="trk-signed-out">
                  <div className="orders-static-006">
                    Not signed in
                  </div>
                  <p className="orders-static-007">
                    Sign in to see your own orders and live loom-to-door tracking.
                  </p>
                  <Link
                    to="/login"
                    className="btn-orange orders-static-008">
                    <IconLogin size={15} /> Sign in to view orders
                  </Link>
                </div>
              )}
            </div>

            <h2 className="orders-static-009">Filters</h2>

            <div className="orders-static-010">
              <div className="orders-static-011">
                ORDER STATUS
              </div>
              {[
                { v: 'all', label: 'All Orders' },
                { v: 'ontheway', label: 'On the Way' },
                { v: 'delivered', label: 'Delivered' }
              ].map((o) => (
                <label
                  className="gender-radio-label orders-static-012"
                  key={o.v}>
                  <input
                    type="radio"
                    name="status-filter"
                    value={o.v}
                    checked={filter === o.v}
                    onChange={() => setFilter(o.v)}
                  />{' '}
                  {o.label}
                </label>
              ))}
            </div>
          </aside>

          <section>
            <div className="orders-search-bar">
              <input
                type="text"
                id="orders-search-input" aria-label="Search your orders"
                className="up-input"
                placeholder="Search your orders by Order ID, craft title, artisan, or GI ID..."
                value={query}
                onChange={(e) => setQuery(e.target.value)}
              />
              <button type="button" className="btn-orange">
                <IconSearchScan size={15} /> Search Orders
              </button>
            </div>

            <div id="orders-list-wrap">
              {!signedIn ? (
                <div className="fk-panel-card orders-static-013">
                  <div className="orders-static-014"><IconUser size={15} /></div>
                  <h3>Sign in to view your orders</h3>
                  <p className="orders-static-015">
                    Orders are tied to your verified account, so they are hidden while you are
                    signed out.
                  </p>
                  <Link to="/login" className="btn-orange">
                    <IconLogin size={15} /> Sign in
                  </Link>
                </div>
              ) : visible.length === 0 ? (
                <div className="fk-panel-card orders-static-013">
                  <div className="orders-static-014"><IconPackage size={15} /></div>
                  <h3>No orders placed yet</h3>
                  <p className="orders-static-015">
                    Orders you place at Checkout are stored live in HunarLink&rsquo;s database and
                    tracked right here from workshop to door.
                  </p>
                  <div className="orders-static-016">
                    <Link to="/#marketplace-section" className="btn-orange">
                      Explore Verified Crafts &rarr;
                    </Link>
                  </div>
                </div>
              ) : (
                visible.map((o) => (
                  <OrderCard
                    key={o.id}
                    order={o}
                    user={user}
                    draft={drafts[o.id] || {}}
                    onDraft={(patch) =>
                      setDrafts((p) => ({ ...p, [o.id]: { ...(p[o.id] || {}), ...patch } }))
                    }
                    onAdvance={() => advanceOrder(o.id)}
                    onReview={(e) => submitReview(e, o)}
                    returnOpen={returnOpenOrderId === o.id}
                    onToggleReturn={() =>
                      setReturnOpenOrderId((prev) => (prev === o.id ? '' : o.id))
                    }
                    returnReasonCode={returnReasonCode}
                    onReturnReasonCode={setReturnReasonCode}
                    returnDetails={returnDetails}
                    onReturnDetails={setReturnDetails}
                    returnBusy={returnBusy}
                    onSubmitReturn={(e) => handleFileReturn(e, o)}
                  />
                ))
              )}
            </div>

            {signedIn && myReturns.length > 0 && (
              <div className="fk-panel-card orders-static-017">
                <h3 className="orders-static-018">
                  My Return &amp; Escrow Dispute Requests ({myReturns.length})
                </h3>
                <div className="orders-static-019">
                  {myReturns.map((r) => (
                    <div
                      key={r.return_id} className="orders-static-020">
                      <div className="orders-static-021">
                        <strong>
                          {r.return_number} &middot; Order {r.order_number || r.retail_order_id}
                        </strong>
                        <span className="orders-static-022">{r.return_status}</span>
                      </div>
                      <div className="orders-static-023">
                        {r.reason_code}: {r.reason_details}
                      </div>
                      {r.return_status === 'REQUESTED' && (
                        <button
                          type="button"
                          className="btn-orange-outline orders-static-024"

                          disabled={returnBusy}
                          onClick={() => handleCancelReturn(r.return_id)}>
                          Cancel Return Request
                        </button>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            )}
          </section>
        </div>
      </main>

      <div className="up-toast" id="up-toast" />
    </>
  );
}

function OrderCard({
  order: o,
  user,
  draft,
  onDraft,
  onAdvance,
  onReview,
  returnOpen,
  onToggleReturn,
  returnReasonCode,
  onReturnReasonCode,
  returnDetails,
  onReturnDetails,
  returnBusy,
  onSubmitReturn
}) {
  const stage = Math.max(1, Math.min(5, o.stage || 1));
  const stageInfo = ORDER_STAGES[stage - 1];
  const b = o.buyer || {};
  const buyerName = b.name || user?.fullName || user?.name || 'Verified Buyer';
  const buyerPhone = b.phone || user?.phone || '';
  const buyerEmail = b.email || user?.email || '';
  const buyerAddr = b.locality
    ? `${b.locality}, ${b.city || ''}${b.pincode ? ` - ${b.pincode}` : ''}`
    : o.address || 'Verified Delivery Address';
  const subtotal = o.subtotal || o.total || 0;
  const discount = o.discount || 0;

  return (
    <article className="fk-order-card">
      <div className="fk-order-top">
        <div>
          <div className="fk-order-id">Order #{o.id}</div>
          <div className="orders-static-025">
            Ordered on <strong>{o.date || 'Recent'}</strong>
            {o.time ? ` at ${o.time}` : ''} &bull;{' '}
            <strong>{o.paymentMethod || 'Razorpay Standard Checkout'}</strong>
          </div>
        </div>
        <div className="orders-static-026">
          <span
            className="orders-static-027" style={{ background: stage >= 5 ? 'var(--success-50)' : 'var(--btn-orange-soft)', color: stage >= 5 ? 'var(--success-600)' : 'var(--heading-color)', border: `1px solid ${stage >= 5 ? 'var(--color-order-status-border)' : 'var(--btn-orange-border)'}` }}>
            &#9679; {stageInfo.label}
          </span>
          <button
            type="button"
            className="btn-orange-outline orders-static-028"

            onClick={() => window.print()}>
            <IconReceipt size={15} /> GI Invoice
          </button>
          <button
            type="button"
            className="btn-orange-outline orders-static-028"

            onClick={onToggleReturn}>
            {returnOpen ? 'Close Return Form' : 'Request Return / Dispute'}
          </button>
        </div>
      </div>

      <div className="fk-order-body">
        <div>
          {(o.items || []).map((item, i) => (
            <div className="fk-item-row" key={`${o.id}-${item.productId || i}`}>
              <img
                src={resolveImg(item.image)}
                className="fk-item-thumb"
                alt={item.title} width="64" height="54" loading="lazy" decoding="async" />
              <div className="orders-static-029">
                <Link
                  to={`/product?id=${encodeURIComponent(item.productId || 'hl-pash-001')}`} className="orders-static-030">
                  {item.title}
                </Link>
                <div className="orders-static-031">
                  Qty: <strong>{item.qty || 1}</strong> &bull; GI Tag:{' '}
                  <code>{item.giId || 'GI-VERIFIED'}</code>
                  {item.artisan ? ` \u2022 By ${item.artisan}` : ''}
                </div>
              </div>
              <div className="orders-static-032">
                {formatINR(item.lineTotal || item.price * (item.qty || 1))}
              </div>
            </div>
          ))}

          <div className="fk-tracker-wrap">
            <div className="orders-static-033">
              <span className="orders-static-034">
                <IconTruck size={15} /> Live Shipment Status &mdash; {stageInfo.desc}
              </span>
              {stage < 5 ? (
                o.source !== 'backend' ? (
                  <button type="button" className="btn-link-edit" onClick={onAdvance}>
                    Simulate Next Stage &rarr;
                  </button>
                ) : (
                  <span className="orders-static-035">
                    {o.fulfilmentStatus || stageInfo.label}
                  </span>
                )
              ) : (
                <span className="orders-static-036">
                  &#10003; Delivered Successfully
                </span>
              )}
            </div>
            <div className="fk-tracker-steps">
              {ORDER_STAGES.map((st, idx) => {
                const sNum = idx + 1;
                const done = sNum <= stage;
                const current = sNum === stage;
                return (
                  <div
                    className={`fk-step${done ? ' done' : ''}${current ? ' current' : ''}`}
                    key={st.label}>
                    <div className="fk-step-dot">{done ? '\u2713' : sNum}</div>
                    <div className="fk-step-label">{st.label}</div>
                  </div>
                );
              })}
            </div>
          </div>

          {o.sellerNote ? (
            <div className="seller-note-banner">
              <strong> Live Update from Artisan Workshop:</strong> {o.sellerNote}
            </div>
          ) : null}

          <form
            onSubmit={onReview} className="orders-static-037">
            <select
              className="up-select orders-static-038"

              value={draft.rating || '5'}
              onChange={(e) => onDraft({ rating: e.target.value })}
              aria-label="Rating">
              <option value="5">5 stars</option>
              <option value="4">4 stars</option>
              <option value="3">3 stars</option>
            </select>
            <input
              type="text"
              aria-label="Write your craft review"
              className="up-input orders-static-039"

              placeholder="Rate & review this Kashmiri craft for the artisan..."
              required
              value={draft.text || ''}
              onChange={(e) => onDraft({ text: e.target.value })}
            />
            <button
              type="submit"
              className="btn-orange orders-static-040">
              Submit Review
            </button>
          </form>

          {returnOpen && (
            <form
              onSubmit={onSubmitReturn} className="orders-static-041">
              <strong className="orders-static-042">
                Buyer Protection: Open Return / Escrow Dispute for Order #{o.id}
              </strong>
              <select
                className="up-select"
                aria-label="Return reason category"
                value={returnReasonCode}
                onChange={(e) => onReturnReasonCode(e.target.value)}>
                <option value="DAMAGED_ON_ARRIVAL">Damaged on Arrival</option>
                <option value="SEAL_TAMPERED">Tamper-Evident Seal Broken</option>
                <option value="COUNTERFEIT_CONCERN">CraftProof / Serial Discrepancy</option>
                <option value="QUALITY_DEFECT">Craft Defect</option>
                <option value="WRONG_ITEM">Wrong Item Delivered</option>
              </select>
              <input
                type="text"
                aria-label="Return issue details"
                className="up-input"
                placeholder="Describe damage, missing CraftProof tag, or quality issue (min 10 chars)..."
                required
                value={returnDetails}
                onChange={(e) => onReturnDetails(e.target.value)}
              />
              <div>
                <button type="submit" className="btn-orange orders-static-043" disabled={returnBusy}>
                  {returnBusy ? 'Submitting…' : 'Submit Return & Hold Payout'}
                </button>
              </div>
            </form>
          )}
        </div>

        <div className="fk-info-sidebar">
          <div className="fk-info-box">
            <h4><IconUser size={15} /> Delivery &amp; User Information</h4>
            <div className="orders-static-044">
              {buyerName}
              <span className="addr-type-chip orders-static-045">
                {b.addressType || 'Home'}
              </span>
            </div>
            <div className="orders-static-046">{buyerAddr}</div>
            <div className="orders-static-004">
              <div>
                <strong>Phone:</strong> {buyerPhone}
              </div>
              <div>
                <strong>Email:</strong> {buyerEmail}
              </div>
            </div>
          </div>

          <div className="fk-info-box">
            <h4><IconReceipt size={15} /> Price &amp; Payment Details</h4>
            <div className="fk-price-line">
              <span>Craft Subtotal</span>
              <span>{formatINR(subtotal)}</span>
            </div>
            {discount > 0 && (
              <div className="fk-price-line orders-static-047">
                <span>Coupon / Guild Savings</span>
                <span>&minus; {formatINR(discount)}</span>
              </div>
            )}
            <div className="fk-price-line">
              <span>Insured Transit Shipping</span>
              <span className="orders-static-048">FREE</span>
            </div>
            <div className="fk-price-line total">
              <span>Total Paid</span>
              <span>{formatINR(o.total)}</span>
            </div>
            <div className="orders-static-049">
              <IconShield size={15} /> {o.paymentStatus || 'Verified by Razorpay Checkout'}
            </div>
          </div>
        </div>
      </div>
    </article>
  );
}