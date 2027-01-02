import { useEffect, useRef, useState } from "react";
import { useNavigate, useLocation } from "react-router-dom";
import { toast } from "sonner";
import { apiErrorMessage } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useEmailOn } from "@/components/EmailCode";

const clearHash = () => window.history.replaceState(null, "", window.location.pathname);

// REMINDER: DO NOT HARDCODE THE URL, OR ADD ANY FALLBACKS OR REDIRECT URLS, THIS BREAKS THE AUTH
export default function AuthCallback() {
  const nav = useNavigate();
  const location = useLocation();
  const { setUser, googleSession, linkGoogle } = useAuth();
  const emailOn = useEmailOn();
  const hasProcessed = useRef(false);
  const [link, setLink] = useState(null); // { token, message }: this email has a password account
  const [password, setPassword] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (hasProcessed.current) return;
    hasProcessed.current = true;
    (async () => {
      const params = new URLSearchParams(location.hash.replace(/^#/, ""));
      try {
        const data = await googleSession(params.get("session_id"));
        clearHash();
        nav("/app", { replace: true, state: { user: data } });
      } catch (e) {
        const d = e?.response?.data;
        if (e?.response?.status === 409 && d?.link_token) {
          setLink({ token: d.link_token, message: d.detail });
          return;
        }
        // AuthProvider skipped its /me check because of the session_id hash, so the
        // auth state is still "checking" (null). Resolve it, or /app would spin forever.
        setUser(false);
        clearHash();
        toast.error(apiErrorMessage(e, "Google sign-in didn't work. Please try again."));
        nav("/login", { replace: true });
      }
    })();
    // hasProcessed keeps this a single exchange even if these identities change later.
  }, [location.hash, nav, setUser, googleSession]);

  const connect = async (e) => {
    e.preventDefault();
    setBusy(true); setErr("");
    try {
      const data = await linkGoogle(link.token, password);
      clearHash();
      nav("/app", { replace: true, state: { user: data } });
    } catch (e2) {
      setErr(apiErrorMessage(e2, "Couldn't connect Google. Please try again."));
      setBusy(false);
    }
  };
  const cancel = () => { setUser(false); clearHash(); nav("/login", { replace: true }); };

  // The proof goes along, so setting a new password with an emailed code connects Google as well.
  const forgot = () => { setUser(false); clearHash(); nav("/forgot", { replace: true, state: { linkToken: link.token } }); };

  if (link) {
    return (
      <div className="min-h-screen flex items-center justify-center p-6 paper-grain">
        <form onSubmit={connect} className="w-full max-w-sm card p-8" data-testid="google-link-form">
          <h1 className="text-2xl font-bold">Connect Google</h1>
          <p className="text-sm text-[var(--ink-soft)] mt-2">{link.message}</p>
          <label htmlFor="link-password" className="block text-xs font-semibold text-[var(--ink-soft)] mt-5">NugVio password</label>
          <input id="link-password" data-testid="link-password" type="password" autoComplete="current-password" required autoFocus className="input mt-1" value={password} onChange={(e) => setPassword(e.target.value)} />
          {err && <div className="text-sm text-[var(--text-bad)] mt-2" role="alert" data-testid="link-error">{err}</div>}
          <button data-testid="link-submit" disabled={busy} className="pill-btn btn-primary w-full mt-4">{busy ? "Please wait…" : "Connect and log in"}</button>
          <button type="button" onClick={cancel} className="pill-btn btn-ghost w-full mt-2">Cancel</button>
          {emailOn ? (
            <p className="text-xs text-[var(--ink-soft)] mt-4">Forgot it, or didn't create this account? <button type="button" data-testid="link-forgot" onClick={forgot} className="font-semibold text-[var(--text-link)]">Get a code by email</button> and set a new password. That signs out everyone else.</p>
          ) : (
            <p className="text-xs text-[var(--ink-soft)] mt-4">Didn't create this account? Someone else may have used your email address. Choose Cancel, and don't guess the password.</p>
          )}
        </form>
      </div>
    );
  }
  return (
    <div className="min-h-screen flex items-center justify-center text-[var(--ink-soft)]" data-testid="auth-callback">
      Signing you in…
    </div>
  );
}
