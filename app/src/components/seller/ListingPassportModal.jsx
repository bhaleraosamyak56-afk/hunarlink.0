import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { uploadGuardrailDocument } from '../../services/apiClient.js';
import {
  attachSellerClaimEvidence,
  createOrGetSellerPassport,
  passportQrSvgUrl
} from '../../services/craftproofApi.js';
import './ListingPassportModal.inline.css';

export default function ListingPassportModal({ listing, clerk, onClose, toast }) {
  const [passport, setPassport] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [uploadingClaimId, setUploadingClaimId] = useState('');
  const [evidenceType, setEvidenceType] = useState('WORKSHOP_PHOTO');
  const [caption, setCaption] = useState('');

  useEffect(() => {
    let active = true;
    async function initPassport() {
      setLoading(true);
      setError('');
      try {
        const token = clerk ? await clerk.getToken() : null;
        if (!token) throw new Error('Sign in as artisan to manage Craft Passport.');
        const data = await createOrGetSellerPassport(listing.listing_id, {}, token);
        if (active) setPassport(data);
      } catch (err) {
        if (active) setError(err?.message || 'Could not load Craft Passport for this listing.');
      } finally {
        if (active) setLoading(false);
      }
    }
    if (listing?.listing_id) initPassport();
    return () => { active = false; };
  }, [listing, clerk]);

  async function handleAttachFile(claimId, file) {
    if (!file || uploadingClaimId) return;
    setUploadingClaimId(claimId);
    setError('');
    try {
      const token = await clerk.getToken();
      const uploaded = await uploadGuardrailDocument(file, 'claim_evidence', token);
      const res = await attachSellerClaimEvidence(
        claimId,
        {
          evidence_type: evidenceType,
          file_scan_id: uploaded.scan_id,
          caption: caption.trim() || `Supporting ${evidenceType.replace(/_/g, ' ').toLowerCase()} uploaded by artisan`
        },
        token
      );
      setPassport(res.passport);
      setCaption('');
      if (toast) toast('Evidence uploaded (SHA-256 verified) & sent to Admin verification queue!', 'success');
    } catch (err) {
      setError(err?.message || 'Evidence upload failed.');
    } finally {
      setUploadingClaimId('');
    }
  }

  return (
    <div
      role="dialog"
      aria-modal="true"
      onClick={onClose} className="components-seller-listingpassportmodal-static-001">
      <div
        className="cp-card components-seller-listingpassportmodal-static-002"
        onClick={(e) => e.stopPropagation()}>
        <div className="components-seller-listingpassportmodal-static-003" >
          <div>
            <div className="cp-kicker">CraftProof &middot; Manage Passport &amp; Evidence</div>
            <h3 className="components-seller-listingpassportmodal-static-004" >{listing?.title}</h3>
          </div>
          <button type="button" className="cp-btn cp-btn-outline cp-btn-sm" onClick={onClose}>
            Close
          </button>
        </div>

        {loading && <p>Loading Craft Passport…</p>}
        {error && <div className="components-seller-listingpassportmodal-static-005" >{error}</div>}

        {passport && (
          <>
            <div className="u-row u-row--gap-4 u-row--wrap components-seller-listingpassportmodal-static-006" >
              <div className="cp-qr-box components-seller-listingpassportmodal-static-007" >
                <img
                  src={passportQrSvgUrl(passport.passport_code)}
                  alt="Passport QR"
                  className="components-seller-listingpassportmodal-static-008"
                  width="96"
                  height="96"
                loading="lazy" decoding="async" />
              </div>
              <div className="components-seller-listingpassportmodal-static-009" >
                <div className="u-row u-row--gap-2 u-row--wrap components-seller-listingpassportmodal-static-010" >
                  <strong className="components-seller-listingpassportmodal-static-011" >{passport.passport_code}</strong>
                  <span className={`cp-badge cp-badge--${passport.overall_trust_level}`}>
                    {passport.overall_trust_level.replace(/_/g, ' ')}
                  </span>
                </div>
                <p className="components-seller-listingpassportmodal-static-012" >
                  Attach workshop photos, GI certificates, or lab reports to move any claim from{' '}
                  <strong>SELLER DECLARED</strong> to <strong>EVIDENCE SUBMITTED</strong> for Human Admin verification.
                </p>
                <Link to={`/passport/${passport.passport_code}`} target="_blank" rel="noreferrer" className="cp-btn cp-btn-primary cp-btn-sm">
                  Open Public QR Passport ↗
                </Link>
              </div>
            </div>

            <div className="components-seller-listingpassportmodal-static-013" >
              <select
                value={evidenceType}
                aria-label="Evidence type"
                onChange={(e) => setEvidenceType(e.target.value)} className="components-seller-listingpassportmodal-static-014">
                <option value="WORKSHOP_PHOTO">Workshop / Loom Photo</option>
                <option value="GI_CERTIFICATE">GI Certificate</option>
                <option value="LAB_REPORT">Fiber / Lab Purity Report</option>
                <option value="ARTISAN_CARD">Artisan ID Card</option>
                <option value="INVOICE_RAW_MATERIAL">Raw Material Invoice</option>
              </select>
              <input
                type="text"
                value={caption}
                aria-label="Evidence caption"
                onChange={(e) => setCaption(e.target.value)}
                placeholder="Optional caption for reviewer..." className="components-seller-listingpassportmodal-static-015"
              />
            </div>

            {(passport.all_claims || []).map((cl) => (
              <div key={cl.claim_id} className="cp-claim-item">
                <div className="u-row u-row--gap-2 u-row--between u-row--wrap" >
                  <div>
                    <strong className="components-seller-listingpassportmodal-static-016" >{cl.claim_title}:</strong>{' '}
                    <span className="components-seller-listingpassportmodal-static-017" >{cl.claim_value}</span>
                  </div>
                  <span className={`cp-badge cp-badge--${cl.verification_status}`}>
                    {cl.verification_status.replace(/_/g, ' ')}
                  </span>
                </div>
                <div className="u-row u-row--gap-2 u-row--between u-row--wrap components-seller-listingpassportmodal-static-018" >
                  <span className="components-seller-listingpassportmodal-static-019" >
                    Attached evidence files: <strong>{cl.evidence?.length || 0}</strong>
                  </span>
                  <label className="cp-btn cp-btn-outline cp-btn-sm components-seller-listingpassportmodal-static-020" >
                    {uploadingClaimId === cl.claim_id ? 'Uploading & Hashing…' : 'Upload Proof (PDF/JPG/PNG)'}
                    <input
                      type="file"
                      accept=".pdf,.jpg,.jpeg,.png,.webp"
                      disabled={Boolean(uploadingClaimId)}
                      onChange={(e) => {
                        const f = e.target.files?.[0];
                        if (f) handleAttachFile(cl.claim_id, f);
                        e.target.value = '';
                      }} className="components-seller-listingpassportmodal-static-021"
                    />
                  </label>
                </div>
              </div>
            ))}
          </>
        )}
      </div>
    </div>
  );
}
