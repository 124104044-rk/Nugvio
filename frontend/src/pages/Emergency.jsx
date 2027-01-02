import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { postOnce } from "@/lib/postOnce";
import { inr, sym } from "@/lib/currency";
import { daysFromToday } from "@/lib/dates";
import { attempt, useLoad } from "@/lib/useLoad";
import LoadStatus from "@/components/LoadStatus";
import { toast } from "sonner";
import { ShieldCheck, ShieldAlert, Plus } from "lucide-react";

export default function Emergency() {
  const { user, setUser } = useAuth();
  const [months, setM] = useState(user?.emergency_months || 6);
  const [busy, setBusy] = useState(false);
  const page = useLoad(`/emergency-fund?months=${months}`);
  const d = page.data;
  const load = page.reload;
  const [amt, setAmt] = useState("");

  const pickMonths = async (m) => {
    setM(m);
    const me = await attempt(() => api.patch("/me", { emergency_months: m }), "Couldn't save your target. Please try again.");
    if (me) setUser(me);
  };

  const createGoal = async () => {
    setBusy(true);
    const ok = await attempt(() => postOnce("/goals", { emergency: true, title: "Emergency Fund", target_amount: Math.max(10000, Math.round(d.recommended)), target_date: daysFromToday(365), icon: "shield" }),
      "Couldn't create the goal. Please try again.");
    setBusy(false);
    if (!ok) return;
    toast.success("Emergency Fund goal created");
    load();
  };

  const contribute = async () => {
    const v = parseFloat(amt);
    if (!(v > 0) || !d?.goal_id) return;
    setBusy(true);
    const data = await attempt(() => postOnce(`/goals/${d.goal_id}/contribute`, { amount: v }), "Couldn't add the money. Please try again.");
    setBusy(false);
    if (!data) return;
    setAmt("");
    toast.success(data.replayed ? "That was already saved" : data.earned_points ? `+${data.earned_points} NugPoints. Fund topped up` : "Fund topped up");
    load();
  };

  const healthy = !!d?.has_data && d.gap === 0;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-4xl font-bold">Emergency Fund</h1>
        <p className="text-[var(--ink-soft)] mt-1">Your shield against job loss, medical bills, or life surprises.</p>
      </div>

      <LoadStatus {...page} />

      <div className="flex flex-wrap items-center gap-2">
        <span className="text-sm text-[var(--ink-soft)]">Cover</span>
        {[3, 6, 9, 12].map((m) => (
          <button key={m} aria-pressed={months === m} data-testid={`ef-months-${m}`} onClick={() => pickMonths(m)} className={`pill-btn text-sm ${months === m ? "btn-primary" : "btn-ghost"}`}>{m} months</button>
        ))}
        <span className="text-sm text-[var(--ink-soft)]">of essentials</span>
      </div>

      {d && !d.has_data && (
        <div className="card p-5 nudge-blue" data-testid="ef-no-data">
          <div className="font-semibold">Record some spending to get your target</div>
          <p className="text-sm text-[var(--ink-soft)] mt-1">The recommended amount is based on what you actually spend on rent, food, bills and other essentials.</p>
          <Link to="/app/expenses" className="pill-btn btn-primary text-sm inline-block mt-3">Add expenses</Link>
        </div>
      )}

      {d && <div className="grid md:grid-cols-4 gap-4">
        <div className="card p-5" data-testid="ef-essentials">
          <div className="text-xs text-[var(--ink-soft)]">Monthly essential expenses</div>
          <div className="text-3xl font-bold">{d.has_data ? inr(d.monthly_essentials) : "–"}</div>
          <div className="text-xs text-[var(--ink-soft)] mt-1">Averaged from your spending over up to 3 months</div>
        </div>
        <div className="card p-5" data-testid="ef-recommended">
          <div className="text-xs text-[var(--ink-soft)]">Recommended fund ({months} mo)</div>
          <div className="text-3xl font-bold">{d.has_data ? inr(d.recommended) : "–"}</div>
        </div>
        <div className="card p-5" data-testid="ef-current">
          <div className="text-xs text-[var(--ink-soft)]">Current fund</div>
          <div className="text-3xl font-bold" style={{ color: "var(--text-good)" }}>{inr(d?.current ?? 0)}</div>
          {d.has_data && <div className="text-xs text-[var(--ink-soft)] mt-1">{d.coverage_pct}% covered</div>}
        </div>
        <div className={`card p-5 ${healthy ? "nudge-green" : "nudge-orange"}`} data-testid="ef-gap">
          <div className="text-xs text-[var(--ink-soft)] flex items-center gap-1">
            {healthy ? <ShieldCheck size={14} color="#16A34A" /> : <ShieldAlert size={14} color="#F97316" />} Gap
          </div>
          <div className="text-3xl font-bold" style={{ color: healthy ? "var(--text-good)" : "var(--text-warn)" }}>{d.has_data ? inr(d.gap) : "–"}</div>
        </div>
      </div>}

      {d?.has_data && <div className="card p-6" data-testid="ef-progress">
        <div className="flex justify-between text-sm mb-2">
          <span className="font-semibold">Progress toward {months}-month cushion</span>
          <span className="text-[var(--ink-soft)]">{inr(d?.current ?? 0)} / {inr(d?.recommended ?? 0)}</span>
        </div>
        <div className="h-4 rounded-full bg-slate-100 overflow-hidden">
          <div className="h-full rounded-full" style={{ width: `${d?.coverage_pct ?? 0}%`, background: healthy ? "#16A34A" : "#F97316" }} />
        </div>
      </div>}

      {d && d.gap > 0 && (
        <div className="space-y-3">
          <h2 className="text-lg font-bold">Your monthly saving plan</h2>
          <div className="grid md:grid-cols-3 gap-4">
            {d.plans.map((p) => (
              <div key={p.months} className="card p-5" data-testid={`ef-plan-${p.months}`}>
                <div className="text-xs text-[var(--ink-soft)]">Close the gap in {p.months} months</div>
                <div className="text-2xl font-bold mt-1">{inr(p.monthly_saving)}<span className="text-sm font-semibold text-[var(--ink-soft)]">/month</span></div>
              </div>
            ))}
          </div>
        </div>
      )}

      {d && <div className="card p-6" data-testid="ef-action">
        {!d.goal_id ? (
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <div className="font-semibold">No emergency fund goal yet</div>
              <div className="text-sm text-[var(--ink-soft)]">Create one and every rupee you add earns NugPoints.</div>
            </div>
            <button data-testid="ef-create-goal" onClick={createGoal} disabled={busy} className="pill-btn btn-primary inline-flex items-center gap-2"><Plus size={16} /> Create Emergency Fund goal</button>
          </div>
        ) : (
          <div className="flex flex-wrap items-center gap-3">
            <div className="flex-1 min-w-[200px]">
              <div className="font-semibold">Top up "{d?.goal_title}"</div>
              <div className="text-sm text-[var(--ink-soft)]">Contributions count toward your fund and earn NugPoints.</div>
            </div>
            <input data-testid="ef-contrib-input" className="input !w-40" aria-label="Amount to add" type="number" min="1" placeholder={`${sym()} amount`} value={amt} onChange={(e) => setAmt(e.target.value)} />
            <button data-testid="ef-contrib-btn" onClick={contribute} disabled={busy} className="pill-btn btn-orange whitespace-nowrap">Add to fund →</button>
          </div>
        )}
      </div>}
    </div>
  );
}
