import React from 'react';
import { addToCartRespectingMinimum } from '../../utils/minOrder.js';
import { useStore } from '../../state/StoreContext.jsx';
import { formatINR } from '../../utils/legacy.js';
import Modal from '../Modal.jsx';
import { asset } from '../../utils/legacy.js';
import './CompareModal.inline.css';

/* ==========================================================================
   CompareModal — side-by-side craft comparison
   --------------------------------------------------------------------------
   The floating bar collects up to four pieces; this table lines their
   attributes up in rows so differences read at a glance.
   ========================================================================== */

const ROWS = [
  ['Direct Artisan Price', (p) => formatINR(p.price)],
  ['Original Market Price', (p) => formatINR(p.originalPrice ?? p.mrp)],
  ['Store MRP', (p) => formatINR(p.mrp)],
  ['Guild', (p) => p.guildLabel],
  ['Master Artisan', (p) => p.artisan],
  ['Valley Cluster', (p) => p.district],
  ['Loom Hours', (p) => `${p.loomHours} hrs`],
  ['Lab Purity', (p) => p.purityMetric],
  ['GI Level', (p) => `Level ${p.giLevel}`],
  ['GI ID', (p) => p.giId],
  ['User Rating', (p) => `${p.rating.toFixed(1)} \u2605 (${p.reviewCount})`]
];

export default function CompareModal() {
  const { closeModal, compareItems, compareList, toggleCompare, addToCart } = useStore();
  const store = useStore();

  return (
    <Modal
      id="compare-modal"
      width="980px"
      title="&#8646; Side-by-Side Craft Comparison"
      onClose={closeModal}
    >
      <div className="modal-body">
        <div className="components-modals-comparemodal-static-001" >
          <table className="compare-table">
            <thead>
              <tr>
                <th className="components-modals-comparemodal-static-002" >Attribute</th>
                {compareItems.map((p) => (
                  <th key={p.id} className="components-modals-comparemodal-static-003" >
                    <img
                      src={asset(p.image)}
                      alt="" className="components-modals-comparemodal-static-004" width="120" height="110" loading="lazy" decoding="async" />
                    <div className="components-modals-comparemodal-static-005" >{p.title}</div>
                    <button
                      type="button"
                      className="wl-remove components-modals-comparemodal-static-006"
                      onClick={() => toggleCompare(p.id)}>
                      Remove
                    </button>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {ROWS.map(([label, fn]) => (
                <tr key={label}>
                  <th scope="row">{label}</th>
                  {compareItems.map((p) => (
                    <td key={p.id}>{fn(p)}</td>
                  ))}
                </tr>
              ))}
              <tr>
                <th scope="row">Action</th>
                {compareItems.map((p) => (
                  <td key={p.id}>
                    <button
                      type="button"
                      className="btn-card-cart"
                      onClick={() => {
                        addToCartRespectingMinimum({ product: p, qty: 1, store });
                        closeModal();
                      }}
                    >
                      Add to Bag
                    </button>
                  </td>
                ))}
              </tr>
            </tbody>
          </table>
        </div>
        {compareList.length === 0 && (
          <p className="u-muted components-modals-comparemodal-static-007" >
            Nothing selected to compare yet.
          </p>
        )}
      </div>
    </Modal>
  );
}
