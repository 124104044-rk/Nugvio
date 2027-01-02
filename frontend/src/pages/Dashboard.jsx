import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { inr, moneyText } from "@/lib/currency";
import { showDate } from "@/lib/dates";
import SetupCard from "@/components/SetupCard";
import PaydayCard from "@/components/PaydayCard";
import QuickStart from "@/components/QuickStart";
import { useAuth } from "@/lib/auth";
import { Bot, TrendingUp, ShieldAlert, Trophy, ArrowRight, Coins, Plus } from "lucide-react";
import { RadialBarChart, RadialBar, PolarAngleAxis, ResponsiveContainer, AreaChart, Area, XAxis, YAxis, Tooltip } from "recharts";
import { Link } from "react-router-dom";

const SKIP_KEY = "nugvio_quickstart_skipped";

const QUICK = [["Add transaction", "/app/expenses"], ["Update balance", "/app/networth"], ["Add to a goal", "/app/goals"], ["Ask the Coach", "/app/coach"]];

export default function Dashboard() {
  const { user } = useAuth();
  const [score, setScore] = useState(null);
  const [nudges, setNudges] = useState([]);
  const [cashflow, setCashflow] = useState(null);
  const [goals, setGoals] = useState([]);
  const [expenses, setExpenses] = useState([]);
  const [loading, setLoading] = useState(true);
  const [failed, setFailed] = useState([]);
  const [visit, setVisit] = useState(0); // goes up after the first-time form, so the set-up list is asked for again
  const [skipped, setSkipped] = useState(() => localStorage.getItem(SKIP_KEY) === "1");

  // Each card loads independently: one failing call must not blank the whole page
  // or make the other cards claim there is no data.
  const load = useCallback(async () => {
    setLoading(true);
    const calls = [
      ["score", "/health-score/breakdown", setScore],
      ["nudges", "/nudges", (d) => setNudges(Array.isArray(d) ? d : [])],
      ["cashflow", "/cashflow/predict", setCashflow],
      ["goals", "/goals", (d) => setGoals(Array.isArray(d) ? d : [])],
      ["expenses", "/expenses?limit=6", (d) => setExpenses(Array.isArray(d) ? d : [])],
    ];
    const results = await Promise.allSettled(calls.map(([, url]) => api.get(url)));
    const bad = [];
    results.forEach((r, i) => {
      if (r.status === "fulfilled") calls[i][2](r.value.data);
      else bad.push(calls[i][0]);
    });
    setFailed(bad);
    setLoading(false);
  }, []);

  useEffect(() => { load(); }, [load]);

  // Text for a card with no rows: loading, failed, or genuinely empty.
  const emptyText = (key, text) =>
    loading ? "Loading…" : failed.includes(key) ? "Couldn't load this right now." : text;

  const toneClass = (t) => t==="danger"?"nudge-red":t==="warning"?"nudge-orange":t==="positive"?"nudge-green":"nudge-blue";

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <div className="font-hand text-2xl" style={{color:'var(--text-bad)'}}>hey {user?.name?.split(' ')[0] || 'friend'} —</div>
          <h1 className="text-4xl font-bold tracking-tight">Here's your next move.</h1>
        </div>
        <div className="chip" data-testid="dash-nugpoints">
          <Coins size={14} color="#F43F5E"/> <span className="font-bold">{user?.nug_points ?? 0}</span> NugPoints
        </div>
      </div>

      {!loading && failed.length > 0 && (
        <div className="card p-4 nudge-orange flex flex-wrap items-center justify-between gap-3" role="alert" data-testid="dash-load-error">
          <div className="text-sm">Some of your dashboard couldn't load. Your data is safe — please try again.</div>
          <button type="button" className="pill-btn btn-primary text-sm" onClick={load} data-testid="dash-retry">Retry</button>
        </div>
      )}

      {/* The main question first. Someone who has recorded neither a balance nor an income gets a short form. */}
      {cashflow?.payday?.needs?.length === 2 && !skipped
        ? <QuickStart onDone={(data) => { setCashflow(data); setVisit((v) => v + 1); load(); }} onSkip={() => { localStorage.setItem(SKIP_KEY, "1"); setSkipped(true); }} />
        : <PaydayCard data={cashflow} />}

      {cashflow?.this_month?.has_data && (
        <div className="grid grid-cols-2 md:grid-cols-3 gap-4" data-testid="dash-month">
          <div className="card p-4"><div className="text-xs text-[var(--ink-soft)]">Received this month</div><div className="text-2xl font-bold" style={{ color: "var(--text-good)" }}>{inr(cashflow.this_month.received)}</div></div>
          <div className="card p-4"><div className="text-xs text-[var(--ink-soft)]">Spent this month</div><div className="text-2xl font-bold">{inr(cashflow.this_month.spent)}</div></div>
          <div className="card p-4 col-span-2 md:col-span-1"><div className="text-xs text-[var(--ink-soft)]">Difference so far</div><div className="text-2xl font-bold">{inr(cashflow.this_month.received - cashflow.this_month.spent)}</div></div>
        </div>
      )}

      <div className="flex flex-wrap gap-2" data-testid="dash-quick">
        {QUICK.map(([label, to]) => <Link key={to} to={to} className="pill-btn btn-ghost text-sm inline-flex items-center gap-1.5">{to === "/app/expenses" && <Plus size={14} />}{label}</Link>)}
      </div>

      <SetupCard key={visit} />

      {/* Top nudge banner */}
      {nudges[0] && (
        <div className={`card p-5 ${toneClass(nudges[0].tone)}`} data-testid="dash-top-nudge">
          <div className="flex flex-wrap items-start gap-3">
            <div className="p-2 rounded-full bg-white border border-[var(--border)]"><Bot size={20}/></div>
            <div className="flex-1">
              <div className="text-xs uppercase tracking-wider text-[var(--ink-soft)] font-semibold">Next best action</div>
              <div className="text-lg font-semibold mt-1">{moneyText(nudges[0].title)}</div>
              <div className="text-sm text-[var(--ink-soft)] mt-1">{moneyText(nudges[0].message)}</div>
            </div>
            <Link to="/app/actions" className="pill-btn btn-primary text-sm inline-flex items-center gap-2" data-testid="act-now-btn">
              Act now <ArrowRight size={16}/>
            </Link>
          </div>
        </div>
      )}

      {/* Bento grid */}
      <div className="grid grid-cols-12 gap-5">
        {/* Health score */}
        <div className="card p-6 col-span-12 md:col-span-5" data-testid="dash-health-score">
          <div className="text-xs text-[var(--ink-soft)]">Financial Health Score</div>
          <div className="flex items-center gap-5 mt-3">
            <div className="w-32 h-32 lg:w-36 lg:h-36 shrink-0">
              <ResponsiveContainer>
                <RadialBarChart innerRadius="70%" outerRadius="100%" data={[{name:'s', value: score?.overall ?? 0, fill: score?.overall>=70?'#16A34A':score?.overall>=40?'#F97316':'#F43F5E'}]} startAngle={90} endAngle={-270}>
                  <PolarAngleAxis type="number" domain={[0,100]} tick={false} />
                  <RadialBar background dataKey="value" cornerRadius={100} />
                </RadialBarChart>
              </ResponsiveContainer>
            </div>
            <div>
              <div className="text-6xl font-extrabold leading-none" data-testid="dash-score">{score?.overall ?? '–'}</div>
              {!score && <div className="text-xs text-[var(--ink-soft)] mt-1">{emptyText("score", "")}</div>}
              {score && (score.overall == null
                ? <div className="text-sm text-[var(--ink-soft)] mt-1" data-testid="score-none">No score yet. It needs a few more records: {(score.missing ?? []).slice(0, 2).join(", ") || "spending, budgets or goals"}.</div>
                : <div className="text-sm text-[var(--ink-soft)] mt-1">out of 100{score.change_reason ? ` · ${score.change_reason}` : ""}</div>)}
              <div className="mt-3 space-y-1 text-sm">
                {(score?.components ?? []).filter((c) => c.counted !== false).slice(0, 3).map(c => (
                  <div key={c.key} className="flex justify-between gap-6"><span>{c.label}</span><b>{c.points}/{c.max}</b></div>
                ))}
              </div>
              <Link to="/app/actions" className="text-sm font-semibold text-[var(--text-link)] mt-2 inline-block" data-testid="dash-boost-score">Full breakdown →</Link>
            </div>
          </div>
        </div>

        {/* NugPoints wallet */}
        <div className="card tint-coral p-6 col-span-12 md:col-span-3" data-testid="dash-wallet">
          <div className="flex items-center gap-2"><Trophy size={18} color="#F43F5E"/> <div className="text-sm font-semibold">NugPoints Wallet</div></div>
          <div className="text-5xl font-extrabold mt-3">{user?.nug_points ?? 0}</div>
          <div className="text-xs text-[var(--ink-soft)] mt-1">Earned by saving, not spending</div>
          <Link to="/app/rewards" className="pill-btn btn-orange text-sm mt-4 inline-block" data-testid="dash-redeem">See badges →</Link>
        </div>

        {/* Cash flow */}
        <div className="card p-6 col-span-12 md:col-span-4" data-testid="dash-cashflow">
          <div className="text-xs text-[var(--ink-soft)]">30-day cashflow forecast</div>
          <div className="text-lg font-semibold">{cashflow?.avg_daily_spend > 0 ? `Avg daily spend ${inr(cashflow.avg_daily_spend)}` : cashflow ? "No everyday spending yet" : emptyText("cashflow", "No spending data yet.")}</div>
          {cashflow && !cashflow.forecast?.length ? (
            <p className="text-sm text-[var(--ink-soft)] mt-2" data-testid="dash-no-balance">
              <Link to="/app/networth" className="font-semibold text-[var(--text-link)]">Add your bank balance</Link> to see where the month is heading.
            </p>
          ) : <div className="h-32 mt-2">
            <ResponsiveContainer>
              <AreaChart data={cashflow?.forecast ?? []}>
                <defs>
                  <linearGradient id="g1" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="#2563EB" stopOpacity={0.4}/>
                    <stop offset="100%" stopColor="#2563EB" stopOpacity={0}/>
                  </linearGradient>
                </defs>
                <XAxis dataKey="day" hide/>
                <YAxis hide/>
                <Tooltip formatter={(v)=>[inr(v), "Balance"]} labelFormatter={(l)=>`In ${l} day${l === 1 ? "" : "s"}`}/>
                <Area type="monotone" dataKey="balance" stroke="#2563EB" strokeWidth={2} fill="url(#g1)"/>
              </AreaChart>
            </ResponsiveContainer>
          </div>}
          {cashflow?.warnings?.[0] && (
            <div className="text-xs mt-1 flex items-center gap-1" style={{color:'var(--text-bad)'}}>
              <ShieldAlert size={14}/> {moneyText(cashflow.warnings[0].message)}
            </div>
          )}
        </div>

        {/* Nudges list */}
        <div className="card p-6 col-span-12 md:col-span-7" data-testid="dash-nudges">
          <div className="flex items-center justify-between mb-3">
            <div className="text-lg font-semibold">Coach nudges</div>
            <TrendingUp size={18} color="#F97316"/>
          </div>
          <div className="space-y-3">
            {nudges.slice(1).map((n, i) => (
              <div key={n.id} className={`card p-4 ${toneClass(n.tone)} animate-slide`} style={{animationDelay:`${i*40}ms`}}>
                <div className="font-semibold">{moneyText(n.title)}</div>
                <div className="text-sm text-[var(--ink-soft)]">{moneyText(n.message)}</div>
              </div>
            ))}
            {nudges.length <= 1 && <div className="text-sm text-[var(--ink-soft)]">{emptyText("nudges", "Nothing else right now.")}</div>}
          </div>
        </div>

        {/* Recent expenses */}
        <div className="card p-6 col-span-12 md:col-span-5" data-testid="dash-recent-expenses">
          <div className="flex items-center justify-between mb-3">
            <div className="text-lg font-semibold">Recent transactions</div>
            <Link to="/app/expenses" className="text-sm font-semibold text-[var(--text-link)]">View all →</Link>
          </div>
          <div className="divide-y divide-[var(--border)]">
            {expenses.slice(0,6).map(e => (
              <div key={e.id} className="py-2 flex items-center justify-between">
                <div>
                  <div className="text-sm font-semibold">{e.description}</div>
                  <div className="text-xs text-[var(--ink-soft)]">{e.category} · {showDate(e.date)}</div>
                </div>
                <div className="font-bold" style={{ color: e.type === "income" ? "var(--text-good)" : "inherit" }}>{e.type === "income" ? "+" : ""}{inr(e.amount)}</div>
              </div>
            ))}
            {expenses.length===0 && <div className="text-sm text-[var(--ink-soft)] py-3">{emptyText("expenses", "No expenses yet. Add one from Transactions.")}</div>}
          </div>
        </div>

        {/* Goals summary */}
        <div className="card p-6 col-span-12" data-testid="dash-goals">
          <div className="flex items-center justify-between mb-3">
            <div className="text-lg font-semibold">Your goals</div>
            <Link to="/app/goals" className="text-sm font-semibold text-[var(--text-link)]">Manage →</Link>
          </div>
          <div className="grid md:grid-cols-3 gap-4">
            {goals.map(g => {
              const pct = Math.min(100, (g.saved_amount / g.target_amount) * 100);
              return (
                <div key={g.id} className="card p-4">
                  <div className="text-sm text-[var(--ink-soft)]">Goal</div>
                  <div className="font-semibold text-lg">{g.title}</div>
                  <div className="text-xs text-[var(--ink-soft)] mt-1">{inr(g.saved_amount)} / {inr(g.target_amount)}</div>
                  <div className="mt-2 h-2 rounded-full bg-slate-100">
                    <div className="h-2 rounded-full" style={{width:`${pct}%`, background: pct>=70?'#16A34A':'#2563EB'}}/>
                  </div>
                </div>
              );
            })}
            {goals.length===0 && <div className="text-sm text-[var(--ink-soft)]">{emptyText("goals", "No goals yet.")}</div>}
          </div>
        </div>
      </div>
    </div>
  );
}
