import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { Download, KeyRound, LogOut, ShieldCheck, Trash2 } from "lucide-react";
import { api, TOKEN_KEY } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { isoDay } from "@/lib/dates";
import { attempt, useLoad } from "@/lib/useLoad";
import EmailCode from "@/components/EmailCode";

// The server sends a new token when it ends the other sessions. Google sign-ins use a cookie instead.
const keepSignedIn = (data) => { if (localStorage.getItem(TOKEN_KEY)) localStorage.setItem(TOKEN_KEY, data.token); };

/** Password, other devices, data export and account deletion. */
export default function AccountSettings() {
  const { logout } = useAuth();
  const nav = useNavigate();
  const { data: me, reload } = useLoad("/auth/me");
  const [check, setCheck] = useState({ ticket: "", code: "" });
  const hasPassword = me?.has_password !== false;
  const [pw, setPw] = useState({ current: "", next: "" });
  const [del, setDel] = useState({ open: false, word: "", password: "" });
  const [busy, setBusy] = useState(false);

  const run = async (work, fallback) => {
    setBusy(true);
    const data = await attempt(work, fallback);
    setBusy(false);
    return data;
  };

  const changePassword = async (e) => {
    e.preventDefault();
    const data = await run(() => api.post("/account/password", { current_password: pw.current, new_password: pw.next }), "Couldn't change your password. Please try again.");
    if (!data) return;
    keepSignedIn(data);
    setPw({ current: "", next: "" });
    toast.success("Password changed. Other devices were signed out.");
  };

  const confirmEmail = async (e) => {
    e.preventDefault();
    if (!check.ticket) {
      const sent = await run(() => api.post("/account/email/code"), "Couldn't send the code. Please try again.");
      if (sent) setCheck({ ticket: sent.ticket, code: "" });
      return;
    }
    if (!(await run(() => api.post("/account/email/verify", check), "Couldn't confirm your email. Please try again."))) return;
    toast.success("Email confirmed");
    setCheck({ ticket: "", code: "" });
    reload();
  };

  const logoutOthers = async () => {
    const data = await run(() => api.post("/account/logout-others"), "Couldn't sign out your other devices. Please try again.");
    if (!data) return;
    keepSignedIn(data);
    toast.success("All your other devices were signed out");
  };

  const download = async () => {
    const data = await run(() => api.get("/account/export"), "Couldn't prepare your data. Please try again.");
    if (!data) return;
    const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }));
    const a = Object.assign(document.createElement("a"), { href: url, download: `nugvio-data-${isoDay()}.json` });
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  };

  const deleteAccount = async (e) => {
    e.preventDefault();
    const data = await run(() => api.post("/account/delete", { confirm: del.word, password: del.password }), "Couldn't delete your account. Nothing may have been removed yet, so please try again.");
    if (!data) return;
    await logout();
    toast.success(data.complete === false ? "Your account is closed. The last of its data will be removed automatically." : "Your account and its data were deleted");
    nav("/");
  };

  return (
    <>
      <div className="card p-6" data-testid="settings-security">
        <div className="flex items-center gap-2 font-bold mb-4"><ShieldCheck size={17} /> Security</div>
        {me?.can_confirm_email && (
          <form onSubmit={confirmEmail} className="border-b border-[var(--border)] pb-4 mb-4" data-testid="confirm-email">
            <p className="text-sm mb-3"><b>Confirm your email.</b> It shows that {me.email} is really yours. Your account works either way.</p>
            {check.ticket && <EmailCode ticket={check.ticket} value={check.code} onChange={(code) => setCheck({ ...check, code })} />}
            <button data-testid="confirm-email-submit" disabled={busy} className="pill-btn btn-ghost text-sm">{check.ticket ? "Confirm" : "Email me a code"}</button>
          </form>
        )}
        {hasPassword ? (
          <form onSubmit={changePassword} className="space-y-3">
            <div>
              <label htmlFor="pw-current" className="text-xs font-semibold text-[var(--ink-soft)]">Current password</label>
              <input id="pw-current" data-testid="pw-current" className="input mt-1" type="password" autoComplete="current-password" required value={pw.current} onChange={(e) => setPw({ ...pw, current: e.target.value })} />
            </div>
            <div>
              <label htmlFor="pw-next" className="text-xs font-semibold text-[var(--ink-soft)]">New password (at least 8 characters)</label>
              <input id="pw-next" data-testid="pw-next" className="input mt-1" type="password" autoComplete="new-password" required minLength={8} maxLength={72} value={pw.next} onChange={(e) => setPw({ ...pw, next: e.target.value })} />
            </div>
            <button data-testid="pw-save" disabled={busy} className="pill-btn btn-primary text-sm inline-flex items-center gap-2"><KeyRound size={15} /> Change password</button>
          </form>
        ) : (
          <p className="text-sm text-[var(--ink-soft)]" data-testid="pw-google">You sign in with Google, so your password is managed in your Google account.</p>
        )}
        <div className="border-t border-[var(--border)] mt-5 pt-4">
          <button data-testid="logout-others" onClick={logoutOthers} disabled={busy} className="pill-btn btn-ghost text-sm inline-flex items-center gap-2"><LogOut size={15} /> Sign out other devices</button>
          <p className="text-xs text-[var(--ink-soft)] mt-2">Use this if you lost a phone or forgot to sign out on a shared computer.</p>
        </div>
      </div>

      <div className="card p-6" data-testid="settings-data">
        <div className="flex items-center gap-2 font-bold mb-4"><Download size={17} /> Your data</div>
        <button data-testid="export-data" onClick={download} disabled={busy} className="pill-btn btn-ghost text-sm inline-flex items-center gap-2"><Download size={15} /> Download my data</button>
        <p className="text-xs text-[var(--ink-soft)] mt-2">A file with everything NugVio stores about you. It contains your finances, so keep it somewhere private.</p>

        <div className="border-t border-[var(--border)] mt-5 pt-4">
          {!del.open ? (
            <button data-testid="delete-open" onClick={() => setDel({ ...del, open: true })} className="text-sm font-semibold inline-flex items-center gap-2" style={{ color: "var(--text-bad)" }}><Trash2 size={15} /> Delete my account</button>
          ) : (
            <form onSubmit={deleteAccount} className="space-y-3" data-testid="delete-form">
              <p className="text-sm"><b>This permanently deletes your account</b>, transactions, goals, debts, investments, points and Coach chats. It can't be undone. Download your data first if you want a copy.</p>
              <div>
                <label htmlFor="del-word" className="text-xs font-semibold text-[var(--ink-soft)]">Type DELETE to confirm</label>
                <input id="del-word" data-testid="delete-word" className="input mt-1" autoComplete="off" value={del.word} onChange={(e) => setDel({ ...del, word: e.target.value })} />
              </div>
              {hasPassword && (
                <div>
                  <label htmlFor="del-pw" className="text-xs font-semibold text-[var(--ink-soft)]">Your password</label>
                  <input id="del-pw" data-testid="delete-password" className="input mt-1" type="password" autoComplete="current-password" value={del.password} onChange={(e) => setDel({ ...del, password: e.target.value })} />
                </div>
              )}
              <div className="flex gap-2">
                <button data-testid="delete-confirm" disabled={busy || del.word !== "DELETE" || (hasPassword && !del.password)} className="pill-btn text-sm text-white disabled:opacity-40" style={{ background: "#BE123C" }}>Delete forever</button>
                <button type="button" className="pill-btn btn-ghost text-sm" onClick={() => setDel({ open: false, word: "", password: "" })}>Keep my account</button>
              </div>
            </form>
          )}
        </div>
      </div>
    </>
  );
}
