import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { attempt } from "@/lib/useLoad";

/** True once the server says it can send email. Until then, pages don't offer codes. */
export function useEmailOn() {
  const [on, setOn] = useState(false);
  useEffect(() => {
    let live = true;
    (async () => {
      try { const r = await api.get("/auth/options"); if (live) setOn(r?.data?.email === true); } catch {} // not reachable: don't offer it
    })();
    return () => { live = false; };
  }, []);
  return on;
}

/** The box for the code from the email, with "Send a new code" (possible again after a minute). */
export default function EmailCode({ ticket, value, onChange }) {
  const [wait, setWait] = useState(60);
  useEffect(() => {
    if (wait <= 0) return undefined;
    const t = setTimeout(() => setWait(wait - 1), 1000);
    return () => clearTimeout(t);
  }, [wait]);
  const again = async () => {
    setWait(60);
    onChange("");
    await attempt(() => api.post("/auth/code/resend", { ticket }), "Couldn't send a new code. Please try again.");
  };
  return (
    <div className="mb-3">
      <label htmlFor="email-code" className="text-xs font-semibold text-[var(--ink-soft)]">Code from the email</label>
      <input id="email-code" data-testid="email-code" className="input mt-1" inputMode="numeric" autoComplete="one-time-code" required autoFocus maxLength={12}
        placeholder="1234 5678" value={value} onChange={(e) => onChange(e.target.value)} />
      <p className="text-xs text-[var(--ink-soft)] mt-1">It works for 10 minutes. Nothing there? Check your spam folder.</p>
      <button type="button" data-testid="code-resend" disabled={wait > 0} onClick={again} className="text-xs font-semibold text-[var(--text-link)] mt-2 disabled:opacity-60">
        {wait > 0 ? `Send a new code in ${wait}s` : "Send a new code"}
      </button>
    </div>
  );
}
