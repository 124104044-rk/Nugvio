import { Component } from "react";

/** Without this, one broken page would leave the whole app blank. */
export default class ErrorBoundary extends Component {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  render() {
    if (!this.state.failed) return this.props.children;
    return (
      <div className="card p-6" role="alert" data-testid="page-error">
        <div className="font-semibold">This page ran into a problem.</div>
        <p className="text-sm text-[var(--ink-soft)] mt-1">Your data is safe. Reloading usually fixes it, especially just after an update.</p>
        <button type="button" className="pill-btn btn-primary text-sm mt-4" onClick={() => window.location.reload()}>Reload</button>
      </div>
    );
  }
}
