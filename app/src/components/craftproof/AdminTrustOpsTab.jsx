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
    <div style={{ display: 'grid', gap: '1.1rem' }}>
      {/* BI Analytics Summary */}
      <section className="fk-panel-card" style={{ padding: '1.25rem' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: 10, marginBottom: '0.85rem' }}>
          <div>
            <h2 style={{ margin: 0 }}>Buyer Trust BI &amp; Escrow Operations</h2>
            <p style={{ margin: '4px 0 0', fontSize: '0.84rem', opacity: 0.75 }}>
              Live marketplace metrics, escrow payout holds, customer return moderation, and DPDP retention controls.
            </p>
          </div>
          <div style={{ display: 'flex', gap: 8 }}>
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
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(170px, 1fr))', gap: '0.75rem', marginBottom: '0.85rem' }}>
            <div style={{ padding: '0.85rem', borderRadius: 10, background: '#faf7f2' }}>
              <div style={{ fontSize: '0.74rem', opacity: 0.7 }}>Captured GMV</div>
              <div style={{ fontSize: '1.2rem', fontWeight: 700 }}>{inr(analytics.captured_gmv_inr)}</div>
            </div>
            <div style={{ padding: '0.85rem', borderRadius: 10, background: '#fff7ed' }}>
              <div style={{ fontSize: '0.74rem', opacity: 0.7 }}>Escrow Held</div>
              <div style={{ fontSize: '1.2rem', fontWeight: 700, color: '#9a3412' }}>{inr(analytics.escrow_held_inr)}</div>
            </div>
            <div style={{ padding: '0.85rem', borderRadius: 10, background: '#ecfdf5' }}>
              <div style={{ fontSize: '0.74rem', opacity: 0.7 }}>Escrow Settled</div>
              <div style={{ fontSize: '1.2rem', fontWeight: 700, color: '#166534' }}>{inr(analytics.escrow_settled_inr)}</div>
            </div>
            <div style={{ padding: '0.85rem', borderRadius: 10, background: '#faf7f2' }}>
              <div style={{ fontSize: '0.74rem', opacity: 0.7 }}>Open Returns</div>
              <div style={{ fontSize: '1.2rem', fontWeight: 700 }}>{analytics.open_returns_count}</div>
            </div>
            <div style={{ padding: '0.85rem', borderRadius: 10, background: '#faf7f2' }}>
              <div style={{ fontSize: '0.74rem', opacity: 0.7 }}>Unboxing Authentic / Total</div>
              <div style={{ fontSize: '1.2rem', fontWeight: 700 }}>
                {analytics.craftproof_unboxing?.authentic_checks || 0} / {analytics.craftproof_unboxing?.total_checks || 0}
              </div>
            </div>
            <div style={{ padding: '0.85rem', borderRadius: 10, background: '#faf7f2' }}>
              <div style={{ fontSize: '0.74rem', opacity: 0.7 }}>B2B RFQs / Accepted</div>
              <div style={{ fontSize: '1.2rem', fontWeight: 700 }}>
                {analytics.b2b_quotes?.rfqs_total || 0} / {analytics.b2b_quotes?.quotes_accepted_or_converted || 0}
              </div>
            </div>
          </div>
        )}

        {retentionResult && (
          <div style={{ padding: '0.75rem 1rem', borderRadius: 8, background: '#f0fdf4', border: '1px solid #bbf7d0', fontSize: '0.82rem' }}>
            <strong>Retention {retentionResult.executed ? 'Executed' : 'Dry Run'}:</strong>{' '}
            {retentionResult.login_logs_purged} login logs, {retentionResult.orphan_scans_purged} orphan scans,{' '}
            {retentionResult.webhook_events_purged} webhooks.
          </div>
        )}

        <div style={{ marginTop: '0.75rem' }}>
          <label htmlFor="admin-trust-reason" style={{ display: 'block', fontSize: '0.78rem', fontWeight: 700, marginBottom: 4 }}>
            Audit Reason / Operator Note (for Hold, Release Override, or Return Decision)
          </label>
          <input
            id="admin-trust-reason"
            type="text"
            className="up-input"
            placeholder="Optional audit note (min 10 chars when overriding escrow blocks)..."
            value={reasonNote}
            onChange={(e) => setReasonNote(e.target.value)}
            style={{ width: '100%', maxWidth: 540, padding: '0.5rem 0.75rem' }}
          />
        </div>
      </section>

      {/* Escrow Payouts */}
      <section className="fk-panel-card" style={{ padding: '1.25rem' }}>
        <h3 style={{ marginTop: 0 }}>Artisan Payout Escrow Queue ({payouts.length})</h3>
        {loading ? (
          <p style={{ opacity: 0.7 }}>Loading escrow payouts…</p>
        ) : payouts.length === 0 ? (
          <p style={{ opacity: 0.7 }}>No payout obligations created yet.</p>
        ) : (
          <div style={{ overflowX: 'auto' }}>
            <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.84rem' }}>
              <thead>
                <tr style={{ textAlign: 'left', borderBottom: '1px solid rgba(0,0,0,0.1)' }}>
                  <th style={{ padding: '0.5rem' }}>Reference</th>
                  <th style={{ padding: '0.5rem' }}>Recipient</th>
                  <th style={{ padding: '0.5rem' }}>Order</th>
                  <th style={{ padding: '0.5rem' }}>Net Payout</th>
                  <th style={{ padding: '0.5rem' }}>Status</th>
                  <th style={{ padding: '0.5rem' }}>Actions</th>
                </tr>
              </thead>
              <tbody>
                {payouts.map((p) => (
                  <tr key={p.payout_id} style={{ borderBottom: '1px solid rgba(0,0,0,0.06)' }}>
                    <td style={{ padding: '0.5rem', fontFamily: 'monospace', fontSize: '0.76rem' }}>{p.payout_reference}</td>
                    <td style={{ padding: '0.5rem' }}>{p.recipient_name || p.recipient_type}</td>
                    <td style={{ padding: '0.5rem' }}>{p.order_number || '—'}</td>
                    <td style={{ padding: '0.5rem', fontWeight: 700 }}>{inr(p.net_payout_amount)}</td>
                    <td style={{ padding: '0.5rem' }}>
                      <strong>{p.payout_status}</strong>
                      {p.escrow_blocked && (
                        <div style={{ fontSize: '0.72rem', color: '#b91c1c' }}>
                          Dispute hold ({p.open_return_count} returns / {p.unboxing_alert_count} unboxing alerts)
                        </div>
                      )}
                    </td>
                    <td style={{ padding: '0.5rem', display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                      {p.payout_status !== 'SETTLED' && p.payout_status !== 'ON_HOLD' && (
                        <button
                          type="button"
                          className="btn-orange-outline"
                          style={{ padding: '0.28rem 0.6rem', fontSize: '0.76rem' }}
                          disabled={busyId === p.payout_id}
                          onClick={() => handleHoldPayout(p.payout_id)}
                        >
                          Hold
                        </button>
                      )}
                      {p.payout_status !== 'SETTLED' && (
                        <button
                          type="button"
                          className="btn-orange"
                          style={{ padding: '0.28rem 0.6rem', fontSize: '0.76rem' }}
                          disabled={busyId === p.payout_id}
                          onClick={() => handleReleasePayout(p, p.escrow_blocked)}
                        >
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
      <section className="fk-panel-card" style={{ padding: '1.25rem' }}>
        <h3 style={{ marginTop: 0 }}>Customer Return &amp; Dispute Queue ({returns.length})</h3>
        {returns.length === 0 ? (
          <p style={{ opacity: 0.7 }}>No return requests filed yet.</p>
        ) : (
          <div style={{ display: 'grid', gap: '0.75rem' }}>
            {returns.map((r) => (
              <div
                key={r.return_id}
                style={{
                  padding: '0.85rem',
                  borderRadius: 10,
                  border: '1px solid rgba(0,0,0,0.1)',
                  background: '#faf7f2'
                }}
              >
                <div style={{ display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: 8 }}>
                  <strong>{r.return_number} &middot; {r.order_number || r.retail_order_id}</strong>
                  <strong>{r.return_status}</strong>
                </div>
                <div style={{ fontSize: '0.82rem', marginTop: 4 }}>
                  Reason: <strong>{r.reason_code}</strong> ({inr(r.requested_refund_amount)}) — {r.reason_details}
                </div>
                <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', marginTop: 8 }}>
                  {r.return_status === 'REQUESTED' && (
                    <>
                      <button
                        type="button"
                        className="btn-orange"
                        style={{ padding: '0.3rem 0.65rem', fontSize: '0.76rem' }}
                        disabled={busyId === r.return_id}
                        onClick={() => handleReturnTransition(r.return_id, 'APPROVED')}
                      >
                        Approve
                      </button>
                      <button
                        type="button"
                        className="btn-orange-outline"
                        style={{ padding: '0.3rem 0.65rem', fontSize: '0.76rem' }}
                        disabled={busyId === r.return_id}
                        onClick={() => handleReturnTransition(r.return_id, 'REJECTED')}
                      >
                        Reject
                      </button>
                    </>
                  )}
                  {r.return_status === 'APPROVED' && (
                    <button
                      type="button"
                      className="btn-orange"
                      style={{ padding: '0.3rem 0.65rem', fontSize: '0.76rem' }}
                      disabled={busyId === r.return_id}
                      onClick={() => handleReturnTransition(r.return_id, 'RECEIVED')}
                    >
                      Mark Received
                    </button>
                  )}
                  {r.return_status === 'RECEIVED' && (
                    <button
                      type="button"
                      className="btn-orange"
                      style={{ padding: '0.3rem 0.65rem', fontSize: '0.76rem' }}
                      disabled={busyId === r.return_id}
                      onClick={() => handleReturnTransition(r.return_id, 'INSPECTED')}
                    >
                      Mark Inspected
                    </button>
                  )}
                  {r.return_status === 'INSPECTED' && (
                    <button
                      type="button"
                      className="btn-orange"
                      style={{ padding: '0.3rem 0.65rem', fontSize: '0.76rem' }}
                      disabled={busyId === r.return_id}
                      onClick={() => handleReturnTransition(r.return_id, 'REFUND_INITIATED')}
                    >
                      Initiate Refund
                    </button>
                  )}
                  {r.return_status === 'REFUND_INITIATED' && (
                    <button
                      type="button"
                      className="btn-orange"
                      style={{ padding: '0.3rem 0.65rem', fontSize: '0.76rem' }}
                      disabled={busyId === r.return_id}
                      onClick={() => handleReturnTransition(r.return_id, 'CLOSED')}
                    >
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
