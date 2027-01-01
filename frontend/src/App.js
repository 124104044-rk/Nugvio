import { lazy, Suspense, useEffect, useState } from "react";
import "@/App.css";
import { BrowserRouter, Routes, Route, Navigate, useLocation } from "react-router-dom";
import { AuthProvider, useAuth } from "@/lib/auth";
import { ThemeProvider } from "@/lib/theme";
import { Toaster } from "sonner";
import AuthCallback from "@/components/AuthCallback";
import ErrorBoundary from "@/components/ErrorBoundary";

import Landing from "@/pages/Landing";
import AuthPage from "@/pages/Auth";
import AppShell from "@/components/AppShell";

// Each page downloads only when it is opened, so the first screen loads faster.
const Dashboard = lazy(() => import("@/pages/Dashboard"));
const Expenses = lazy(() => import("@/pages/Expenses"));
const Recurring = lazy(() => import("@/pages/Recurring"));
const Budgets = lazy(() => import("@/pages/Budgets"));
const Goals = lazy(() => import("@/pages/Goals"));
const Coach = lazy(() => import("@/pages/Coach"));
const Debts = lazy(() => import("@/pages/Debts"));
const Learn = lazy(() => import("@/pages/Learn"));
const Tax = lazy(() => import("@/pages/Tax"));
const Cashflow = lazy(() => import("@/pages/Cashflow"));
const Rewards = lazy(() => import("@/pages/Rewards"));
const Investments = lazy(() => import("@/pages/Investments"));
const ActionCenter = lazy(() => import("@/pages/ActionCenter"));
const NetWorth = lazy(() => import("@/pages/NetWorth"));
const Emergency = lazy(() => import("@/pages/Emergency"));
const Recap = lazy(() => import("@/pages/Recap"));
const SettingsPage = lazy(() => import("@/pages/Settings"));

// Shown while the saved session is being checked. The free backend sleeps when idle and
// can take up to a minute to wake, so explain the wait instead of a bare "Loading…".
function StartupLoading() {
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    const t = setTimeout(() => setSlow(true), 4000);
    return () => clearTimeout(t);
  }, []);
  return (
    <div className="min-h-screen flex flex-col items-center justify-center gap-4 p-10 text-center text-[var(--ink-soft)]" data-testid="auth-loading" role="status">
      <div className="h-8 w-8 rounded-full border-4 border-[var(--blue)] border-t-transparent animate-spin" aria-hidden="true" />
      <p>{slow ? "Waking up the server…" : "Loading…"}</p>
      {slow && <p className="text-sm max-w-sm">NugVio's server sleeps when it hasn't been used for a while. This can take up to a minute — your dashboard will open automatically.</p>}
    </div>
  );
}

// key={pathname} in Protected gives every page a fresh error boundary, so one broken page
// doesn't stop the others from opening.
function Page({ children }) {
  return (
    <ErrorBoundary>
      <Suspense fallback={<p className="text-sm text-[var(--ink-soft)]" role="status">Loading…</p>}>{children}</Suspense>
    </ErrorBoundary>
  );
}

function Protected({ children }) {
  const { pathname } = useLocation();
  const { user, authError, refresh } = useAuth();
  if (user === null && authError) {
    return (
      <div className="p-10 text-[var(--ink-soft)]" data-testid="auth-load-error" role="alert">
        <p className="mb-4">{authError}</p>
        <button type="button" className="pill-btn btn-primary" onClick={refresh} data-testid="auth-retry-btn">
          Retry
        </button>
      </div>
    );
  }
  if (user === null) return <StartupLoading />;
  // Logged-out / expired / signed-out users land on the home page, not the login form.
  if (user === false) return <Navigate to="/" replace />;
  return (
    <AppShell>
      <Page key={pathname}>{children}</Page>
    </AppShell>
  );
}

function AppRoutes() {
  // REMINDER: DO NOT HARDCODE THE URL, OR ADD ANY FALLBACKS OR REDIRECT URLS, THIS BREAKS THE AUTH
  const location = useLocation(); // read hash from here, not window.location.hash (not reactive)
  if (location.hash?.includes("session_id=")) return <AuthCallback />;
  return (
    <Routes>
            <Route path="/" element={<Landing />} />
            <Route path="/login" element={<AuthPage mode="login" />} />
            <Route path="/signup" element={<AuthPage mode="signup" />} />
            <Route path="/app" element={<Protected><Dashboard /></Protected>} />
            <Route path="/app/expenses" element={<Protected><Expenses /></Protected>} />
            <Route path="/app/recurring" element={<Protected><Recurring /></Protected>} />
            <Route path="/app/budgets" element={<Protected><Budgets /></Protected>} />
            <Route path="/app/goals" element={<Protected><Goals /></Protected>} />
            <Route path="/app/coach" element={<Protected><Coach /></Protected>} />
            <Route path="/app/debts" element={<Protected><Debts /></Protected>} />
            <Route path="/app/learn" element={<Protected><Learn /></Protected>} />
            <Route path="/app/tax" element={<Protected><Tax /></Protected>} />
            <Route path="/app/cashflow" element={<Protected><Cashflow /></Protected>} />
            <Route path="/app/rewards" element={<Protected><Rewards /></Protected>} />
            <Route path="/app/investments" element={<Protected><Investments /></Protected>} />
            <Route path="/app/actions" element={<Protected><ActionCenter /></Protected>} />
            <Route path="/app/networth" element={<Protected><NetWorth /></Protected>} />
            <Route path="/app/emergency" element={<Protected><Emergency /></Protected>} />
            <Route path="/app/recap" element={<Protected><Recap /></Protected>} />
            <Route path="/app/settings" element={<Protected><SettingsPage /></Protected>} />
            <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}

function App() {
  return (
    <div className="App">
      <ThemeProvider>
      <AuthProvider>
        <Toaster position="top-right" richColors />
        <BrowserRouter>
          <AppRoutes />
        </BrowserRouter>
      </AuthProvider>
      </ThemeProvider>
    </div>
  );
}

export default App;
