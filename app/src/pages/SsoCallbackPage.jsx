import React, { useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { useClerkBridge } from '../data/clerkConfig.js';
import './SsoCallbackPage.inline.css';

/* ==========================================================================
   SsoCallbackPage — completes Clerk OAuth redirects at /sso-callback
   --------------------------------------------------------------------------
   Does not import @clerk/react directly: delegates to ClerkBoundary's
   renderSsoCallback() when Clerk is active, or returns to /login cleanly
   when Clerk is disabled (e.g. static GitHub Pages builds).
   ========================================================================== */

export default function SsoCallbackPage() {
  const clerk = useClerkBridge();
  const navigate = useNavigate();

  useEffect(() => {
    if (!clerk.enabled) {
      navigate('/login', { replace: true });
    }
  }, [clerk.enabled, navigate]);

  return (
    <main
      id="main-content" className="pages-ssocallbackpage-static-001">
      <div className="pages-ssocallbackpage-static-002" >
        <p className="pages-ssocallbackpage-static-003" >
          Completing sign-in with HunarLink&hellip;
        </p>
        {clerk.enabled && clerk.renderSsoCallback ? clerk.renderSsoCallback() : null}
        <div id="clerk-captcha" />
      </div>
    </main>
  );
}
