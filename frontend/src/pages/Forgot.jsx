import { useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { api, apiErrorMessage } from "@/lib/api";
import EmailCode from "@/components/EmailCode";

/** Forgotten password: email, then the code and a new password. */
export default function Forgot() {
  const linkToken = useLocation().state?.linkToken; // came from "Connect Google": the reset can connect it too
  const [email, setEmail] = useState("");
  const [ticket, setTicket] = useState("");
  const [code, setCode] = useState("");
  const [password, setPassword] = useState("");
  const [done, setDone] = useState(null);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true); setErr("");
    try {
      if (!ticket) setTicket((await api.post("/auth/password/forgot", { email })).data.ticket);
      else setDone((await api.post("/auth/password/reset", { ticket, code, new_password: password, ...(linkToken ? { link_token: linkToken } : {}) })).data);
    } catch (e2) {
      setErr(apiErrorMessage(e2, "That didn't work. Please try again."));
    }
    setBusy(false);
  };

  return (
    <div className="min-h-screen flex items-center justify-center p-6 paper-grain">
      {done ? (
        <div className="w-full max-w-sm card p-8" data-testid="reset-done" role="status">
          <h1 className="text-2xl font-bold">Password changed</h1>
          <p className="text-sm text-[var(--ink-soft)] mt-2">All devices were signed out. {done.google_linked ? "You can log in with Google or your new password." : "Log in with your new password."}</p>
          {done.unconfirmed_before && (
            <p className="text-sm mt-3" data-testid="reset-check"><b>Please check what's in the account.</b> This email had never been confirmed before, so if you didn't create the account yourself, someone else may have added things to it. You can delete the account in Settings.</p>
          )}
          <Link to="/login" className="pill-btn btn-primary w-full mt-5 block text-center" data-testid="reset-login">Log in</Link>
        </div>
      ) : (
        <form onSubmit={submit} className="w-full max-w-sm card p-8" data-testid="forgot-form">
          <h1 className="text-2xl font-bold">Reset your password</h1>
          <p className="text-sm text-[var(--ink-soft)] mt-2 mb-5" data-testid="forgot-text">
            {ticket ? `If ${email} has a NugVio account, we sent it an email. Type the code from it here.` : "We'll email you a code to set a new password."}
          </p>
          {!ticket ? (
            <div className="mb-3">
              <label htmlFor="forgot-email" className="text-xs font-semibold text-[var(--ink-soft)]">Email</label>
              <input id="forgot-email" data-testid="forgot-email" type="email" autoComplete="email" required className="input mt-1" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="you@example.com" />
            </div>
          ) : (
            <>
              <EmailCode ticket={ticket} value={code} onChange={setCode} />
              <div className="mb-3">
                <label htmlFor="forgot-password" className="text-xs font-semibold text-[var(--ink-soft)]">New password (at least 8 characters)</label>
                <input id="forgot-password" data-testid="forgot-password" type="password" autoComplete="new-password" required minLength={8} maxLength={72} className="input mt-1" value={password} onChange={(e) => setPassword(e.target.value)} />
              </div>
            </>
          )}
          {err && <div className="text-sm text-[var(--coral)] my-2" role="alert" data-testid="forgot-error">{err}</div>}
          <button data-testid="forgot-submit" disabled={busy} className="pill-btn btn-primary w-full mt-2">{busy ? "Please wait…" : ticket ? "Set new password" : "Send code"}</button>
          {ticket && <button type="button" data-testid="forgot-restart" onClick={() => { setTicket(""); setCode(""); setErr(""); }} className="pill-btn btn-ghost w-full mt-2">Use a different email</button>}
          <div className="text-sm text-center mt-5"><Link to="/login" className="font-semibold text-[var(--blue)]">Back to log in</Link></div>
        </form>
      )}
    </div>
  );
}
