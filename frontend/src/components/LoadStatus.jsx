/** Shown near the top of a page: an error with Retry, or "Loading…" before the first data arrives. */
export default function LoadStatus({ data, error, loading, reload }) {
  if (error) {
    return (
      <div className="card p-4 nudge-orange flex flex-wrap items-center justify-between gap-3" role="alert" data-testid="load-error">
        <div className="text-sm">{error}</div>
        <button type="button" className="pill-btn btn-primary text-sm" onClick={reload} disabled={loading} data-testid="load-retry">
          {loading ? "Retrying…" : "Retry"}
        </button>
      </div>
    );
  }
  if (loading && !data) return <div className="text-sm text-[var(--ink-soft)]" role="status">Loading…</div>;
  return null;
}
