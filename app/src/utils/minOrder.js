/* ==========================================================================
   Minimum order quantity — one rule, every entry point
   --------------------------------------------------------------------------
   A listing may be sold in fives. Every place that adds to the bag has to obey
   that, or the buyer reaches checkout and the server refuses the whole order:

       "Quantity for 'Kashmir Willow Bat' must be at least 5."

   after they have typed an address. So the check lives here, in one function,
   and the product page, the cards, Buy Now, the wishlist and the bag stepper
   all call it.

   It asks the question every time — per the product owner — because an order
   that silently became five pieces without being said out loud is worse than
   an extra click.
   ========================================================================== */

/** The minimum this product must be bought in. Missing means sold singly. */
export function minOrderFor(product) {
  const raw = Number(product?.minOrderQty);
  return Number.isFinite(raw) && raw > 1 ? Math.floor(raw) : 1;
}

/** The most that may be held in one bag line. */
export function maxOrderFor(product, fallback = 10) {
  const raw = Number(product?.maxOrderQty);
  if (Number.isFinite(raw) && raw > 0) return Math.floor(raw);
  return fallback;
}

/**
 * Add to the bag, asking first when the artisan sells in sets.
 *
 * @param {object} opts
 * @param {object} opts.product  the catalogue product
 * @param {number} [opts.qty]    how many were asked for (defaults to the minimum)
 * @param {object} opts.store    the object returned by useStore()
 * @param {string} [opts.reason] 'below' when a lower number was refused
 * @returns {boolean} true when the item was added without asking
 */
export function addToCartRespectingMinimum({ product, qty, store, reason }) {
  if (!product) return false;

  const minimum = minOrderFor(product);
  const wanted = Math.max(1, Math.floor(Number(qty) || 1));

  if (minimum === 1) {
    // Sold singly: today's behaviour, untouched.
    store.addToCart(product.id, wanted);
    return true;
  }

  // Sold in sets. Always ask, carrying the answer back through the modal.
  store.openModal('minOrder', {
    product,
    reason: reason || (wanted < minimum ? 'below' : 'set'),
    wantedQty: wanted,
    onConfirm: (confirmedQty) => {
      const ceiling = maxOrderFor(product);
      store.addToCart(product.id, confirmedQty, ceiling);
    }
  });
  return false;
}
