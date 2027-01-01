import { cloneElement, Suspense } from "react";
import ErrorBoundary from "@/components/ErrorBoundary";
import { useAmountsHidden } from "@/lib/useAmountsHidden";

/** Wraps every signed-in page: loading text, error message, and redrawing when amounts are hidden or shown. */
export default function Page({ children }) {
  useAmountsHidden();
  // A fresh copy of the page element makes React redraw it, so its amounts change at once
  // without the page losing what the user was typing.
  const page = cloneElement(children);
  return (
    <ErrorBoundary>
      <Suspense fallback={<p className="text-sm text-[var(--ink-soft)]" role="status">Loading…</p>}>{page}</Suspense>
    </ErrorBoundary>
  );
}
