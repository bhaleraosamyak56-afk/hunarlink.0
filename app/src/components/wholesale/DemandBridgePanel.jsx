import React, { useState } from 'react';
import { useClerkBridge } from '../../data/clerkConfig.js';
import {
  dispatchDemandInquiries,
  matchDemandBridge,
  parseDemandBrief
} from '../../services/craftproofApi.js';
import './DemandBridgePanel.inline.css';

const SAMPLE_BRIEFS = [
  {
    label: 'Cluster Demo: 85 Walnut Boxes (Auto Multi-Artisan Pool)',
    text: 'Need 85 hand-carved Kashmiri walnut jewelry boxes for a Delhi hotel conference within 25 days, budget ₹2,000–₹2,800 per unit, prefer GI verified artisans.'
  },
  {
    label: 'Boutique Demo: 18 Sozni Pashmina Shawls',
    text: 'Looking for 18 hand-embroidered Sozni Pashmina shawls for our Mumbai boutique launch in 30 days, budget ₹12,000 to ₹18,000 per piece, GI verified preferred.'
  }
];

const inr = (n) => '₹' + Number(n || 0).toLocaleString('en-IN');

export default function DemandBridgePanel({ defaultBuyerName = '', defaultBuyerEmail = '', toast }) {
  const { getToken, isSignedIn } = useClerkBridge();
  const [rawBrief, setRawBrief] = useState(SAMPLE_BRIEFS[0].text);
  const [parsed, setParsed] = useState(null);
  const [buyerName, setBuyerName] = useState(defaultBuyerName || '');
  const [buyerEmail, setBuyerEmail] = useState(defaultBuyerEmail || '');
  const [parseLoading, setParseLoading] = useState(false);
  const [matchLoading, setMatchLoading] = useState(false);
  const [dispatching, setDispatching] = useState(false);
  const [matchResult, setMatchResult] = useState(null);
  const [dispatchedInfo, setDispatchedInfo] = useState(null);
  const [error, setError] = useState('');

  async function handleParse() {
    if (rawBrief.trim().length < 10 || parseLoading) return;
    setParseLoading(true);
    setError('');
    setDispatchedInfo(null);
    try {
      const res = await parseDemandBrief(rawBrief.trim());
      setParsed(res.structured_requirements);
    } catch (err) {
      setError(err?.message || 'Could not parse buyer brief.');
    } finally {
      setParseLoading(false);
    }
  }

  async function handleMatch() {
    if (matchLoading) return;
    setMatchLoading(true);
    setError('');
    setDispatchedInfo(null);
    try {
      let reqStruct = parsed;
      if (!reqStruct) {
        const pRes = await parseDemandBrief(rawBrief.trim());
        reqStruct = pRes.structured_requirements;
        setParsed(reqStruct);
      }
      const token = isSignedIn && getToken ? await getToken() : null;
      const res = await matchDemandBridge(
        {
          raw_request_text: rawBrief.trim(),
          buyer_name: buyerName.trim() || 'Bulk Sourcing Buyer',
          buyer_email: buyerEmail.trim() || null,
          category_slug: reqStruct.category_slug || null,
          craft_technique: reqStruct.craft_technique || null,
          requested_quantity: Number(reqStruct.requested_quantity || 25),
          budget_min_inr: reqStruct.budget_min_inr ? Number(reqStruct.budget_min_inr) : null,
          budget_max_inr: reqStruct.budget_max_inr ? Number(reqStruct.budget_max_inr) : null,
          target_delivery_days: reqStruct.target_delivery_days ? Number(reqStruct.target_delivery_days) : 30,
          preferred_district: reqStruct.preferred_district || null,
          requires_verified_claims: Boolean(reqStruct.requires_verified_claims),
          allow_cluster_pooling: reqStruct.allow_cluster_pooling !== false,
          customization_notes: reqStruct.customization_notes || null
        },
        token
      );
      setMatchResult(res);
    } catch (err) {
      setError(err?.message || 'Could not match artisans.');
    } finally {
      setMatchLoading(false);
    }
  }

  async function handleDispatchCluster() {
    if (!matchResult?.demand_request_id || dispatching) return;
    setDispatching(true);
    setError('');
    try {
      const token = isSignedIn && getToken ? await getToken() : null;
      const res = await dispatchDemandInquiries(
        matchResult.demand_request_id,
        {
          buyer_name: buyerName.trim() || 'Bulk Sourcing Buyer',
          buyer_email: buyerEmail.trim() || null
        },
        token
      );
      setDispatchedInfo(res);
      if (toast) {
        toast(`Dispatched brief ${res.request_code} directly to ${res.contacted_count} verified artisan workshop(s)!`, 'success');
      }
    } catch (err) {
      setError(err?.message || 'Could not dispatch cluster inquiries.');
    } finally {
      setDispatching(false);
    }
  }

  return (
    <section className="cp-shell components-wholesale-demandbridgepanel-static-001" >
      <div className="cp-card-emerald components-wholesale-demandbridgepanel-static-002" >
        <div className="cp-kicker">Pillar 4 &middot; Demand Bridge + Multi-Artisan Cluster Fulfillment</div>
        <h2 className="components-wholesale-demandbridgepanel-static-003" >
          Source Bulk Heritage Crafts Directly &mdash; Auto-Pooling Small Rural Workshops
        </h2>
        <p className="components-wholesale-demandbridgepanel-static-004" >
          Describe your corporate, hotel, or boutique order in plain English. HunarLink extracts structured specs, and
          our <strong>100% deterministic MySQL matching engine</strong> evaluates all real Kashmiri workshops — automatically
          forming a <strong>Multi-Artisan Fulfillment Cluster</strong> when volume exceeds any single atelier&apos;s capacity.
        </p>
      </div>

      <div className="cp-card">
        <div className="components-wholesale-demandbridgepanel-static-005" >
          {SAMPLE_BRIEFS.map((b) => (
            <button
              key={b.label}
              type="button"
              className="cp-btn cp-btn-outline cp-btn-sm"
              onClick={() => {
                setRawBrief(b.text);
                setParsed(null);
                setMatchResult(null);
              }}
            >
              {b.label}
            </button>
          ))}
        </div>

        <textarea
          rows={3}
          aria-label="Describe wholesale craft brief"
          value={rawBrief}
          onChange={(e) => setRawBrief(e.target.value)}
          placeholder="Describe quantity, craft, target budget per unit, delivery timeline, and GI verification preference..." className="components-wholesale-demandbridgepanel-static-006"
        />

        <div className="cp-grid-2 components-wholesale-demandbridgepanel-static-007" >
          <input
            type="text"
            aria-label="Your Company or Buyer Name"
            value={buyerName}
            onChange={(e) => setBuyerName(e.target.value)}
            placeholder="Your Company / Buyer Name (e.g. Taj Hospitality)" className="components-wholesale-demandbridgepanel-static-008"
          />
          <input
            type="email"
            aria-label="Contact Email for Artisan Quotes"
            value={buyerEmail}
            onChange={(e) => setBuyerEmail(e.target.value)}
            placeholder="Contact Email for Artisan Quotes" className="components-wholesale-demandbridgepanel-static-008"
          />
        </div>

        <div className="components-wholesale-demandbridgepanel-static-009" >
          <button
            type="button"
            className="cp-btn cp-btn-outline"
            disabled={parseLoading || rawBrief.trim().length < 10}
            onClick={handleParse}
          >
            {parseLoading ? 'Extracting Brief…' : '1. Extract Structured Brief'}
          </button>
          <button
            type="button"
            className="cp-btn cp-btn-primary"
            disabled={matchLoading || rawBrief.trim().length < 10}
            onClick={handleMatch}
          >
            {matchLoading ? 'Scoring 53+ Artisans…' : '2. Match Artisans & Form Cluster →'}
          </button>
        </div>

        {error && (
          <div className="components-wholesale-demandbridgepanel-static-010" >{error}</div>
        )}

        {/* Editable Structured Brief */}
        {parsed && (
          <div className="components-wholesale-demandbridgepanel-static-011" >
            <div className="components-wholesale-demandbridgepanel-static-012" >
              <strong className="components-wholesale-demandbridgepanel-static-013" >Structured Requirements (Editable Before Matching)</strong>
            </div>
            <div className="cp-grid-3">
              <label className="components-wholesale-demandbridgepanel-static-014" >
                Craft Category
                <select
                  value={parsed.category_slug || 'walnut-wood'}
                  onChange={(e) => setParsed({ ...parsed, category_slug: e.target.value })} className="components-wholesale-demandbridgepanel-static-015">
                  <option value="walnut-wood">Walnut Wood Carving</option>
                  <option value="pashmina">Pashmina &amp; Shawls</option>
                  <option value="kani-shawls">Kani Shawls</option>
                  <option value="kashmiri-carpets">Kashmiri Carpets</option>
                  <option value="papier-mache">Papier-Mâché</option>
                  <option value="copperware">Kashmiri Copperware</option>
                  <option value="saffron-pampore">Pampore Saffron</option>
                  <option value="crewel-embroidery">Crewel &amp; Embroidery</option>
                </select>
              </label>
              <label className="components-wholesale-demandbridgepanel-static-014" >
                Order Quantity (Units)
                <input
                  type="number"
                  min={1}
                  value={parsed.requested_quantity || 25}
                  onChange={(e) => setParsed({ ...parsed, requested_quantity: Number(e.target.value) })} className="components-wholesale-demandbridgepanel-static-016"
                />
              </label>
              <label className="components-wholesale-demandbridgepanel-static-014" >
                Target Delivery (Days)
                <input
                  type="number"
                  min={3}
                  value={parsed.target_delivery_days || 30}
                  onChange={(e) => setParsed({ ...parsed, target_delivery_days: Number(e.target.value) })} className="components-wholesale-demandbridgepanel-static-016"
                />
              </label>
              <label className="components-wholesale-demandbridgepanel-static-014" >
                Budget Min (INR/unit)
                <input
                  type="number"
                  value={parsed.budget_min_inr ?? ''}
                  onChange={(e) => setParsed({ ...parsed, budget_min_inr: e.target.value ? Number(e.target.value) : null })} className="components-wholesale-demandbridgepanel-static-016"
                />
              </label>
              <label className="components-wholesale-demandbridgepanel-static-014" >
                Budget Max (INR/unit)
                <input
                  type="number"
                  value={parsed.budget_max_inr ?? ''}
                  onChange={(e) => setParsed({ ...parsed, budget_max_inr: e.target.value ? Number(e.target.value) : null })} className="components-wholesale-demandbridgepanel-static-016"
                />
              </label>
              <label className="u-row u-row--gap-2 components-wholesale-demandbridgepanel-static-017" >
                <input
                  type="checkbox"
                  checked={parsed.allow_cluster_pooling !== false}
                  onChange={(e) => setParsed({ ...parsed, allow_cluster_pooling: e.target.checked })}
                />
                Enable Multi-Artisan Cluster Pooling
              </label>
            </div>
          </div>
        )}

        {/* Deterministic Matching & Cluster Pooling Result */}
        {matchResult && (
          <div className="components-wholesale-demandbridgepanel-static-018" >
            <div className="components-wholesale-demandbridgepanel-static-019" >
              <div>
                <span className="cp-badge cp-badge--HUMAN_VERIFIED components-wholesale-demandbridgepanel-static-020" >
                  Mode: {matchResult.fulfillment_mode.replace(/_/g, ' ')}
                </span>
                <span className="components-wholesale-demandbridgepanel-static-021" >
                  Brief <strong>{matchResult.request_code}</strong> &middot; Evaluated{' '}
                  <strong>{matchResult.total_artisans_evaluated}</strong> active workshops deterministically
                </span>
              </div>
              {matchResult.matches?.length > 0 && (
                <button
                  type="button"
                  className="cp-btn cp-btn-saffron cp-btn-sm"
                  disabled={dispatching || Boolean(dispatchedInfo)}
                  onClick={handleDispatchCluster}
                >
                  {dispatchedInfo
                    ? `Dispatched to ${dispatchedInfo.contacted_count} Workshop(s) ✓`
                    : dispatching
                      ? 'Sending Brief…'
                      : matchResult.cluster_plan
                        ? `Dispatch Brief to Entire ${matchResult.cluster_plan.cluster_size}-Workshop Cluster`
                        : 'Send Direct Inquiry to Top Matched Artisan'}
                </button>
              )}
            </div>

            {/* Multi-Artisan Cluster Banner */}
            {matchResult.cluster_plan && (
              <div className="components-wholesale-demandbridgepanel-static-022" >
                <div className="cp-kicker components-wholesale-demandbridgepanel-static-023" >
                  Verified Multi-Artisan Fulfillment Cluster Formed Automatically
                </div>
                <p className="components-wholesale-demandbridgepanel-static-024" >
                  {matchResult.cluster_plan.why_cluster_formed}
                </p>
                <div className="cp-grid-3">
                  <div className="components-wholesale-demandbridgepanel-static-025" >
                    <div className="components-wholesale-demandbridgepanel-static-026" >Cluster Coverage</div>
                    <div className="components-wholesale-demandbridgepanel-static-027" >
                      {matchResult.cluster_plan.total_allocated_quantity} / {matchResult.cluster_plan.requested_quantity} units ({matchResult.cluster_plan.coverage_pct}%)
                    </div>
                  </div>
                  <div className="components-wholesale-demandbridgepanel-static-025" >
                    <div className="components-wholesale-demandbridgepanel-static-026" >Blended Direct Unit Price</div>
                    <div className="components-wholesale-demandbridgepanel-static-028" >
                      {inr(matchResult.cluster_plan.blended_unit_price_inr)} / unit
                    </div>
                  </div>
                  <div className="components-wholesale-demandbridgepanel-static-025" >
                    <div className="components-wholesale-demandbridgepanel-static-026" >Parallel Cluster Delivery</div>
                    <div className="components-wholesale-demandbridgepanel-static-029" >
                      ~{matchResult.cluster_plan.parallel_lead_time_days} days ({matchResult.cluster_plan.cluster_size} ateliers)
                    </div>
                  </div>
                </div>
              </div>
            )}

            {/* Ranked Artisan Match Cards with Transparent Deterministic Math */}
            <div className="cp-grid-2">
              {(matchResult.matches || []).map((m) => (
                <div
                  key={m.match_id}
                  className={`cp-claim-item ${m.is_cluster_member ? 'cp-claim-item--verified' : ''} components-wholesale-demandbridgepanel-static-030`}>
                  <div className="u-row u-row--gap-2 u-row--start u-row--between" >
                    <div>
                      <div className="components-wholesale-demandbridgepanel-static-031" >
                        #{m.match_rank} {m.store_name}
                      </div>
                      <div className="components-wholesale-demandbridgepanel-static-032" >
                        {m.workshop_district || 'Jammu & Kashmir'} &middot; {m.craft_specialty}
                      </div>
                    </div>
                    <div className="components-wholesale-demandbridgepanel-static-033" >
                      <div className="components-wholesale-demandbridgepanel-static-034" >
                        {m.match_score}/100
                      </div>
                      {m.is_cluster_member && (
                        <span className="cp-badge cp-badge--HUMAN_VERIFIED">
                          Allocated: {m.allocated_quantity} units
                        </span>
                      )}
                    </div>
                  </div>

                  <div className="cp-score-bar-track components-wholesale-demandbridgepanel-static-035" >
                    <div className="cp-score-bar-fill" style={{ width: `${Math.min(100, m.match_score)}%` }} />
                  </div>

                  <div className="components-wholesale-demandbridgepanel-static-036" >
                    <span>Capacity: <strong>{m.monthly_capacity_units}/mo</strong></span>
                    <span>Est: <strong>{inr(m.estimated_unit_price_inr)}/unit</strong></span>
                    <span>Lead: <strong>{m.estimated_lead_days} days</strong></span>
                    <span>Path: <strong>{m.verification_path}</strong></span>
                  </div>

                  <ul className="components-wholesale-demandbridgepanel-static-037" >
                    {(m.match_reasons || []).slice(0, 4).map((r, idx) => <li key={idx}>{r}</li>)}
                  </ul>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </section>
  );
}
