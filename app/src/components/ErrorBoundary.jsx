import React from 'react';
import './ErrorBoundary.inline.css';

/* ==========================================================================
   ErrorBoundary
   --------------------------------------------------------------------------
   What this is, in plain terms
   ----------------------------
   React renders a tree. If any component in that tree throws while rendering,
   React gives up on the *whole* tree — not just the broken branch. Without a
   boundary the user gets a blank white page: no header, no nav, no way back.
   That is the worst possible failure mode, because the site looks broken even
   when 95% of it is fine.

   An error boundary is a component that sits around part of the tree, catches
   the throw, and renders a fallback instead. React only lets *class*
   components do this (there is no hook equivalent yet), which is why this file
   looks different from every other component in the project.

   Two things are deliberate here:

   1. The fallback keeps the site's chrome — the brand mark and a way home —
      so the user is never stranded, and it never tries to render the page
      that just failed.
   2. Two boundaries are used, not one. The outer one (in main.jsx) wraps the
      providers so even a reducer crash is caught. The inner one (in App.jsx)
      wraps only the routed page, so a broken page still leaves a working
      header, cart and footer behind. Fixing one page should not require a
      reload.
   ========================================================================== */

export default class ErrorBoundary extends React.Component {
  constructor(props) {
    super(props);
    this.state = { error: null };
    this.handleReload = this.handleReload.bind(this);
    this.handleHome = this.handleHome.bind(this);
  }

  /* React calls this when a descendant throws. Returning a value puts the
     boundary into its failed state; returning null means "not my problem". */
  static getDerivedStateFromError(error) {
    return { error };
  }

  /* Runs after the fallback has been painted. Everything here is side-effect
     only: log it, so a real deployment can forward it to an error service.
     This must never throw, or React will unmount the fallback too. */
  componentDidCatch(error, info) {
    try {
      // eslint-disable-next-line no-console
      console.error('[HunarLink] render error', error, info?.componentStack);
    } catch {
      /* nothing sensible to do if even logging fails */
    }
  }

  /* Switching routes should clear the error. Without this, one bad URL would
     leave the fallback on screen until a hard reload, because the boundary
     does not notice that the child changed. */
  componentDidUpdate(prevProps) {
    if (this.state.error && prevProps.resetKey !== this.props.resetKey) {
      this.setState({ error: null });
    }
  }

  handleReload() {
    window.location.reload();
  }

  /* Full navigation rather than router state: if the crash came from bad
     persisted state, a client-side route change would re-read the same bad
     state and crash again. A document load starts the store clean. */
  handleHome() {
    const base = (import.meta.env.BASE_URL || '/').replace(/\/$/, '');
    window.location.assign(`${base}/`);
  }

  render() {
    const { error } = this.state;
    if (!error) return this.props.children;

    /* The outer boundary catches provider crashes, before any CSS-in-JS or
       theme class exists, so the fallback styles must be inline and
       self-sufficient. Nothing external is referenced. */
    return (
      <div
        role="alert" className="components-errorboundary-static-001">
        <div className="components-errorboundary-static-002" >
          <img
            src={`${import.meta.env.BASE_URL}img/brand/logo.svg`}
            alt=""
            width="48"
            height="56" className="components-errorboundary-static-003"
          loading="eager" decoding="async" />
          <h1 className="components-errorboundary-static-004">
            Something in this view failed to render
          </h1>
          <p className="components-errorboundary-static-005" >
            The rest of HunarLink is still running. Reloading usually fixes it; if it keeps
            happening, the catalogue and your saved cart are safe — nothing you did was lost.
          </p>
          <div className="components-errorboundary-static-006" >
            <button
              type="button"
              onClick={this.handleReload} className="components-errorboundary-static-007">
              Reload the page
            </button>
            <button
              type="button"
              onClick={this.handleHome} className="components-errorboundary-static-008">
              Back to the storefront
            </button>
          </div>
          {process.env.NODE_ENV !== 'production' && (
            <pre className="components-errorboundary-static-009">
              {String(error?.stack || error)}
            </pre>
          )}
        </div>
      </div>
    );
  }
}
