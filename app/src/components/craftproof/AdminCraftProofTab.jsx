import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  decideAdminCraftClaim,
  fetchAdminCraftClaims
} from '../../services/craftproofApi.js';
import './AdminCraftProofTab.inline.css';

const STATUS_FILTERS = [
  { id: '', label: 'All Claims' },
  { id: 'EVIDENCE_SUBMITTED', label: 'Evidence Submitted' },
  { id: 'SELLER_DECLARED', label: 'Seller Declared' },
  { id: 'UNDER_REVIEW', label: 'Under Review' },
  { id: 'HUMAN_VERIFIED', label: 'Human Verified' },
  { id: 'THIRD_PARTY_VERIFIED', label: 'Third-Party Verified' },
  { id: 'REJECTED', label: 'Rejected' }
];

export default function AdminCraftProofTab({ adminToken, toast }) {
  const [filter, setFilter] = useState('');
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState('');
  const [notesByClaim, setNotesByClaim] = useState({});
  const [authorityByClaim, setAuthorityByClaim] = useState({});

  const load = useCallback(async () => {
    if (!adminToken) return;
    setLoading(true);
    try {
      const res = await fetchAdminCraftClaims(adminToken, filter);
      setItems(res.items || []);
    } catch (err) {
      if (toast) toast(err?.message || 'Could not load CraftProof claims.', 'error');
    } finally {
      setLoading(false);
    }
  }, [adminToken, filter, toast]);

  useEffect(() => {
    load();
  }, [load]);

  async function submitDecision(claimId, decisionStatus) {
    const notes = (notesByClaim[claimId] || '').trim() || `Admin reviewed evidence and marked claim ${decisionStatus}.`;
    const authority = (authorityByClaim[claimId] || '').trim() || 'HunarLink Human Verification Desk';
    setBusyId(claimId);
    try {
      await decideAdminCraftClaim(
        claimId,
        {
          decision_status: decisionStatus,
          decision_notes: notes,
          verified_by_authority: authority
        },
        adminToken
      );
      if (toast) toast(`Claim updated to ${decisionStatus.replace(/_/g, ' ')} — live Passport refreshed!`, 'success');
      await load();
    } catch (err) {
      if (toast) toast(err?.message || 'Could not apply verification decision.', 'error');
    } finally {
      setBusyId('');
    }
  }

  return (
    <div className="section-card">
      <div className="section-card-head components-craftproof-admincraftprooftab-static-001" >
        <div>
          <h3 className="section-card-title">CraftProof &mdash; Human Claim Verification Desk</h3>
          <p className="u-muted components-craftproof-admincraftprooftab-static-002" >
            Only Human Administrators here can promote a product claim to{' '}
            <strong>HUMAN_VERIFIED</strong> or <strong>THIRD_PARTY_VERIFIED</strong> on the public QR Craft Passport.
          </p>
        </div>
        <button type="button" className="cp-btn cp-btn-outline cp-btn-sm" onClick={load} disabled={loading}>
          Refresh Queue
        </button>
      </div>

      <div className="components-craftproof-admincraftprooftab-static-003" >
        {STATUS_FILTERS.map((f) => (
          <button
            key={f.id || 'all'}
            type="button"
            className={`cp-btn cp-btn-sm ${filter === f.id ? 'cp-btn-primary' : 'cp-btn-outline'}`}
            onClick={() => setFilter(f.id)}
          >
            {f.label}
          </button>
        ))}
      </div>

      {loading ? (
        <p className="components-craftproof-admincraftprooftab-static-004" >Loading CraftProof claims…</p>
      ) : items.length === 0 ? (
        <p className="components-craftproof-admincraftprooftab-static-005" >No craft claims match this filter.</p>
      ) : (
        <div className="components-craftproof-admincraftprooftab-static-006" >
          {items.map((cl) => (
            <div key={cl.claim_id} className="cp-claim-item components-craftproof-admincraftprooftab-static-007" >
              <div className="u-row u-row--gap-2 u-row--start u-row--between u-row--wrap" >
                <div>
                  <div className="components-craftproof-admincraftprooftab-static-008" >
                    <strong>{cl.product_name}</strong> &middot; {cl.artisan_store_name} ({cl.artisan_district || 'J&K'}) &middot;{' '}
                    <Link to={`/passport/${cl.passport_code}`} target="_blank" rel="noreferrer" className="components-craftproof-admincraftprooftab-static-009" >
                      Open QR Passport ({cl.passport_code}) ↗
                    </Link>
                  </div>
                  <div className="components-craftproof-admincraftprooftab-static-010" >
                    [{cl.claim_type}] {cl.claim_title}: <span className="components-craftproof-admincraftprooftab-static-011" >{cl.claim_value}</span>
                  </div>
                </div>
                <span className={`cp-badge cp-badge--${cl.verification_status}`}>
                  {cl.verification_status.replace(/_/g, ' ')}
                </span>
              </div>

              {cl.evidence?.length > 0 ? (
                <div className="components-craftproof-admincraftprooftab-static-012" >
                  <strong>Attached Evidence ({cl.evidence.length}):</strong>
                  {cl.evidence.map((ev) => (
                    <div key={ev.evidence_id}>
                      &bull; {ev.evidence_type}: {ev.original_filename || ev.external_reference_url || ev.caption}
                      {ev.sha256_hash && <span className="components-craftproof-admincraftprooftab-static-013" > (SHA-256: {ev.sha256_hash.slice(0, 14)}…)</span>}
                    </div>
                  ))}
                </div>
              ) : (
                <div className="components-craftproof-admincraftprooftab-static-014" >
                  No supporting evidence file uploaded yet for this claim.
                </div>
              )}

              <div className="components-craftproof-admincraftprooftab-static-015" >
                <input
                  type="text"
                  aria-label="Human review notes"
                  placeholder="Mandatory human review notes (recorded on public timeline)..."
                  value={notesByClaim[cl.claim_id] ?? cl.decision_notes ?? ''}
                  onChange={(e) => setNotesByClaim({ ...notesByClaim, [cl.claim_id]: e.target.value })} className="components-craftproof-admincraftprooftab-static-016"
                />
                <input
                  type="text"
                  aria-label="Verification authority"
                  placeholder="Authority (e.g. CDI / HunarLink Desk)"
                  value={authorityByClaim[cl.claim_id] ?? cl.verified_by_authority ?? 'HunarLink Human Verification Desk'}
                  onChange={(e) => setAuthorityByClaim({ ...authorityByClaim, [cl.claim_id]: e.target.value })} className="components-craftproof-admincraftprooftab-static-016"
                />
              </div>

              <div className="components-craftproof-admincraftprooftab-static-017" >
                <button
                  type="button"
                  className="cp-btn cp-btn-primary cp-btn-sm"
                  disabled={busyId === cl.claim_id}
                  onClick={() => submitDecision(cl.claim_id, 'HUMAN_VERIFIED')}
                >
                  Approve (Human Verified)
                </button>
                <button
                  type="button"
                  className="cp-btn cp-btn-saffron cp-btn-sm"
                  disabled={busyId === cl.claim_id}
                  onClick={() => submitDecision(cl.claim_id, 'THIRD_PARTY_VERIFIED')}
                >
                  Third-Party Verified
                </button>
                <button
                  type="button"
                  className="cp-btn cp-btn-outline cp-btn-sm"
                  disabled={busyId === cl.claim_id}
                  onClick={() => submitDecision(cl.claim_id, 'NOT_ESTABLISHED')}
                >
                  Not Established
                </button>
                <button
                  type="button"
                  className="cp-btn cp-btn-danger cp-btn-sm"
                  disabled={busyId === cl.claim_id}
                  onClick={() => submitDecision(cl.claim_id, 'REJECTED')}
                >
                  Reject Claim
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
