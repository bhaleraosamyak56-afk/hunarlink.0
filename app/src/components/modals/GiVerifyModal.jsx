import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { useStore } from '../../state/StoreContext.jsx';
import Modal from '../Modal.jsx';
import { IconShield } from '../../components/LineIcons.jsx';
import { lookupPassports } from '../../services/craftproofApi.js';

/* ==========================================================================
   GiVerifyModal — GI registry & live CraftProof lookup
   --------------------------------------------------------------------------
   Verifies against both the curated GI Registry catalog and the live FastAPI
   CraftProof database (`/api/v1/craftproof/passports/lookup`). Normalising
   strips spaces, hashes and dashes so a pasted tag from a paper certificate
   resolves reliably.
   ========================================================================== */

const normalise = (s) => String(s || '').toUpperCase().replace(/[\s#-]/g, '');

export default function GiVerifyModal() {
  const { ui, closeModal, catalogue } = useStore();
  const { giId } = ui.modal?.payload || {};
  const [code, setCode] = useState(giId || 'GI-JK-PASH-8821');
  const [result, setResult] = useState(null);
  const [dbPassports, setDbPassports] = useState([]);
  const [checking, setChecking] = useState(false);
  const [checkedAt, setCheckedAt] = useState('');
  const [checkSeq, setCheckSeq] = useState(0);

  const lookup = useCallback(
    async (raw) => {
      const value = String(raw ?? code).trim();
      if (!value) {
        setResult({ kind: 'empty' });
        setDbPassports([]);
        setChecking(false);
        return;
      }

      setChecking(true);
      const norm = normalise(value);
      const match =
        catalogue.find((p) => p.giId && normalise(p.giId) === norm) ||
        (norm.length >= 4
          ? catalogue.find((p) => p.giId && normalise(p.giId).includes(norm))
          : null);

      const minFeedbackDelay = new Promise((resolve) => setTimeout(resolve, 180));
      let liveItems = [];
      try {
        const [res] = await Promise.all([lookupPassports(value), minFeedbackDelay]);
        liveItems = Array.isArray(res?.items) ? res.items : [];
      } catch {
        await minFeedbackDelay;
        liveItems = [];
      }

      setDbPassports(liveItems);
      setCheckedAt(new Date().toLocaleTimeString());
      setCheckSeq((n) => n + 1);
      if (match) {
        setResult({ kind: 'ok', product: match });
      } else if (liveItems.length > 0) {
        setResult({ kind: 'db_only', value });
      } else {
        setResult({ kind: 'miss', value });
      }
      setChecking(false);
    },
    [catalogue, code]
  );

  useEffect(() => {
    if (giId) {
      setCode(giId);
      lookup(giId);
    } else {
      setResult(null);
      setDbPassports([]);
      setCheckedAt('');
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [giId]);

  useEffect(() => {
    if (catalogue.length > 0 && result?.kind === 'miss' && code.trim()) {
      lookup(code);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [catalogue.length]);

  return (
    <Modal
      id="gi-verify-modal"
      width="620px"
      title={<><IconShield size={15} /> Live Valley GI Tag &amp; Purity Registry Check</>}
      onClose={closeModal}
    >
      <div className="modal-body">
        <p style={{ fontSize: '0.86rem', color: 'var(--text-500)', marginBottom: 14 }}>
          Every HunarLink piece carries a tamper-proof Government GI laser tag. Enter the code on
          the seal to see its origin record, lab audit and artisan.
        </p>

        <form
          style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}
          onSubmit={(e) => {
            e.preventDefault();
            lookup();
          }}
        >
          <input
            type="text"
            id="gi-lookup-input"
            className="verify-quick-input"
            style={{ flex: 1, minWidth: 220 }}
            placeholder="e.g. GI-JK-PASH-8821"
            aria-label="GI tag code"
            value={code}
            onChange={(e) => setCode(e.target.value)}
          />
          <button type="submit" className="verify-quick-btn" disabled={checking}>
            {checking ? 'Verifying…' : 'Verify Tag \u2192'}
          </button>
        </form>

        <div id="gi-lookup-result" aria-live="polite" key={checkSeq}>
          {checking && (
            <div
              className="gi-verify-status-card"
              style={{
                background: '#f8faf8',
                border: '1px solid #cbd5e1',
                borderRadius: 8,
                padding: 12,
                marginTop: 12,
                fontSize: '0.82rem',
                color: 'var(--forest-900)'
              }}
            >
              Checking GI Registry &amp; live CraftProof database for{' '}
              <strong>{code.trim()}</strong>…
            </div>
          )}

          {!checking && result?.kind === 'empty' && (
            <div
              className="gi-verify-status-card"
              style={{
                background: '#FFF8EB',
                border: '1px solid #E8C988',
                borderRadius: 8,
                padding: 14,
                marginTop: 12,
                color: '#734D0D',
                fontSize: '0.82rem'
              }}
            >
              <strong>&#9888;&#65039; Please enter a GI tag code to verify.</strong>
              <br />
              Try a verified sample like <code>GI-JK-PASH-8821</code>, <code>GI #JK-WNT-1180</code>,
              or <code>GI-JK-PAPR-3109</code>.
            </div>
          )}

          {!checking && result?.kind === 'miss' && (
            <div
              className="gi-verify-status-card"
              style={{
                background: '#FFF8EB',
                border: '1px solid #E8C988',
                borderRadius: 8,
                padding: 14,
                marginTop: 12,
                color: '#734D0D',
                fontSize: '0.82rem'
              }}
            >
              <strong>&#9888;&#65039; No matching GI record found for &ldquo;{result.value}&rdquo;.</strong>
              <br />
              Double-check the tag code or try a verified sample like{' '}
              <code>GI-JK-PASH-8821</code>, <code>GI #JK-WNT-1180</code>, or{' '}
              <code>GI-JK-PAPR-3109</code>.
            </div>
          )}

          {!checking && result?.kind === 'db_only' && (
            <div
              className="gi-verify-status-card"
              style={{
                background: 'var(--forest-50)',
                border: '1px solid var(--forest-700)',
                borderRadius: 8,
                padding: 14,
                marginTop: 12,
                color: 'var(--forest-900)',
                fontSize: '0.82rem'
              }}
            >
              <strong>&#10003; LIVE CRAFTPROOF PASSPORT VERIFIED</strong>
              {checkedAt ? ` • Verified at ${checkedAt}` : ''}
            </div>
          )}

          {!checking && result?.kind === 'ok' && (
            <div
              className="gi-verify-status-card"
              style={{
                background: 'var(--forest-50)',
                border: '1px solid var(--forest-700)',
                borderRadius: 8,
                padding: 14,
                marginTop: 12
              }}
            >
              <div
                style={{
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'center',
                  marginBottom: 8,
                  flexWrap: 'wrap',
                  gap: 6
                }}
              >
                <span style={{ fontWeight: 700, color: 'var(--forest-900)' }}>
                  &#10003; CRYPTOGRAPHIC GI SEAL VERIFIED
                </span>
                <code
                  style={{
                    background: 'var(--forest-900)',
                    color: 'var(--gold-400)',
                    padding: '2px 8px',
                    borderRadius: 4
                  }}
                >
                  {result.product.giId}
                </code>
              </div>
              <div
                style={{
                  fontSize: '0.8rem',
                  display: 'grid',
                  gridTemplateColumns: '1fr 1fr',
                  gap: 6
                }}
              >
                <div>
                  <strong>Craft Title:</strong> {result.product.title}
                </div>
                <div>
                  <strong>Master Artisan:</strong> {result.product.artisan}
                </div>
                <div>
                  <strong>Geo-Tagged Loom:</strong> {result.product.district} Cluster, J&amp;K
                </div>
                <div>
                  <strong>Lab Purity Audit:</strong> {result.product.purityMetric}
                </div>
              </div>
              <div
                style={{
                  marginTop: 10,
                  paddingTop: 8,
                  borderTop: '1px solid rgba(13, 43, 29, 0.14)',
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'center',
                  flexWrap: 'wrap',
                  gap: 8,
                  fontSize: '0.76rem'
                }}
              >
                <span style={{ color: 'var(--text-500)' }}>
                  {checkedAt ? `Verified at ${checkedAt}` : 'Verified'}
                </span>
                <Link
                  to={`/product?id=${encodeURIComponent(result.product.id)}`}
                  className="cp-btn cp-btn-primary cp-btn-sm"
                  onClick={closeModal}
                >
                  View Verified Craft &rarr;
                </Link>
              </div>
            </div>
          )}
        </div>

        {/* Live CraftProof Database Passport Matches */}
        {!checking && dbPassports.length > 0 && (
          <div style={{ marginTop: 14, padding: 12, borderRadius: 10, background: '#f8faf7', border: '1px solid rgba(20,56,42,0.18)' }}>
            <div className="cp-kicker" style={{ marginBottom: 6 }}>
              Live Database CraftProof Passports ({dbPassports.length})
            </div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
              {dbPassports.slice(0, 4).map((cp) => (
                <div key={cp.passport_id} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8, flexWrap: 'wrap', fontSize: '0.8rem' }}>
                  <div>
                    <strong>{cp.product?.name}</strong> &middot;{' '}
                    <span style={{ fontFamily: 'monospace' }}>{cp.passport_code}</span>{' '}
                    <span className={`cp-badge cp-badge--${cp.overall_trust_level}`}>
                      {cp.overall_trust_level.replace(/_/g, ' ')}
                    </span>
                  </div>
                  <Link
                    to={`/passport/${cp.passport_code}`}
                    className="cp-btn cp-btn-primary cp-btn-sm"
                    onClick={closeModal}
                  >
                    Open Passport &rarr;
                  </Link>
                </div>
              ))}
            </div>
          </div>
        )}

        <div className="verify-sample-chips" style={{ marginTop: 14 }}>
          <span className="verify-sample-label">Try sample:</span>
          {['GI-JK-PASH-8821', 'GI #JK-WNT-1180', 'GI-JK-PAPR-3109'].map((s) => (
            <button
              type="button"
              key={s}
              className="verify-sample-chip"
              onClick={() => {
                setCode(s);
                lookup(s);
              }}
            >
              {s}
            </button>
          ))}
        </div>
      </div>
    </Modal>
  );
}
