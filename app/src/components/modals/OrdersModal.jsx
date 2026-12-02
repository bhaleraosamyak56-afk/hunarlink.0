import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useStore } from '../../state/StoreContext.jsx';
import { formatINR, asset } from '../../utils/legacy.js';
import Modal from '../Modal.jsx';
import { IconPackage } from '../../components/LineIcons.jsx';
import './OrdersModal.inline.css';

/* ==========================================================================
   OrdersModal — receipt ledger for placed orders
   --------------------------------------------------------------------------
   Four tracking stages, same labels the seller portal advances: sealed at the
   loom, in transit, delivered, GI passport issued. Empty state offers a route
   back to the store rather than a dead end.
   ========================================================================== */

const STAGES = ['Loom Sealed', 'In Transit', 'Delivered', 'GI Passport Issued'];

export default function OrdersModal() {
  const { ui, closeModal, orders, openDrawer } = useStore();
  const navigate = useNavigate();
  const [open, setOpen] = useState(() => orders[0]?.id || null);

  if (!ui.modal || ui.modal.type !== 'orders') return null;

  return (
    <Modal
      id="orders-modal"
      width="860px"
      title={<><IconPackage size={15} /> Your Insured Order Ledger</>}
      onClose={closeModal}
    >
      <div className="modal-body" id="orders-modal-body">
        {orders.length === 0 ? (
          <div className="components-modals-ordersmodal-static-001" >
            <h3 className="components-modals-ordersmodal-static-002" >
              No orders yet
            </h3>
            <p className="u-muted components-modals-ordersmodal-static-003" >
              Every acquisition is processed via verified Razorpay Standard Checkout or Insured COD, insured in transit, and arrives with a GI
              passport.
            </p>
            <button
              type="button"
              className="btn-primary-forest"
              onClick={() => {
                closeModal();
                navigate('/');
                setTimeout(
                  () =>
                    document.getElementById('marketplace-section')?.scrollIntoView({ behavior: 'smooth' }),
                  150
                );
              }}
            >
              Browse the Heritage Store
            </button>
          </div>
        ) : (
          orders.map((o) => {
            const isOpen = open === o.id;
            return (
              <article key={o.id} className="order-row components-modals-ordersmodal-static-004" >
                <button
                  type="button"
                  className="order-row-head components-modals-ordersmodal-static-005"
                  aria-expanded={isOpen}
                  onClick={() => setOpen(isOpen ? null : o.id)}>
                  <span>
                    <strong className="components-modals-ordersmodal-static-006" >{o.id}</strong>
                    <div className="u-muted components-modals-ordersmodal-static-007" >
                      {o.date} &bull; {o.time} &bull; {o.paymentMethod}
                    </div>
                  </span>
                  <span className="components-modals-ordersmodal-static-008" >
                    <strong className="components-modals-ordersmodal-static-006" >{formatINR(o.total)}</strong>
                    <div className="components-modals-ordersmodal-static-009" >
                      {o.paymentStatus}
                    </div>
                  </span>
                </button>

                {isOpen && (
                  <div className="components-modals-ordersmodal-static-010" >
                    {(o.items || []).map((it) => (
                      <div
                        key={it.productId} className="components-modals-ordersmodal-static-011">
                        {it.image && (
                          <img
                            src={asset(it.image)}
                            alt="" className="components-modals-ordersmodal-static-012" width="46" height="46" loading="lazy" decoding="async" />
                        )}
                        <span className="components-modals-ordersmodal-static-013" >
                          <strong>{it.title}</strong>
                          <div className="u-muted components-modals-ordersmodal-static-014" >
                            {it.artisan} &bull; {it.giId}
                          </div>
                        </span>
                        <span>
                          &times; {it.qty} &mdash; {formatINR(it.lineTotal)}
                        </span>
                      </div>
                    ))}

                    <div className="order-track components-modals-ordersmodal-static-015" >
                      {STAGES.map((s, i) => {
                        const done = i < (o.stage || 1);
                        return (
                          <div
                            key={s}
                            className="components-modals-ordersmodal-static-016" style={{ background: done ? 'var(--forest-100)' : 'var(--bg-ivory)', color: done ? 'var(--forest-900)' : 'var(--text-500)' }}>
                            {done ? '' : ''}
                            {s}
                          </div>
                        );
                      })}
                    </div>

                    <div className="u-muted components-modals-ordersmodal-static-017" >
                      Shipping to: {o.address}
                    </div>

                    <div className="components-modals-ordersmodal-static-018" >
                      <button
                        type="button"
                        className="btn-outline-ivory"
                        onClick={() => {
                          closeModal();
                          navigate('/orders');
                        }}
                      >
                        Full Tracking Page &rarr;
                      </button>
                      <button
                        type="button"
                        className="btn-outline-ivory"
                        onClick={() => {
                          closeModal();
                          openDrawer('cart');
                        }}
                      >
                        Back to Bag
                      </button>
                    </div>
                  </div>
                )}
              </article>
            );
          })
        )}
      </div>
    </Modal>
  );
}
