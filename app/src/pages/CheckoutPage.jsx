import React from 'react';
import { Link, useNavigate } from 'react-router-dom';
import CheckoutModal from '../components/modals/CheckoutModal.jsx';
import { useStore } from '../state/StoreContext.jsx';
import { asset } from '../utils/legacy.js';
import '../styles/checkout-page.css';

export default function CheckoutPage() {
  const navigate = useNavigate();
  const { cartItems } = useStore();

  const leaveCheckout = () => {
    if (window.history.state?.idx > 0) navigate(-1);
    else navigate('/', { replace: true });
  };

  if (!cartItems.length) {
    return (
      <main
        id="main-content"
        className="hl-checkout-page"
        style={{ '--checkout-bg-image': `url("${asset('img/artisan-loom-light-1774.webp')}")` }}
      >
        <section className="hl-checkout-page-card hl-checkout-empty" aria-labelledby="checkout-empty-title">
          <p className="hl-checkout-page-kicker">Your acquisition bag</p>
          <h1 id="checkout-empty-title">Nothing reserved yet</h1>
          <p>Add a craft to your bag before continuing to checkout.</p>
          <Link className="btn-primary-forest" to="/">Explore the collection</Link>
        </section>
      </main>
    );
  }

  return <CheckoutModal asPage onPageClose={leaveCheckout} />;
}
