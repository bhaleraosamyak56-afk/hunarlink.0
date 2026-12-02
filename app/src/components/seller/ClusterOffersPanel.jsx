import React, { useCallback, useEffect, useState } from 'react';
import {
  fetchSellerClusterOffers,
  respondSellerClusterOffer
} from '../../services/craftproofApi.js';
import './ClusterOffersPanel.inline.css';

const inr = (n) => '₹' + Number(n || 0).toLocaleString('en-IN');

export default function ClusterOffersPanel({ clerk, toast }) {
  const [offers, setOffers] = useState([]);
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState('');

  const loadOffers = useCallback(async () => {
    if (!clerk) return;
    setLoading(true);
    try {
      const token = await clerk.getToken();
      if (!token) return;
      const res = await fetchSellerClusterOffers(token);
      setOffers(res.items || []);
    } catch {
      // silent if backend offline
    } finally {
      setLoading(false);
    }
  }, [clerk]);

  useEffect(() => {
    loadOffers();
  }, [loadOffers]);

  async function handleRespond(matchId, decision) {
    setBusyId(matchId);
    try {
      const token = await clerk.getToken();
      await respondSellerClusterOffer(
        matchId,
        {
          decision,
          response_note:
            decision === 'ACCEPTED'
              ? 'Workshop confirmed capacity and raw material availability for this cluster batch.'
              : 'Workshop currently booked for this delivery window.'
        },
        token
      );
      if (toast) toast(`Bulk/Cluster offer ${decision.toLowerCase()}!`, 'success');
      await loadOffers();
    } catch (err) {
      if (toast) toast(err?.message || 'Could not update offer.', 'error');
    } finally {
      setBusyId('');
    }
  }

  return (
    <div className="section-card u-mb-18" >
      <div className="section-card-head">
        <div>
          <h3 className="section-card-title">Demand Bridge &mdash; Incoming Bulk &amp; Cluster Allocations</h3>
          <p className="u-muted components-seller-clusterofferspanel-static-001" >
            Direct corporate &amp; boutique orders matched deterministically to your workshop capacity (0% broker cut).
          </p>
        </div>
        <button type="button" className="cp-btn cp-btn-outline cp-btn-sm" onClick={loadOffers} disabled={loading}>
          Refresh
        </button>
      </div>

      {loading ? (
        <p className="components-seller-clusterofferspanel-static-002" >Checking live Demand Bridge offers…</p>
      ) : offers.length === 0 ? (
        <p className="components-seller-clusterofferspanel-static-003" >
          No Demand Bridge bulk or multi-artisan cluster allocations assigned yet.
        </p>
      ) : (
        <div className="components-seller-clusterofferspanel-static-004" >
          {offers.map((o) => (
            <div key={o.match_id} className="cp-claim-item cp-claim-item--verified">
              <div className="u-row u-row--gap-2 u-row--between u-row--wrap" >
                <div>
                  <strong>{o.buyer_name}</strong> &middot; Brief <span className="components-seller-clusterofferspanel-static-005" >{o.request_code}</span>
                  {o.is_cluster_member && (
                    <span className="cp-badge cp-badge--HUMAN_VERIFIED components-seller-clusterofferspanel-static-006" >
                      Multi-Artisan Cluster Share: {o.allocated_quantity} / {o.total_order_quantity} units
                    </span>
                  )}
                </div>
                <span className={`cp-badge cp-badge--${o.match_status === 'ACCEPTED' ? 'HUMAN_VERIFIED' : o.match_status === 'DECLINED' ? 'REJECTED' : 'EVIDENCE_SUBMITTED'}`}>
                  {o.match_status}
                </span>
              </div>

              <p className="components-seller-clusterofferspanel-static-007" >{o.raw_request_text}</p>

              <div className="u-row u-row--gap-2 u-row--between u-row--wrap" >
                <span className="components-seller-clusterofferspanel-static-008" >
                  Est. Rate: <strong>{o.estimated_unit_price_inr ? inr(o.estimated_unit_price_inr) : 'Quote'}</strong>/unit &middot;
                  Target Lead: <strong>{o.estimated_lead_days} days</strong> &middot; Match Score: <strong>{o.match_score}/100</strong>
                </span>
                {o.match_status === 'CONTACTED' && (
                  <div className="components-seller-clusterofferspanel-static-009" >
                    <button
                      type="button"
                      className="cp-btn cp-btn-primary cp-btn-sm"
                      disabled={busyId === o.match_id}
                      onClick={() => handleRespond(o.match_id, 'ACCEPTED')}
                    >
                      Accept Allocation
                    </button>
                    <button
                      type="button"
                      className="cp-btn cp-btn-outline cp-btn-sm"
                      disabled={busyId === o.match_id}
                      onClick={() => handleRespond(o.match_id, 'DECLINED')}
                    >
                      Decline
                    </button>
                  </div>
                )}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
