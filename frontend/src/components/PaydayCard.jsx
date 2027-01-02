import { Link } from "react-router-dom";
import { ArrowRight, CalendarClock } from "lucide-react";
import { inr, moneyText } from "@/lib/currency";
import { showDate } from "@/lib/dates";

const LOOK = {
  enough: ["nudge-green", "Yes, your money should last until payday"],
  bills_covered: ["nudge-blue", "Your bills are covered until payday"],
  tight: ["nudge-orange", "It should last, but it will be tight"],
  short: ["nudge-red", "Your money may not last until payday"],
  unknown: ["nudge-blue", "Will your money last until payday?"],
};
const NEEDS = {
  balance: ["how much money you have now", "Add your balance", "/app/networth"],
  payday: ["your income and its next date", "Add your income", "/app/recurring"],
};
const STALE_DAYS = 7;

const minus = (n) => (n > 0 ? `−${inr(n)}` : inr(0));

const Row = ({ label, value, strong }) => (
  <div className={`flex justify-between gap-4 py-1 text-sm ${strong ? "font-bold border-t border-[var(--border)] mt-1 pt-2" : ""}`}><span>{label}</span><span className="whitespace-nowrap">{value}</span></div>
);

/** The answer to "Will my money last until my next payday?". `data` is the reply of /cashflow/predict. */
export default function PaydayCard({ data, details = false }) {
  const p = data?.payday;
  if (!p) return null;
  const [cls, title] = LOOK[p.status] || LOOK.unknown;
  const left = p.left ?? p.after_bills;
  return (
    <section className={`card p-5 md:p-6 ${cls}`} data-testid="payday-card" aria-label="Money until payday">
      <div className="flex items-center gap-2 text-xs uppercase tracking-wider text-[var(--ink-soft)] font-semibold">
        <CalendarClock size={15} /> {p.payday ? `Until ${showDate(p.payday)} · ${p.days} day${p.days === 1 ? "" : "s"}` : "Until payday"}
      </div>
      <h2 className="text-xl md:text-2xl font-bold mt-1" data-testid="payday-title">{title}</h2>

      {p.needs.length > 0 ? (
        <>
          <p className="text-sm text-[var(--ink-soft)] mt-1">To work this out, NugVio needs {p.needs.map((n) => NEEDS[n][0]).join(" and ")}.</p>
          <div className="flex flex-wrap gap-2 mt-3">
            {p.needs.map((n, i) => <Link key={n} to={NEEDS[n][2]} className={`pill-btn text-sm ${i ? "btn-ghost" : "btn-primary"}`} data-testid={`payday-need-${n}`}>{NEEDS[n][1]}</Link>)}
          </div>
        </>
      ) : (
        <>
          <p className="text-sm mt-1" data-testid="payday-summary">
            {left < 0 ? <>You could be about <b>{inr(-left)}</b> short{p.runs_out ? <>, from around <b>{showDate(p.runs_out)}</b></> : null}.</>
              : p.left == null ? <>About <b>{inr(left)}</b> should be left after bills, before everyday spending. That's about <b>{inr(p.per_day)}</b> a day.</>
              : <>About <b>{inr(left)}</b> should be left if you keep spending around <b>{inr(p.daily_average)}</b> a day.{p.status === "tight" && <> Staying under <b>{inr(p.per_day)}</b> a day makes it last.</>}</>}
          </p>
          {details && (
            <div className="mt-3 max-w-md" data-testid="payday-details">
              <Row label="Money you have now" value={inr(p.balance)} />
              <Row label="Bills due before payday" value={minus(p.bills)} />
              {p.debt_payments > 0 && <Row label="Minimum debt payments" value={minus(p.debt_payments)} />}
              <Row label={p.everyday == null ? "Everyday spending" : `Everyday spending (${inr(p.daily_average)} a day)`} value={p.everyday == null ? "Not recorded yet" : minus(p.everyday)} />
              <Row label={`Left on ${showDate(p.payday)}`} value={inr(left)} strong />
            </div>
          )}
          {p.actions.length > 0 && (
            <ul className="mt-3 space-y-2" data-testid="payday-actions">
              {(details ? p.actions : p.actions.slice(0, 2)).map((a) => (
                <li key={a.text} className="flex flex-wrap items-center justify-between gap-2 text-sm">
                  <span className="flex-1 min-w-[180px]">{moneyText(a.text)}</span>
                  <Link to={a.route} className="font-semibold text-[var(--text-link)] whitespace-nowrap">{a.label} →</Link>
                </li>
              ))}
            </ul>
          )}
          {data.balance_age_days > STALE_DAYS && (
            <p className="text-sm mt-3" data-testid="payday-stale">Your balance was last updated {data.balance_age_days} days ago. <Link to="/app/networth" className="font-semibold text-[var(--text-link)]">Update it</Link> for a true answer.</p>
          )}
          {p.income_late && <p className="text-sm mt-2" data-testid="payday-late">{p.income_name} was due and isn't marked as received, so it isn't counted. <Link to="/app/recurring" className="font-semibold text-[var(--text-link)]">Mark it in Recurring</Link> once it arrives, and update your balance.</p>}
        </>
      )}
      <div className="flex flex-wrap items-center justify-between gap-2 mt-3">
        <p className="text-xs text-[var(--ink-soft)]">An estimate from what you've recorded. Nothing is assumed to be paid in before payday.</p>
        {!details && !p.needs.length && <Link to="/app/cashflow" className="text-sm font-semibold text-[var(--text-link)] inline-flex items-center gap-1" data-testid="payday-more">How this is worked out <ArrowRight size={14} /></Link>}
      </div>
    </section>
  );
}
