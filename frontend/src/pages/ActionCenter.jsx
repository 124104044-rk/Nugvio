import { useLoad } from "@/lib/useLoad";
import { moneyText } from "@/lib/currency";
import LoadStatus from "@/components/LoadStatus";
import { Link } from "react-router-dom";
import { AlertTriangle, TrendingUp, Info, PartyPopper, ArrowRight, Sparkles } from "lucide-react";

const SEV = {
  high: { cls: "nudge-red", icon: AlertTriangle, color: "var(--text-bad)", label: "Act now" },
  medium: { cls: "nudge-orange", icon: TrendingUp, color: "var(--text-warn)", label: "Worth fixing" },
  low: { cls: "nudge-blue", icon: Info, color: "var(--text-link)", label: "Good to do" },
  win: { cls: "nudge-green", icon: PartyPopper, color: "var(--text-good)", label: "Win" },
};

export default function ActionCenter() {
  const insights = useLoad("/action-center");
  const score = useLoad("/health-score/breakdown");
  const data = insights.data;
  const breakdown = score.data;

  return (
    <div className="space-y-6">
      <div>
        <div className="font-hand text-2xl" style={{ color: "var(--text-bad)" }}>your money, decoded —</div>
        <h1 className="text-4xl font-bold">What should I do today?</h1>
        <p className="text-[var(--ink-soft)] mt-1">The most urgent first. Each one comes with a next step.</p>
      </div>

      {(insights.error || score.error) && (
        <LoadStatus error={insights.error || score.error} loading={insights.loading || score.loading} reload={() => { insights.reload(); score.reload(); }} />
      )}

      <div className="grid lg:grid-cols-3 gap-5">
        <div className="lg:col-span-2 space-y-3" data-testid="action-insights">
          {(data?.insights ?? []).map((ins, i) => {
            const S = SEV[ins.severity] || SEV.low;
            return (
              <div key={ins.id} className={`card p-5 ${S.cls} animate-slide`} style={{ animationDelay: `${i * 40}ms` }} data-testid={`insight-${ins.id}`}>
                <div className="flex flex-wrap sm:flex-nowrap items-start gap-3">
                  <div className="p-2 rounded-full bg-white border border-[var(--border)]"><S.icon size={18} color={S.color} /></div>
                  <div className="flex-1 min-w-[200px]">
                    <div className="text-xs uppercase tracking-wider font-semibold" style={{ color: S.color }}>{S.label}</div>
                    <div className="text-lg font-semibold mt-0.5">{moneyText(ins.title)}</div>
                    <div className="text-sm text-[var(--ink-soft)] mt-1">{moneyText(ins.message)}</div>
                  </div>
                  <Link to={ins.route} className="pill-btn btn-primary text-sm whitespace-nowrap inline-flex items-center gap-1.5" data-testid={`action-btn-${ins.id}`}>
                    {ins.action_label} <ArrowRight size={14} />
                  </Link>
                </div>
              </div>
            );
          })}
          {!data && insights.loading && <div className="card p-6 text-[var(--ink-soft)]">Analyzing your money…</div>}
        </div>

        <div className="space-y-5">
          <div className="card p-6" data-testid="score-breakdown">
            <div className="text-xs text-[var(--ink-soft)]">Financial Health</div>
            <div className="flex items-baseline gap-2">
              <div className="text-5xl font-extrabold">{breakdown?.overall ?? "–"}</div>
              <div className="text-[var(--ink-soft)]">/100</div>
            </div>
            <div className="mt-4 space-y-3">
              {(breakdown?.components ?? []).map((c) => (
                <div key={c.key} data-testid={`score-comp-${c.key}`}>
                  <div className="flex justify-between text-sm mb-1">
                    <span>{c.label}</span>
                    <b>{c.counted === false ? "Not counted" : `${c.points}/${c.max}`}</b>
                  </div>
                  {c.counted !== false && <div className="h-2 rounded-full bg-slate-100 overflow-hidden">
                    <div className="h-full rounded-full" style={{ width: `${c.pct}%`, background: c.pct >= 70 ? "#16A34A" : c.pct >= 40 ? "#F97316" : "#F43F5E" }} />
                  </div>}
                  {c.how && <div className="text-xs text-[var(--ink-soft)] mt-1">{c.how}</div>}
                </div>
              ))}
            </div>
            {breakdown && breakdown.overall == null && (
              <p className="text-sm mt-4" data-testid="score-none">No score yet: only {breakdown.counted} of {breakdown.parts} parts have data. A score from so little would be misleading.</p>
            )}
            {breakdown?.changes?.length > 0 && (
              <div className="text-sm mt-4" data-testid="score-changes">
                <div className="font-semibold">Since last week{breakdown.delta != null ? ` (${breakdown.delta >= 0 ? "+" : ""}${breakdown.delta})` : ""}</div>
                <ul className="list-disc pl-5 text-[var(--ink-soft)]">{breakdown.changes.map((c) => <li key={c}>{c}</li>)}</ul>
              </div>
            )}
            {breakdown?.missing?.length > 0 && (
              <p className="text-xs text-[var(--ink-soft)] mt-4" data-testid="score-missing">
                Based only on what you've added. Still missing: {breakdown.missing.join(", ")}.
              </p>
            )}
            <p className="text-xs text-[var(--ink-soft)] mt-2">This is NugVio's own learning score. It is not a credit score.</p>
          </div>

          {breakdown?.actions?.length > 0 && <div className="card tint-blue p-6" data-testid="score-target-card">
            <div className="flex items-center gap-2 font-semibold"><Sparkles size={16} color="#2563EB" /> What would raise it</div>
            <p className="text-sm text-[var(--ink-soft)] mt-1">The parts with the most room:</p>
            <div className="mt-3 space-y-2">
              {(breakdown?.actions ?? []).map((a, i) => (
                <div key={i} className="card p-3 bg-white" data-testid={`score-action-${i}`}>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <div className="text-sm font-semibold">{moneyText(a.title)}</div>
                      <div className="text-xs text-[var(--ink-soft)] mt-0.5">{moneyText(a.message)}</div>
                      <div className="text-xs font-semibold mt-1" style={{ color: "var(--text-good)" }}>up to +{a.potential_gain} pts ({a.component})</div>
                    </div>
                    <Link to={a.route} className="pill-btn btn-ghost text-xs whitespace-nowrap">{a.label}</Link>
                  </div>
                </div>
              ))}
            </div>
          </div>}
        </div>
      </div>
    </div>
  );
}
