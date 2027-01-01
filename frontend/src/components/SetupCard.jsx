import { useState } from "react";
import { Link } from "react-router-dom";
import { CheckCircle2, Circle, X } from "lucide-react";
import { useLoad } from "@/lib/useLoad";

const HIDE_KEY = "nugvio_setup_hidden";
const STEPS = {
  balance: ["Add your bank balance", "So the forecast starts from your real money", "/app/networth"],
  income: ["Add your income", "Salary, allowance or freelance, as recurring income", "/app/recurring"],
  expense: ["Add your first expense", "Type it, or paste a bank message", "/app/expenses"],
  budget: ["Set one budget", "NugVio warns you before you overshoot", "/app/budgets"],
  goal: ["Create a goal", "See how much to save each month", "/app/goals"],
};

/** "Get set up" checklist for new users. Disappears when every step is done or it is dismissed. */
export default function SetupCard() {
  const [hidden, setHidden] = useState(() => localStorage.getItem(HIDE_KEY) === "1");
  const { data } = useLoad("/setup-status");
  if (hidden || !Array.isArray(data?.steps) || data.done >= data.total) return null;
  const hide = () => { localStorage.setItem(HIDE_KEY, "1"); setHidden(true); };
  return (
    <div className="card p-5" data-testid="setup-card">
      <div className="flex items-center justify-between gap-3">
        <div>
          <div className="text-lg font-semibold">Get set up</div>
          <div className="text-sm text-[var(--ink-soft)]">{data.done} of {data.total} done. Each step makes your numbers more accurate.</div>
        </div>
        <button type="button" onClick={hide} className="p-2 rounded-full hover:bg-slate-100" aria-label="Hide the set-up list" data-testid="setup-hide"><X size={16} /></button>
      </div>
      <ul className="grid md:grid-cols-2 gap-2 mt-3">
        {data.steps.filter((s) => STEPS[s.key]).map((s) => {
          const [title, why, to] = STEPS[s.key];
          return (
            <li key={s.key}>
              <Link to={to} className="flex items-start gap-2 p-2 rounded-xl hover:bg-slate-50" data-testid={`setup-${s.key}`}>
                {s.done ? <CheckCircle2 size={18} color="#16A34A" className="mt-0.5 shrink-0" aria-label="Done" />
                  : <Circle size={18} color="#94A3B8" className="mt-0.5 shrink-0" aria-label="To do" />}
                <span>
                  <span className={`block text-sm font-semibold ${s.done ? "line-through text-[var(--ink-soft)]" : ""}`}>{title}</span>
                  {!s.done && <span className="block text-xs text-[var(--ink-soft)]">{why}</span>}
                </span>
              </Link>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
