import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import './CookieConsentBanner.inline.css';

const CONSENT_KEY = 'hl_cookie_consent_v1';

function readSavedChoice() {
  try {
    const raw = window.localStorage.getItem(CONSENT_KEY);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

export default function CookieConsentBanner() {
  const [choice, setChoice] = useState(() => readSavedChoice());

  if (choice) return null;

  const save = (analyticsAccepted) => {
    const record = {
      essential: true,
      analytics: Boolean(analyticsAccepted),
      decidedAt: new Date().toISOString()
    };
    try {
      window.localStorage.setItem(CONSENT_KEY, JSON.stringify(record));
    } catch {
      /* storage unavailable — non-fatal */
    }
    setChoice(record);
  };

  return (
    <aside
      role="dialog"
      aria-label="Cookie and Privacy Notice" className="components-cookieconsentbanner-static-001">
      <div className="components-cookieconsentbanner-static-002" >
        HunarLink Privacy &amp; Essential Cookies
      </div>
      <p className="components-cookieconsentbanner-static-003" >
        We use strictly essential cookies and browser storage for sign-in sessions and your cart.
        Optional craft-analytics remain off unless you accept. Read our{' '}
        <Link to="/privacy" className="components-cookieconsentbanner-static-004" >
          DPDP Privacy Promise
        </Link>
        .
      </p>
      <div className="components-cookieconsentbanner-static-005" >
        <button
          type="button"
          onClick={() => save(false)} className="components-cookieconsentbanner-static-006">
          Essential Only
        </button>
        <button
          type="button"
          onClick={() => save(true)} className="components-cookieconsentbanner-static-007">
          Accept Essential + Analytics
        </button>
      </div>
    </aside>
  );
}
