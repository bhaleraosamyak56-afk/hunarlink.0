import React, { useEffect, useState } from 'react';
import { Link, useParams, useSearchParams } from 'react-router-dom';
import { useClerkBridge } from '../data/clerkConfig.js';
import {
  fetchPassportByCode,
  passportQrSvgUrl,
  verifyPassportUnboxing
} from '../services/craftproofApi.js';
import '../styles/passport-page.css';

const formatStatus = (s) => String(s || 'SELLER_DECLARED').replace(/_/g, ' ');
const inr = (n) => '₹' + Number(n || 0).toLocaleString('en-IN');

export default function PassportPage() {
  const { code } = useParams();
  const [searchParams] = useSearchParams();
  const sigParam = searchParams.get('sig') || '';
  const { getToken } = useClerkBridge();

  const [passport, setPassport] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [serialInput, setSerialInput] = useState('');
  const [sealIntact, setSealIntact] = useState(true);
  const [unboxingNotes, setUnboxingNotes] = useState('');
  const [unboxingBusy, setUnboxingBusy] = useState(false);
  const [unboxingResult, setUnboxingResult] = useState(null);
  const [unboxingError, setUnboxingError] = useState('');

  async function loadPassport() {
    setLoading(true);
    setError('');
    try {
      const data = await fetchPassportByCode(code, sigParam);
      setPassport(data);
    } catch (err) {
      setError(err?.message || 'Craft Passport could not be loaded.');
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadPassport();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [code, sigParam]);

  async function handleUnboxingSubmit(e) {
    e.preventDefault();
    if (!serialInput.trim() || unboxingBusy) return;
    setUnboxingBusy(true);
    setUnboxingError('');
    try {
      const token = getToken ? await getToken().catch(() => null) : null;
      const res = await verifyPassportUnboxing(
        code,
        {
          serial_number: serialInput.trim(),
          qr_sig: sigParam || undefined,
          seal_intact: sealIntact,
          buyer_notes: unboxingNotes.trim() || undefined
        },
        token
      );
      setUnboxingResult(res);
      await loadPassport();
    } catch (err) {
      setUnboxingError(err?.message || 'Could not record unboxing verification.');
    } finally {
      setUnboxingBusy(false);
    }
  }

  if (loading) {
    return (
      <main id="main-content" className="cp-shell passport-page">
        <div className="cp-card passport-static-001">
          <div className="cp-kicker">CraftProof Trust Network</div>
          <h1 className="passport-static-002">
            Verifying Craft Passport
          </h1>
          <p className="passport-static-003">Loading Digital Craft Passport <strong>{code}</strong>…</p>
        </div>
      </main>
    );
  }

  if (error || !passport) {
    return (
      <main id="main-content" className="cp-shell passport-page">
        <div className="cp-card passport-static-004">
          <div className="cp-kicker">CraftProof Passport Lookup</div>
          <h1 className="passport-static-002">
            Passport Not Found
          </h1>
          <p className="passport-static-005">{error || `No Craft Passport exists for code ${code}.`}</p>
          <Link to="/" className="cp-btn cp-btn-primary">Return to Marketplace</Link>
        </div>
      </main>
    );
  }

  const { product, artisan, verified_claims, unverified_claims, fair_craft_breakdown, verification_timeline } = passport;

  return (
    <main id="main-content" className="cp-shell passport-page">
      {/* Top Hero Banner with Live QR Code */}
      <section className="cp-card-emerald passport-static-006">
        <div className="passport-static-007">
          <div className="passport-static-008">
            <div className="cp-kicker">HunarLink CraftProof &middot; Living Digital Craft Passport</div>
            <h1 className="passport-static-009">
              {product.name}
            </h1>
            <div className="passport-static-010">
              <span className={`cp-badge cp-badge--${passport.overall_trust_level}`}>
                Status: {formatStatus(passport.overall_trust_level)}
              </span>
              <span className="passport-static-011">
                Passport ID: <strong className="passport-static-012">{passport.passport_code}</strong>
              </span>
              <span className="passport-static-011">
                &middot; {passport.summary_counts.verified_count} Verified / {passport.summary_counts.total_claims} Claims
              </span>
            </div>
            <p className="passport-static-013">
              Workshop: <strong>{artisan.store_name}</strong> ({artisan.workshop_district || product.origin_location}) &middot;{' '}
              Craft: <strong>{product.manufacturing_process}</strong> &middot; Direct Price:{' '}
              <strong>{product.selling_price_inr ? inr(product.selling_price_inr) : 'Contact Artisan'}</strong>
            </p>
            <div className="passport-static-014">
              {product.product_id && (
                <Link to={`/product?id=${encodeURIComponent(product.product_id)}`} className="cp-btn cp-btn-saffron cp-btn-sm">
                  View Product Page &rarr;
                </Link>
              )}
              <button type="button" className="cp-btn cp-btn-sm passport-static-015"  onClick={loadPassport}>
                Refresh Live Status
              </button>
            </div>
          </div>

          <div className="cp-qr-box">
            <img
              src={passportQrSvgUrl(passport.passport_code)}
              alt={`QR Code for Craft Passport ${passport.passport_code}`}
              width="132"
              height="132"
            loading="lazy" decoding="async" />
            <span className="passport-static-016">
              {passport.passport_code}
            </span>
            <span className="passport-static-017">Scan to verify live</span>
          </div>
        </div>
      </section>

      {/* Hard Trust Disclosure Banner */}
      <div className="cp-disclaimer-banner u-mb-18">
        <strong>Zero-Hallucination Trust Boundary:</strong> {passport.trust_disclosure}
      </div>

      {/* Explicit Two-Column Provenance Split: Independently Verified vs Seller Declared */}
      <section className="cp-grid-2 u-mb-18">
        <div className="cp-card">
          <div className="cp-kicker passport-static-018">Independently Verified Facts ({verified_claims.length})</div>
          <h2 className="passport-static-019">
            Human &amp; Third-Party Verified Claims
          </h2>
          {verified_claims.length === 0 ? (
            <div className="passport-static-020">
              <strong>No claims have been independently verified yet.</strong> All statements for this craft are currently
              Artisan Declarations awaiting evidence review by a human HunarLink verifier.
            </div>
          ) : (
            verified_claims.map((cl) => (
              <div key={cl.claim_id} className="cp-claim-item cp-claim-item--verified">
                <div className="passport-static-021">
                  <strong className="passport-static-022">{cl.claim_title}</strong>
                  <span className={`cp-badge cp-badge--${cl.verification_status}`}>
                    {formatStatus(cl.verification_status)}
                  </span>
                </div>
                <div className="passport-static-023">{cl.claim_value}</div>
                {cl.verified_by_authority && (
                  <div className="passport-static-024">
                    Verified by: <strong>{cl.verified_by_authority}</strong>
                    {cl.verified_at ? ` on ${new Date(cl.verified_at).toLocaleDateString('en-IN')}` : ''}
                  </div>
                )}
                {cl.decision_notes && (
                  <div className="passport-static-025">
                    Reviewer note: {cl.decision_notes}
                  </div>
                )}
                {cl.evidence?.length > 0 && (
                  <div className="passport-static-026">
                    {cl.evidence.map((ev) => (
                      <div key={ev.evidence_id} className="passport-static-027">
                        Proof: <strong>{ev.evidence_type}</strong> {ev.original_filename || ev.caption || ''}
                        {ev.sha256_hash && <span className="passport-static-012"> (SHA-256: {ev.sha256_hash.slice(0, 12)}…)</span>}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            ))
          )}
        </div>

        <div className="cp-card">
          <div className="cp-kicker">Artisan Declarations &amp; Pending Review ({unverified_claims.length})</div>
          <h2 className="passport-static-019">
            Unverified / Seller-Declared Claims
          </h2>
          {unverified_claims.length === 0 ? (
            <div className="passport-static-028">
              All recorded claims on this Craft Passport have been independently verified.
            </div>
          ) : (
            unverified_claims.map((cl) => (
              <div
                key={cl.claim_id}
                className={`cp-claim-item ${cl.verification_status === 'REJECTED' ? 'cp-claim-item--rejected' : 'cp-claim-item--unverified'}`}>
                <div className="passport-static-021">
                  <strong className="passport-static-022">{cl.claim_title}</strong>
                  <span className={`cp-badge cp-badge--${cl.verification_status}`}>
                    {formatStatus(cl.verification_status)}
                  </span>
                </div>
                <div className="passport-static-029">{cl.claim_value}</div>
                <div className="passport-static-030">
                  Source: {formatStatus(cl.claim_source)} &middot; Supporting files attached: <strong>{cl.evidence?.length || 0}</strong>
                </div>
                {cl.decision_notes && (
                  <div className="passport-static-031">
                    Note: {cl.decision_notes}
                  </div>
                )}
                {cl.evidence?.length > 0 && (
                  <div className="passport-static-032">
                    {cl.evidence.map((ev) => (
                      <div key={ev.evidence_id}>
                        Submitted: <strong>{ev.evidence_type}</strong> {ev.original_filename || ev.caption || ''}
                        {ev.sha256_hash && <span className="passport-static-012"> (SHA-256: {ev.sha256_hash.slice(0, 12)}…)</span>}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            ))
          )}
        </div>
      </section>

      {/* Fair-Craft Value Breakdown + Physical Inspection Guide */}
      {fair_craft_breakdown && (
        <section className="cp-grid-2 u-mb-18">
          <div className="cp-card">
            <div className="cp-kicker">Why Genuine Handmade Costs This</div>
            <h2 className="passport-section-heading passport-section-heading--compact">
              Fair-Craft Value Breakdown
            </h2>
            <p className="passport-static-033">
              {fair_craft_breakdown.fairness_summary}
            </p>
            <div className="cp-grid-3 passport-static-034">
              <div className="passport-metric-card">
                <div className="passport-metric-label">Est. Work-Days</div>
                <div className="passport-static-035">
                  {fair_craft_breakdown.estimated_craft_days} days
                </div>
              </div>
              <div className="passport-metric-card">
                <div className="passport-metric-label">Direct to Artisan</div>
                <div className="passport-static-036">
                  {fair_craft_breakdown.direct_to_artisan_pct}%
                </div>
              </div>
              <div className="passport-metric-card">
                <div className="passport-metric-label">Middleman Cut Saved</div>
                <div className="passport-static-037">
                  {inr(fair_craft_breakdown.middleman_markup_avoided_inr)}
                </div>
              </div>
            </div>
          </div>

          <div className="cp-card">
            <div className="cp-kicker">Buyer Protection At Delivery</div>
            <h2 className="passport-section-heading passport-section-heading--compact">
              Physical Authenticity Inspection Guide
            </h2>
            <ul className="passport-static-038">
              {(fair_craft_breakdown.physical_inspection_guide || []).map((tip, idx) => (
                <li key={idx} className="passport-static-039">{tip}</li>
              ))}
            </ul>
          </div>
        </section>
      )}

      {/* Physical Unboxing & Tamper-Seal Verification */}
      <section className="cp-card u-mb-18">
        <div className="passport-static-040">
          <div>
            <div className="cp-kicker">Delivered Box Check &bull; Anti-Counterfeit Tag</div>
            <h2 className="passport-static-041">
              Physical Unboxing &amp; Tamper-Seal Verification
            </h2>
          </div>
          {passport.unboxing_summary && (
            <div className="passport-static-042">
              Verified checks: <strong>{passport.unboxing_summary.verified_count}</strong> &middot;{' '}
              Flagged: <strong>{passport.unboxing_summary.flagged_count}</strong>
            </div>
          )}
        </div>
        <p className="passport-static-043">
          Enter the physical security tag serial printed on the CraftProof seal inside your parcel
          (format <code>HL-TAG-…</code>) and confirm whether the tamper-evident seal arrived intact.
        </p>

        <form onSubmit={handleUnboxingSubmit} className="passport-static-044">
          <div className="passport-static-045">
            <div className="passport-static-046">
              <label htmlFor="cp-unbox-serial" className="passport-static-047">
                Physical Tag Serial Number *
              </label>
              <input
                id="cp-unbox-serial"
                type="text"
                className="up-input passport-static-048"
                required
                placeholder={passport.serial_number ? `e.g. ${passport.serial_number}` : 'e.g. HL-TAG-8A4C2F91B0'}
                value={serialInput}
                onChange={(e) => setSerialInput(e.target.value)}

              />
            </div>

            <label htmlFor="cp-unbox-seal" className="passport-static-049">
              <input
                id="cp-unbox-seal"
                type="checkbox"
                checked={sealIntact}
                onChange={(e) => setSealIntact(e.target.checked)}
              />
              Tamper-evident seal arrived intact
            </label>
          </div>

          <div>
            <label htmlFor="cp-unbox-notes" className="passport-static-047">
              Unboxing Inspection Notes (optional)
            </label>
            <input
              id="cp-unbox-notes"
              type="text"
              className="up-input passport-static-048"
              placeholder="Note parcel condition, weave inspection observations, or seal discrepancy..."
              value={unboxingNotes}
              onChange={(e) => setUnboxingNotes(e.target.value)}

            />
          </div>

          <div className="passport-static-050">
            <button type="submit" className="cp-btn cp-btn-primary" disabled={unboxingBusy}>
              {unboxingBusy ? 'Verifying Tag…' : 'Verify Physical Craft Tag'}
            </button>
            {passport.qr_verification?.signature_checked && (
              <span className="passport-static-051" style={{ color: passport.qr_verification.signature_valid ? 'var(--color-passport-success)' : 'var(--color-passport-danger-strong)' }}>
                QR HMAC Signature: {passport.qr_verification.signature_valid ? 'Valid' : 'Invalid'}
              </span>
            )}
          </div>
        </form>

        {unboxingError && (
          <div className="passport-static-052">
            {unboxingError}
          </div>
        )}

        {unboxingResult && (
          <div
            className="passport-static-053" style={{ background: unboxingResult.unboxing_status === 'VERIFIED_AUTHENTIC' ? 'var(--color-passport-success-bg)' : 'var(--color-passport-danger-bg)', border: `1px solid ${unboxingResult.unboxing_status === 'VERIFIED_AUTHENTIC' ? 'var(--color-passport-success-border)' : 'var(--color-passport-danger-border)'}`, color: unboxingResult.unboxing_status === 'VERIFIED_AUTHENTIC' ? 'var(--color-passport-green-deep)' : 'var(--color-passport-danger)' }}>
            <strong>Status: {formatStatus(unboxingResult.unboxing_status)}</strong> — {unboxingResult.message}
          </div>
        )}
      </section>

      {/* Immutable Verification Audit Timeline */}
      <section className="cp-card passport-static-054">
        <div className="cp-kicker">Immutable Audit Ledger</div>
        <h2 className="passport-section-heading passport-section-heading--spaced">
          Verification &amp; Provenance Timeline ({verification_timeline.length})
        </h2>
        {verification_timeline.map((ev) => (
          <div
            key={ev.event_id}
            className={`cp-timeline-item ${
              ['HUMAN_VERIFIED', 'THIRD_PARTY_VERIFIED'].includes(ev.to_status)
                ? 'cp-timeline-item--verified'
                : ''
            }`}>
            <div className="passport-static-055">
              <strong className="passport-static-056">{ev.event_type.replace(/_/g, ' ')}</strong>
              <span className="cp-badge cp-badge--NOT_ESTABLISHED passport-static-057">
                Actor: {ev.actor_type}
              </span>
              {ev.to_status && (
                <span className={`cp-badge cp-badge--${ev.to_status} passport-static-057`}>
                  {formatStatus(ev.to_status)}
                </span>
              )}
              <span className="passport-static-058">
                {ev.created_at ? new Date(ev.created_at).toLocaleString('en-IN') : ''}
              </span>
            </div>
            <div className="passport-static-059">{ev.summary}</div>
          </div>
        ))}
      </section>
    </main>
  );
}
