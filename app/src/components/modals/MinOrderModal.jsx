import React from 'react';
import { useStore } from '../../state/StoreContext.jsx';
import Modal from '../Modal.jsx';
import { formatINR } from '../../utils/legacy.js';
import './MinOrderModal.inline.css';

/* ==========================================================================
   MinOrderModal — "this artisan sells in fives"
   --------------------------------------------------------------------------
   Some crafts are not sold one at a time: a walnut panel is carved as a set, a
   namda is a rug, willow bats travel in bundles. When a listing carries a
   minimum above one, quietly adding a single unit would be a lie — the server
   would refuse the order at the last step, after the buyer had typed an
   address. So the question is asked at the moment of intent, with the
   arithmetic already done.

   Opened with openModal('minOrder', { product, reason, wantedQty, onConfirm }).
   The payload carries a callback rather than importing cart actions, so the
   same dialog serves the product page, the cards, Buy Now and the bag stepper.
   ========================================================================== */

export default function MinOrderModal() {
  const { ui, closeModal } = useStore();
  const { product, reason, wantedQty, onConfirm } = ui.modal?.payload || {};

  if (!product) {
    // A stale dispatch left the modal with no subject. Close rather than show
    // an empty card the buyer cannot act on.
    closeModal?.();
    return null;
  }

  const minimum = Math.max(1, Number(product.minOrderQty || 1));
  const artisan = product.artisan || 'This artisan';
  const unitPrice = Number(product.price || 0);
  const noun = String(product.guildLabel || 'craft').toLowerCase();
  const asSet = minimum >= 3;

  const confirm = () => {
    closeModal?.();
    onConfirm?.(minimum);
  };

  return (
    <Modal id="min-order-modal" width="520px" title="Minimum order" onClose={() => closeModal?.()}>
      <div className="modal-body min-order">
        <p className="min-order__lead">
          <strong>{artisan}</strong> does not sell <strong>{product.title}</strong> one at a time.
        </p>

        <div className="min-order__rule">
          <span className="min-order__count">
            {minimum}
            <small> minimum</small>
          </span>
          <span className="min-order__hint">
            {asSet
              ? `Each ${noun} leaves the workshop as a set of ${minimum}.`
              : `The smallest order this workshop accepts is ${minimum}.`}
          </span>
        </div>

        <dl className="min-order__ledger">
          <div>
            <dt>Per piece</dt>
            <dd>{formatINR(unitPrice)}</dd>
          </div>
          <div className="min-order__total">
            <dt>
              {minimum} &times; {product.title}
            </dt>
            <dd>{formatINR(unitPrice * minimum)}</dd>
          </div>
        </dl>

        {reason === 'below' && wantedQty ? (
          <p className="min-order__note">
            You asked for {wantedQty}. This listing starts at {minimum}.
          </p>
        ) : null}

        <div className="min-order__actions">
          <button type="button" className="btn-primary-forest" onClick={confirm}>
            Add {minimum} to bag
          </button>
          <button type="button" className="min-order__cancel" onClick={() => closeModal?.()}>
            Not now
          </button>
        </div>

        <p className="min-order__foot">
          You can change the quantity in your bag afterwards &mdash; never below {minimum}.
        </p>
      </div>
    </Modal>
  );
}
