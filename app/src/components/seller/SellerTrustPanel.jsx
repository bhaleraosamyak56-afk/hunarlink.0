import React, { useCallback, useEffect, useState } from 'react';
import { useClerkBridge } from '../../data/clerkConfig.js';
import {
  canAttemptBackend,
  decideReturnRequest,
  fetchSellerPayouts,
  fetchSellerReturns
} from '../../services/apiClient.js';
import { formatINR } from '../../utils/legacy.js';

export default function SellerTrustPanel({ toast }) {
  const { getToken, isSignedIn } = useClerkBridge();
  const [payouts, setPayouts] = useState([]);
  const [returns, setReturns] = useState([]);
  const [busyId, setBusyId] = useState('');

  const load = useCallback(async () => {
    if (!canAttemptBackend() || !isSignedIn || !getToken) return;
    try {
      const token = await getToken();
      if (!token) return;
      const [pRes, rRes] = await Promise.all([
        fetchSellerPayouts(token).catch(() => ({ items: [] })),
        fetchSellerReturns(token).catch(() => ({ items: [] }))
      ]);
      setPayouts(pRes.items || []);
      setReturns(rRes.items || []);
    } catch {
      // static preview or unprovisioned seller profile
    }
  }, [getToken, isSignedIn]);

  useEffect(() => {
    load();
  }, [load]);

  async function transitionReturn(returnId, targetStatus) {
    if (!getToken) return;
    setBusyId(returnId);
    try {
      const token = await getToken();
      await decideReturnRequest(
        returnId,
        {
          target_status: targetStatus,
          notes: `Seller workshop updated return status to ${targetStatus}.`
        },
        token
      );
      if (toast) toast(`Return marked ${targetStatus}.`, 'success');
      await load();
    } catch (err) {
      if (toast) toast(err?.message || 'Could not update return status.', 'error');
    } finally {
      setBusyId('');
    }
  }

  return (
    <div style={{ display: 'grid', gap: '16px', marginTop: '18px' }}>
      <div className="section-card">
        <div className="section-card-head">
          <div>
            <h3 className="section-card-title">Artisan Escrow Payouts</h3>
            <p style={{ fontSize: '0.8rem', color: 'var(--text-500)' }}>
              Order settlements stay in buyer-protection escrow (`ON_HOLD`) until delivery &amp; CraftProof unboxing pass with zero open returns.
            </p>
          </div>
          <span className="status-chip">{payouts.length} Payouts</span>
        </div>

        {payouts.length === 0 ? (
          <p style={{ fontSize: '0.84rem', color: 'var(--text-500)', margin: 0 }}>
            No database payout obligations recorded yet. Paid Razorpay orders automatically populate your escrow ledger here.
          </p>
        ) : (
          <div style={{ overflowX: 'auto' }}>
            <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.84rem' }}>
              <thead>
                <tr style={{ textAlign: 'left', borderBottom: '1px solid rgba(0,0,0,0.1)' }}>
                  <th style={{ padding: '8px' }}>Payout Ref</th>
                  <th style={{ padding: '8px' }}>Order</th>
                  <th style={{ padding: '8px' }}>Net Payout</th>
                  <th style={{ padding: '8px' }}>Escrow Status</th>
                  <th style={{ padding: '8px' }}>Dispute Guard</th>
                </tr>
              </thead>
              <tbody>
                {payouts.map((p) => (
                  <tr key={p.payout_id} style={{ borderBottom: '1px solid rgba(0,0,0,0.06)' }}>
                    <td style={{ padding: '8px', fontFamily: 'monospace', fontSize: '0.76rem' }}>{p.payout_reference}</td>
                    <td style={{ padding: '8px' }}>{p.order_number || p.retail_order_id || '—'}</td>
                    <td style={{ padding: '8px', fontWeight: 700 }}>{formatINR(p.net_payout_amount)}</td>
                    <td style={{ padding: '8px' }}>
                      <span className={`status-chip${p.payout_status === 'SETTLED' ? ' live' : ''}`}>
                        {p.payout_status}
                      </span>
                    </td>
                    <td style={{ padding: '8px', fontSize: '0.78rem' }}>
                      {p.escrow_blocked
                        ? `Held (${p.open_return_count} returns, ${p.unboxing_alert_count} unboxing alerts)`
                        : 'Clear for release'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <div className="section-card">
        <div className="section-card-head">
          <div>
            <h3 className="section-card-title">Customer Return Requests</h3>
            <p style={{ fontSize: '0.8rem', color: 'var(--text-500)' }}>
              Acknowledge and inspect buyer return claims directly synced to order escrow.
            </p>
          </div>
          <span className="status-chip">{returns.length} Returns</span>
        </div>

        {returns.length === 0 ? (
          <p style={{ fontSize: '0.84rem', color: 'var(--text-500)', margin: 0 }}>
            No customer return requests assigned to your workshop.
          </p>
        ) : (
          <div style={{ display: 'grid', gap: '10px' }}>
            {returns.map((r) => (
              <div
                key={r.return_id}
                style={{
                  padding: '12px',
                  borderRadius: '10px',
                  border: '1px solid rgba(0,0,0,0.1)',
                  background: '#faf7f2'
                }}
              >
                <div style={{ display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: 8 }}>
                  <strong>{r.return_number} &middot; {r.order_number || r.retail_order_id}</strong>
                  <span className="status-chip">{r.return_status}</span>
                </div>
                <div style={{ fontSize: '0.82rem', marginTop: 4 }}>
                  Reason: <strong>{r.reason_code}</strong> — {r.reason_details}
                </div>
                <div style={{ display: 'flex', gap: 8, marginTop: 8, flexWrap: 'wrap' }}>
                  {r.return_status === 'REQUESTED' && (
                    <button
                      type="button"
                      className="btn-forest"
                      disabled={busyId === r.return_id}
                      onClick={() => transitionReturn(r.return_id, 'APPROVED')}
                    >
                      Approve Return
                    </button>
                  )}
                  {(r.return_status === 'APPROVED' || r.return_status === 'PICKUP_SCHEDULED') && (
                    <button
                      type="button"
                      className="btn-outline"
                      disabled={busyId === r.return_id}
                      onClick={() => transitionReturn(r.return_id, 'RECEIVED')}
                    >
                      Mark Parcel Received
                    </button>
                  )}
                  {r.return_status === 'RECEIVED' && (
                    <button
                      type="button"
                      className="btn-forest"
                      disabled={busyId === r.return_id}
                      onClick={() => transitionReturn(r.return_id, 'INSPECTED')}
                    >
                      Mark Inspected
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
