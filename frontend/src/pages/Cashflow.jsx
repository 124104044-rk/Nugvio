import { Link } from "react-router-dom";
import { AreaChart, Area, XAxis, YAxis, ResponsiveContainer, ReferenceLine, Tooltip } from "recharts";
import { ShieldAlert } from "lucide-react";
import { useLoad } from "@/lib/useLoad";
import { inr, inrShort, moneyText } from "@/lib/currency";
import { showDate } from "@/lib/dates";
import LoadStatus from "@/components/LoadStatus";
import PaydayCard from "@/components/PaydayCard";

const STATUS = {
  enough: { cls: "nudge-green", title: "Your expected income covers the next 30 days" },
  short: { cls: "nudge-red", title: "Your expected income may not cover the next 30 days" },
  unknown: { cls: "nudge-blue", title: "Add your income to see if the month is covered" },
};

const dueText = (e) => {
  if (e.status === "due_today") return "Due today";
  if (!e.overdue) return showDate(e.date);
  return e.type === "income" ? `Was due ${showDate(e.due)}. Not counted until you post it in Recurring.` : `Was due ${showDate(e.due)}. Post it if it's paid.`;
};

const Line = ({ label, value, strong }) => (
  <div className={`flex justify-between gap-4 py-1.5 text-sm ${strong ? "font-bold border-t border-[var(--border)] mt-1 pt-2.5" : ""}`}>
    <span>{label}</span><span>{value}</span>
  </div>
);

export default function Cashflow() {
  const page = useLoad("/cashflow/predict");
  const d = page.data;
  const m = d?.month_check;
  const status = STATUS[m?.status] || STATUS.unknown;
  const forecast = d?.forecast ?? [];
  const warning = d?.warnings?.[0];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-4xl font-bold">Cashflow</h1>
        <p className="text-[var(--ink-soft)] mt-1">An estimate of the next 30 days, worked out only from what you've recorded.</p>
      </div>
      <LoadStatus {...page} />
      <PaydayCard data={d} details />

      {m && (
        <div className={`card p-6 ${status.cls}`} data-testid="month-check">
          <div className="text-lg font-semibold">{status.title}</div>
          {m.status !== "unknown" ? (
            <p className="text-sm text-[var(--ink-soft)] mt-1">
              {m.left_over >= 0 ? <>About <b>{inr(m.left_over)}</b> should be left after bills and everyday spending.</>
                : <>You may be about <b>{inr(-m.left_over)}</b> short after bills and everyday spending.</>}
            </p>
          ) : (
            <Link to="/app/recurring" className="pill-btn btn-primary text-sm inline-block mt-3">Add income</Link>
          )}
          <div className="mt-4 max-w-md">
            <Line label="Expected income" value={m.expected_income == null ? "Not set" : inr(m.expected_income)} />
            {m.overdue_income > 0 && <Line label="Overdue income (not counted)" value={inr(m.overdue_income)} />}
            <Line label="Recurring bills" value={inr(m.bills)} />
            {m.debt_payments > 0 && <Line label="Minimum debt payments" value={inr(m.debt_payments)} />}
            <Line label={`Everyday spending (${inr(d.avg_daily_spend)} a day)`} value={inr(m.everyday)} />
            <Line label="Total going out" value={inr(m.total_outgo)} strong />
          </div>
        </div>
      )}

      {d && (
        <div className="card p-6" data-testid="cashflow-chart">
          <div className="text-lg font-semibold">Balance forecast</div>
          {forecast.length > 0 ? (
            <>
              <p className="text-sm text-[var(--ink-soft)] mb-2">
                From {inr(d.starting_balance)} today to about <b>{inr(forecast[forecast.length - 1].balance)}</b> on {showDate(forecast[forecast.length - 1].date)}.
              </p>
              {warning && <div className="text-sm mb-2 flex items-center gap-1 font-semibold" style={{ color: "#BE123C" }} data-testid="cashflow-warning"><ShieldAlert size={15} /> {moneyText(warning.message)}</div>}
              <div className="h-72">
                <ResponsiveContainer>
                  <AreaChart data={forecast}>
                    <defs>
                      <linearGradient id="g2" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="0%" stopColor="#F97316" stopOpacity={0.5} />
                        <stop offset="100%" stopColor="#F97316" stopOpacity={0} />
                      </linearGradient>
                    </defs>
                    <XAxis dataKey="date" tick={{ fontSize: 11 }} minTickGap={28} tickFormatter={(v) => showDate(v).replace(/ \d{4}$/, "")} />
                    <YAxis tick={{ fontSize: 11 }} width={48} tickFormatter={inrShort} />
                    <Tooltip formatter={(v) => [inr(v), "Balance"]} labelFormatter={showDate} />
                    <ReferenceLine y={0} stroke="#94A3B8" />
                    {warning && <ReferenceLine x={warning.date} stroke="#F43F5E" strokeDasharray="3 3" />}
                    <Area type="monotone" dataKey="balance" stroke="#F97316" strokeWidth={2.5} fill="url(#g2)" />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </>
          ) : (
            <div className="mt-2" data-testid="cashflow-no-balance">
              <p className="text-sm text-[var(--ink-soft)]">NugVio doesn't know your balance yet, so it can't draw a forecast.</p>
              <Link to="/app/networth" className="pill-btn btn-primary text-sm inline-block mt-3">Add bank balance</Link>
            </div>
          )}
        </div>
      )}

      {d && (
        <div className="card p-6" data-testid="cashflow-upcoming">
          <div className="text-lg font-semibold mb-2">Coming up</div>
          {(d.upcoming ?? []).map((e, i) => (
            <div key={i} className="flex items-center justify-between gap-3 py-2 border-b border-[var(--border)]">
              <div className="min-w-0">
                <div className="text-sm font-semibold truncate">{e.name}</div>
                <div className="text-xs text-[var(--ink-soft)]">{dueText(e)} · {e.category}</div>
              </div>
              <div className="font-bold whitespace-nowrap" style={{ color: e.type !== "income" ? "inherit" : e.status === "overdue" ? "var(--ink-soft)" : "var(--text-good)" }}>{e.type === "income" ? "+" : "−"}{inr(e.amount)}</div>
            </div>
          ))}
          {!(d.upcoming ?? []).length && <p className="text-sm text-[var(--ink-soft)]">No recurring bills or income in the next 30 days. <Link to="/app/recurring" className="font-semibold text-[var(--text-link)]">Add one</Link></p>}
        </div>
      )}

      {d?.notes?.length > 0 && (
        <div className="card p-5 text-sm text-[var(--ink-soft)]" data-testid="cashflow-notes">
          <div className="font-semibold text-[var(--ink)] mb-1">How this is worked out</div>
          <ul className="list-disc pl-5 space-y-1">
            {d.confidence === "low" && <li>There isn't much history yet, so treat this as a rough guide.</li>}
            {d.notes.map((n) => <li key={n}>{moneyText(n)}</li>)}
          </ul>
        </div>
      )}
    </div>
  );
}
