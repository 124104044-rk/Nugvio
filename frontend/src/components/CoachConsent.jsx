import { useState } from "react";
import { api } from "@/lib/api";
import { attempt } from "@/lib/useLoad";
import { useAuth } from "@/lib/auth";

/** Asked once before the Coach is used. The server refuses to send anything to Google without it. */
export default function CoachConsent() {
  const { setUser } = useAuth();
  const [adult, setAdult] = useState(false);
  const [share, setShare] = useState(false);
  const [busy, setBusy] = useState(false);
  const agree = async () => {
    setBusy(true);
    const me = await attempt(() => api.patch("/me", { coach_ok: true }), "Couldn't save that. Please try again.");
    setBusy(false);
    if (me) setUser(me);
  };
  return (
    <div className="card p-6 max-w-2xl space-y-4" data-testid="coach-consent">
      <h2 className="text-xl font-bold">Before you start</h2>
      <p className="text-sm">The Coach uses Google Gemini, an AI service. To answer, NugVio sends Google your question, your recent chat and a summary of what you recorded: income, spending, budgets, goals, debts and investments. Your email and password are never sent.</p>
      <p className="text-sm">AI can be wrong. It teaches and explains; it isn't a registered adviser. The rest of NugVio works without it.</p>
      <label className="flex gap-3 text-sm cursor-pointer"><input type="checkbox" data-testid="consent-adult" checked={adult} onChange={(e) => setAdult(e.target.checked)} /> I am 18 or older.</label>
      <label className="flex gap-3 text-sm cursor-pointer"><input type="checkbox" data-testid="consent-share" checked={share} onChange={(e) => setShare(e.target.checked)} /> I agree to send this information to Google to get answers.</label>
      <button type="button" disabled={!adult || !share || busy} onClick={agree} className="pill-btn btn-primary disabled:opacity-50" data-testid="consent-agree">Start the Coach</button>
    </div>
  );
}
