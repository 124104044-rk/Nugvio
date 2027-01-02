import { Link } from "react-router-dom";
import { useLoad } from "@/lib/useLoad";
import { showDate } from "@/lib/dates";
import LoadStatus from "@/components/LoadStatus";
import { inr } from "@/lib/currency";
import { toast } from "sonner";
import { Copy, Flame, PiggyBank, Receipt, Target, HeartPulse, Wallet } from "lucide-react";


export default function Recap() {
  const page = useLoad("/recap/weekly");
  const d = page.data;

  const share = async () => {
    const t = [
      "My Week in Money — NugVio",
      `Saved: ${inr(d.saved)}`,
      `Spent: ${inr(d.spent)} (${d.spend_delta <= 0 ? "" : "+"}${inr(d.spend_delta)} vs last week)`,
      d.budget_used_pct != null ? `Budget used: ${d.budget_used_pct}%` : null,
      d.goal_progress_pct != null ? `Goal progress: +${d.goal_progress_pct}%` : null,
      `Streak: ${d.streak_days} days`,
      d.health_score == null ? null : `Financial Health: ${d.health_score}${d.health_delta != null ? ` (${d.health_delta >= 0 ? "+" : ""}${d.health_delta})` : ""}`,
    ].filter(Boolean).join("\n");
    try {
      await navigator.clipboard.writeText(t);
      toast.success("Recap copied — paste it anywhere");
    } catch {
      toast.error("Couldn't copy automatically");
    }
  };

  const spendDown = d && d.spend_delta <= 0;

  const Row = ({ icon: Icon, color, label, value, sub, tid }) => (
    <div className="flex items-center justify-between p-4 border-b border-[var(--border)]" data-testid={tid}>
      <div className="flex items-center gap-3">
        <div className="p-2 rounded-full" style={{ background: `${color}18` }}><Icon size={18} color={color} /></div>
        <div className="font-semibold">{label}</div>
      </div>
      <div className="text-right">
        <div className="text-xl font-bold">{value}</div>
        {sub && <div className="text-xs text-[var(--ink-soft)]">{sub}</div>}
      </div>
    </div>
  );

  return (
    <div className="space-y-6 max-w-2xl">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <div className="font-hand text-2xl" style={{ color: "var(--text-bad)" }}>the last 7 days —</div>
          <h1 className="text-4xl font-bold">Your Week in Money</h1>
          {d && <p className="text-[var(--ink-soft)] mt-1">{showDate(d.period.from)} to {showDate(d.period.to)}</p>}
        </div>
        <button data-testid="recap-share" onClick={share} disabled={!d} className="pill-btn btn-primary inline-flex items-center gap-2"><Copy size={15} /> Copy recap</button>
      </div>

      <LoadStatus {...page} />
      {d && d.has_data === false && (
        <div className="card p-5 nudge-blue" data-testid="recap-empty">
          <div className="font-semibold">Nothing recorded in the last two weeks</div>
          <p className="text-sm text-[var(--ink-soft)] mt-1">That isn't the same as spending nothing. Add a few transactions and this page fills in.</p>
          <Link to="/app/expenses" className="pill-btn btn-primary text-sm inline-block mt-3">Add transactions</Link>
        </div>
      )}
      {d && (
        <div className="card p-0 overflow-hidden" data-testid="recap-card">
          <Row icon={PiggyBank} color="#16A34A" label="Saved toward goals" value={inr(d.saved)} tid="recap-saved" />
          <Row icon={Receipt} color={spendDown ? "#16A34A" : "#F97316"} label="Spent this week" value={inr(d.spent)}
            sub={`${spendDown ? "↓" : "↑"} ${inr(Math.abs(d.spend_delta))} vs last week${d.top_category ? ` · top: ${d.top_category.name}` : ""}`} tid="recap-spent" />
          {d.budget_used_pct != null && (
            <Row icon={Wallet} color={d.budget_used_pct > 90 ? "#F43F5E" : "#2563EB"} label="Monthly budget used" value={`${d.budget_used_pct}%`} tid="recap-budget" />
          )}
          {d.goal_progress_pct != null && <Row icon={Target} color="#2563EB" label="Goal progress this week" value={`+${d.goal_progress_pct}%`} tid="recap-goals" />}
          <Row icon={Flame} color="#F97316" label="Financial streak" value={`${d.streak_days} days`} tid="recap-streak" />
          <Row icon={HeartPulse} color="#F43F5E" label="Financial Health"
            sub={d.health_score == null ? "Needs a few more records" : d.health_reason} value={<span>{d.health_score ?? "–"}{d.health_delta != null && <span className="text-sm font-bold ml-1" style={{ color: d.health_delta >= 0 ? "var(--text-good)" : "var(--text-bad)" }}>({d.health_delta >= 0 ? "+" : ""}{d.health_delta})</span>}</span>} tid="recap-health" />
        </div>
      )}

      <div className="card p-5 nudge-blue text-sm" data-testid="recap-note">
        The last seven days, today included, compared with the seven before.
      </div>
    </div>
  );
}
