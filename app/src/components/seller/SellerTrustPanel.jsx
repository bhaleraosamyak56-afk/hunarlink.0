import React, { useCallback, useEffect, useState } from 'react';
import { useClerkBridge } from '../../data/clerkConfig.js';
import {
  canAttemptBackend,
  decideReturnRequest,
  fetchSellerPayouts,
  fetchSellerReturns
} from '../../services/apiClient.js';
import { formatINR } from '../../utils/legacy.js';
import './SellerTrustPanel.inline.css';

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
    <div className="components-seller-sellertrustpanel-static-001" >
      <div className="section-card">
        <div className="section-card-head">
          <div>
            <h3 className="section-card-title">Artisan Escrow Payouts</h3>
            <p className="u-muted components-seller-sellertrustpanel-static-002" >
              Order settlements stay in buyer-protection escrow (`ON_HOLD`) until delivery &amp; CraftProof unboxing pass with zero open returns.
            </p>
          </div>
          <span className="status-chip">{payouts.length} Payouts</span>
        </div>

        {payouts.length === 0 ? (
          <p className="u-muted components-seller-sellertrustpanel-static-003" >
            No database payout obligations recorded yet. Paid Razorpay orders automatically populate your escrow ledger here.
          </p>
        ) : (
          <div className="components-seller-sellertrustpanel-static-004" >
            <table className="components-seller-sellertrustpanel-static-005" >
              <thead>
                <tr className="components-seller-sellertrustpanel-static-006" >
                  <th className="components-seller-sellertrustpanel-static-007" >Payout Ref</th>
                  <th className="components-seller-sellertrustpanel-static-007" >Order</th>
                  <th className="components-seller-sellertrustpanel-static-007" >Net Payout</th>
                  <th className="components-seller-sellertrustpanel-static-007" >Escrow Status</th>
                  <th className="components-seller-sellertrustpanel-static-007" >Dispute Guard</th>
                </tr>
              </thead>
              <tbody>
                {payouts.map((p) => (
                  <tr key={p.payout_id} className="components-seller-sellertrustpanel-static-008" >
                    <td className="components-seller-sellertrustpanel-static-009" >{p.payout_reference}</td>
                    <td className="components-seller-sellertrustpanel-static-007" >{p.order_number || p.retail_order_id || '—'}</td>
                    <td className="components-seller-sellertrustpanel-static-010" >{formatINR(p.net_payout_amount)}</td>
                    <td className="components-seller-sellertrustpanel-static-007" >
                      <span className={`status-chip${p.payout_status === 'SETTLED' ? ' live' : ''}`}>
                        {p.payout_status}
                      </span>
                    </td>
                    <td className="components-seller-sellertrustpanel-static-011" >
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
            <p className="u-muted components-seller-sellertrustpanel-static-002" >
              Acknowledge and inspect buyer return claims directly synced to order escrow.
            </p>
          </div>
          <span className="status-chip">{returns.length} Returns</span>
        </div>

        {returns.length === 0 ? (
          <p className="u-muted components-seller-sellertrustpanel-static-003" >
            No customer return requests assigned to your workshop.
          </p>
        ) : (
          <div className="components-seller-sellertrustpanel-static-012" >
            {returns.map((r) => (
              <div
                key={r.return_id} className="components-seller-sellertrustpanel-static-013">
                <div className="components-seller-sellertrustpanel-static-014" >
                  <strong>{r.return_number} &middot; {r.order_number || r.retail_order_id}</strong>
                  <span className="status-chip">{r.return_status}</span>
                </div>
                <div className="components-seller-sellertrustpanel-static-015" >
                  Reason: <strong>{r.reason_code}</strong> — {r.reason_details}
                </div>
                <div className="components-seller-sellertrustpanel-static-016" >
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
