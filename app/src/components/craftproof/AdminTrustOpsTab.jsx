import React, { useCallback, useEffect, useState } from 'react';
import {
  decideReturnRequest,
  fetchAdminAnalyticsSummary,
  fetchAdminPayouts,
  fetchAdminReturns,
  holdAdminPayout,
  releaseAdminPayout,
  runAdminRetentionPurge
} from '../../services/apiClient.js';
import './AdminTrustOpsTab.inline.css';

const inr = (n) => '₹' + Number(n || 0).toLocaleString('en-IN', { maximumFractionDigits: 2 });

export default function AdminTrustOpsTab({ adminToken, toast }) {
  const [analytics, setAnalytics] = useState(null);
  const [payouts, setPayouts] = useState([]);
  const [returns, setReturns] = useState([]);
  const [retentionResult, setRetentionResult] = useState(null);
  const [reasonNote, setReasonNote] = useState('');
  const [busyId, setBusyId] = useState('');
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    if (!adminToken) return;
    setLoading(true);
    try {
      const [anRes, payRes, retRes] = await Promise.all([
        fetchAdminAnalyticsSummary(adminToken).catch(() => null),
        fetchAdminPayouts(adminToken).catch(() => ({ items: [] })),
        fetchAdminReturns(adminToken).catch(() => ({ items: [] }))
      ]);
      setAnalytics(anRes);
      setPayouts(payRes.items || []);
      setReturns(retRes.items || []);
    } catch (err) {
      if (toast) toast(err?.message || 'Could not load Trust Ops data.', 'error');
    } finally {
      setLoading(false);
    }
  }, [adminToken, toast]);

  useEffect(() => {
    load();
  }, [load]);

  async function handleHoldPayout(payoutId) {
    setBusyId(payoutId);
    try {
      await holdAdminPayout(
        payoutId,
        reasonNote.trim() || 'Placed on escrow hold by HunarLink Operations Admin',
        adminToken
      );
      if (toast) toast('Payout placed ON_HOLD in escrow.', 'success');
      await load();
    } catch (err) {
      if (toast) toast(err?.message || 'Could not hold payout.', 'error');
    } finally {
      setBusyId('');
    }
  }

  async function handleReleasePayout(payout, forceOverride = false) {
    setBusyId(payout.payout_id);
    try {
      await releaseAdminPayout(
        payout.payout_id,
        {
          settle_immediately: true,
          force_override: forceOverride,
          reason:
            reasonNote.trim() ||
            (forceOverride ? 'Admin verified dispute resolution override' : 'Escrow verification complete')
        },
        adminToken
      );
      if (toast) toast(`Payout ${payout.payout_reference} released and settled!`, 'success');
      await load();
    } catch (err) {
      if (toast) toast(err?.message || 'Could not release payout.', 'error');
    } finally {
      setBusyId('');
    }
  }

  async function handleReturnTransition(retId, targetStatus) {
    setBusyId(retId);
    try {
      await decideReturnRequest(
        retId,
        {
          target_status: targetStatus,
          notes: reasonNote.trim() || `Admin transitioned return to ${targetStatus}.`
        },
        adminToken
      );
      if (toast) toast(`Return updated to ${targetStatus}.`, 'success');
      await load();
    } catch (err) {
      if (toast) toast(err?.message || 'Could not update return status.', 'error');
    } finally {
      setBusyId('');
    }
  }

  async function handleRetentionRun(execute) {
    setBusyId('retention');
    try {
      const res = await runAdminRetentionPurge({ execute }, adminToken);
      setRetentionResult(res);
      if (toast) {
        toast(
          execute ? 'DPDP retention purge executed.' : 'DPDP retention purge dry-run completed.',
          'success'
        );
      }
    } catch (err) {
      if (toast) toast(err?.message || 'Retention purge failed.', 'error');
    } finally {
      setBusyId('');
    }
  }

  return (
    <div className="components-craftproof-admintrustopstab-static-001" >
      {/* BI Analytics Summary */}
      <section className="fk-panel-card components-craftproof-admintrustopstab-static-002" >
        <div className="components-craftproof-admintrustopstab-static-003" >
          <div>
            <h2 className="components-craftproof-admintrustopstab-static-004" >Buyer Trust BI &amp; Escrow Operations</h2>
            <p className="components-craftproof-admintrustopstab-static-005" >
              Live marketplace metrics, escrow payout holds, customer return moderation, and DPDP retention controls.
            </p>
          </div>
          <div className="components-craftproof-admintrustopstab-static-006" >
            <button
              type="button"
              className="btn-orange-outline"
              disabled={busyId === 'retention'}
              onClick={() => handleRetentionRun(false)}
            >
              Retention Dry-Run
            </button>
            <button
              type="button"
              className="btn-orange"
              disabled={busyId === 'retention'}
              onClick={() => handleRetentionRun(true)}
            >
              Run Retention Purge
            </button>
          </div>
        </div>

        {analytics && (
          <div className="components-craftproof-admintrustopstab-static-007" >
            <div className="components-craftproof-admintrustopstab-static-008" >
              <div className="components-craftproof-admintrustopstab-static-009" >Captured GMV</div>
              <div className="components-craftproof-admintrustopstab-static-010" >{inr(analytics.captured_gmv_inr)}</div>
            </div>
            <div className="components-craftproof-admintrustopstab-static-011" >
              <div className="components-craftproof-admintrustopstab-static-009" >Escrow Held</div>
              <div className="components-craftproof-admintrustopstab-static-012" >{inr(analytics.escrow_held_inr)}</div>
            </div>
            <div className="components-craftproof-admintrustopstab-static-013" >
              <div className="components-craftproof-admintrustopstab-static-009" >Escrow Settled</div>
              <div className="components-craftproof-admintrustopstab-static-014" >{inr(analytics.escrow_settled_inr)}</div>
            </div>
            <div className="components-craftproof-admintrustopstab-static-008" >
              <div className="components-craftproof-admintrustopstab-static-009" >Open Returns</div>
              <div className="components-craftproof-admintrustopstab-static-010" >{analytics.open_returns_count}</div>
            </div>
            <div className="components-craftproof-admintrustopstab-static-008" >
              <div className="components-craftproof-admintrustopstab-static-009" >Unboxing Authentic / Total</div>
              <div className="components-craftproof-admintrustopstab-static-010" >
                {analytics.craftproof_unboxing?.authentic_checks || 0} / {analytics.craftproof_unboxing?.total_checks || 0}
              </div>
            </div>
            <div className="components-craftproof-admintrustopstab-static-008" >
              <div className="components-craftproof-admintrustopstab-static-009" >B2B RFQs / Accepted</div>
              <div className="components-craftproof-admintrustopstab-static-010" >
                {analytics.b2b_quotes?.rfqs_total || 0} / {analytics.b2b_quotes?.quotes_accepted_or_converted || 0}
              </div>
            </div>
          </div>
        )}

        {retentionResult && (
          <div className="components-craftproof-admintrustopstab-static-015" >
            <strong>Retention {retentionResult.executed ? 'Executed' : 'Dry Run'}:</strong>{' '}
            {retentionResult.login_logs_purged} login logs, {retentionResult.orphan_scans_purged} orphan scans,{' '}
            {retentionResult.webhook_events_purged} webhooks.
          </div>
        )}

        <div className="components-craftproof-admintrustopstab-static-016" >
          <label htmlFor="admin-trust-reason" className="components-craftproof-admintrustopstab-static-017" >
            Audit Reason / Operator Note (for Hold, Release Override, or Return Decision)
          </label>
          <input
            id="admin-trust-reason"
            type="text"
            className="up-input components-craftproof-admintrustopstab-static-018"
            placeholder="Optional audit note (min 10 chars when overriding escrow blocks)..."
            value={reasonNote}
            onChange={(e) => setReasonNote(e.target.value)}
          />
        </div>
      </section>

      {/* Escrow Payouts */}
      <section className="fk-panel-card components-craftproof-admintrustopstab-static-002" >
        <h3 className="components-craftproof-admintrustopstab-static-019" >Artisan Payout Escrow Queue ({payouts.length})</h3>
        {loading ? (
          <p className="components-craftproof-admintrustopstab-static-020" >Loading escrow payouts…</p>
        ) : payouts.length === 0 ? (
          <p className="components-craftproof-admintrustopstab-static-020" >No payout obligations created yet.</p>
        ) : (
          <div className="components-craftproof-admintrustopstab-static-021" >
            <table className="components-craftproof-admintrustopstab-static-022" >
              <thead>
                <tr className="components-craftproof-admintrustopstab-static-023" >
                  <th className="components-craftproof-admintrustopstab-static-024" >Reference</th>
                  <th className="components-craftproof-admintrustopstab-static-024" >Recipient</th>
                  <th className="components-craftproof-admintrustopstab-static-024" >Order</th>
                  <th className="components-craftproof-admintrustopstab-static-024" >Net Payout</th>
                  <th className="components-craftproof-admintrustopstab-static-024" >Status</th>
                  <th className="components-craftproof-admintrustopstab-static-024" >Actions</th>
                </tr>
              </thead>
              <tbody>
                {payouts.map((p) => (
                  <tr key={p.payout_id} className="components-craftproof-admintrustopstab-static-025" >
                    <td className="components-craftproof-admintrustopstab-static-026" >{p.payout_reference}</td>
                    <td className="components-craftproof-admintrustopstab-static-024" >{p.recipient_name || p.recipient_type}</td>
                    <td className="components-craftproof-admintrustopstab-static-024" >{p.order_number || '—'}</td>
                    <td className="components-craftproof-admintrustopstab-static-027" >{inr(p.net_payout_amount)}</td>
                    <td className="components-craftproof-admintrustopstab-static-024" >
                      <strong>{p.payout_status}</strong>
                      {p.escrow_blocked && (
                        <div className="components-craftproof-admintrustopstab-static-028" >
                          Dispute hold ({p.open_return_count} returns / {p.unboxing_alert_count} unboxing alerts)
                        </div>
                      )}
                    </td>
                    <td className="components-craftproof-admintrustopstab-static-029" >
                      {p.payout_status !== 'SETTLED' && p.payout_status !== 'ON_HOLD' && (
                        <button
                          type="button"
                          className="btn-orange-outline components-craftproof-admintrustopstab-static-030"
                          disabled={busyId === p.payout_id}
                          onClick={() => handleHoldPayout(p.payout_id)}>
                          Hold
                        </button>
                      )}
                      {p.payout_status !== 'SETTLED' && (
                        <button
                          type="button"
                          className="btn-orange components-craftproof-admintrustopstab-static-030"
                          disabled={busyId === p.payout_id}
                          onClick={() => handleReleasePayout(p, p.escrow_blocked)}>
                          {p.escrow_blocked ? 'Override & Settle' : 'Release & Settle'}
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {/* Customer Return Requests */}
      <section className="fk-panel-card components-craftproof-admintrustopstab-static-002" >
        <h3 className="components-craftproof-admintrustopstab-static-019" >Customer Return &amp; Dispute Queue ({returns.length})</h3>
        {returns.length === 0 ? (
          <p className="components-craftproof-admintrustopstab-static-020" >No return requests filed yet.</p>
        ) : (
          <div className="components-craftproof-admintrustopstab-static-031" >
            {returns.map((r) => (
              <div
                key={r.return_id} className="components-craftproof-admintrustopstab-static-032">
                <div className="components-craftproof-admintrustopstab-static-033" >
                  <strong>{r.return_number} &middot; {r.order_number || r.retail_order_id}</strong>
                  <strong>{r.return_status}</strong>
                </div>
                <div className="components-craftproof-admintrustopstab-static-034" >
                  Reason: <strong>{r.reason_code}</strong> ({inr(r.requested_refund_amount)}) — {r.reason_details}
                </div>
                <div className="components-craftproof-admintrustopstab-static-035" >
                  {r.return_status === 'REQUESTED' && (
                    <>
                      <button
                        type="button"
                        className="btn-orange components-craftproof-admintrustopstab-static-036"
                        disabled={busyId === r.return_id}
                        onClick={() => handleReturnTransition(r.return_id, 'APPROVED')}>
                        Approve
                      </button>
                      <button
                        type="button"
                        className="btn-orange-outline components-craftproof-admintrustopstab-static-036"
                        disabled={busyId === r.return_id}
                        onClick={() => handleReturnTransition(r.return_id, 'REJECTED')}>
                        Reject
                      </button>
                    </>
                  )}
                  {r.return_status === 'APPROVED' && (
                    <button
                      type="button"
                      className="btn-orange components-craftproof-admintrustopstab-static-036"
                      disabled={busyId === r.return_id}
                      onClick={() => handleReturnTransition(r.return_id, 'RECEIVED')}>
                      Mark Received
                    </button>
                  )}
                  {r.return_status === 'RECEIVED' && (
                    <button
                      type="button"
                      className="btn-orange components-craftproof-admintrustopstab-static-036"
                      disabled={busyId === r.return_id}
                      onClick={() => handleReturnTransition(r.return_id, 'INSPECTED')}>
                      Mark Inspected
                    </button>
                  )}
                  {r.return_status === 'INSPECTED' && (
                    <button
                      type="button"
                      className="btn-orange components-craftproof-admintrustopstab-static-036"
                      disabled={busyId === r.return_id}
                      onClick={() => handleReturnTransition(r.return_id, 'REFUND_INITIATED')}>
                      Initiate Refund
                    </button>
                  )}
                  {r.return_status === 'REFUND_INITIATED' && (
                    <button
                      type="button"
                      className="btn-orange components-craftproof-admintrustopstab-static-036"
                      disabled={busyId === r.return_id}
                      onClick={() => handleReturnTransition(r.return_id, 'CLOSED')}>
                      Close Return
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
