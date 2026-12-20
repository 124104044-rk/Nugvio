import { useEffect, useRef } from "react";
import { useNavigate, useLocation } from "react-router-dom";
import { api } from "@/lib/api";
import { useAuth, SESSION_HINT_KEY } from "@/lib/auth";

// REMINDER: DO NOT HARDCODE THE URL, OR ADD ANY FALLBACKS OR REDIRECT URLS, THIS BREAKS THE AUTH
export default function AuthCallback() {
  const nav = useNavigate();
  const location = useLocation();
  const { setUser } = useAuth();
  const hasProcessed = useRef(false);

  useEffect(() => {
    if (hasProcessed.current) return;
    hasProcessed.current = true;
    (async () => {
      const params = new URLSearchParams(location.hash.replace(/^#/, ""));
      const sessionId = params.get("session_id");
      try {
        const { data } = await api.post("/auth/google/session", { session_id: sessionId });
        localStorage.setItem(SESSION_HINT_KEY, "1"); // cookie-only session: remember to check it on next startup
        setUser(data);
        window.history.replaceState(null, "", window.location.pathname);
        nav("/app", { replace: true, state: { user: data } });
      } catch {
        // AuthProvider skipped its /me check because of the session_id hash, so the
        // auth state is still "checking" (null). Resolve it, or /app would spin forever.
        setUser(false);
        window.history.replaceState(null, "", window.location.pathname);
        nav("/login", { replace: true });
      }
    })();
    // hasProcessed keeps this a single exchange even if these identities change later.
  }, [location.hash, nav, setUser]);

  return (
    <div className="min-h-screen flex items-center justify-center text-[var(--ink-soft)]" data-testid="auth-callback">
      Signing you in…
    </div>
  );
}
