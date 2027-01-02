import { useState } from "react";
import { Plus, X } from "lucide-react";
import { toast } from "sonner";
import { sym } from "@/lib/currency";
import { daysFromToday } from "@/lib/dates";
import { postOnce } from "@/lib/postOnce";
import { attempt } from "@/lib/useLoad";

const KINDS = ["Rent", "Bills", "EMI", "Education", "Subscriptions", "Healthcare"];
const blank = () => ({ name: "", amount: "", next_due: daysFromToday(7), category: "Bills" });

const Field = ({ id, label, why, children }) => (
  <div>
    <label htmlFor={id} className="text-sm font-semibold">{label}</label>
    <p className="text-xs text-[var(--ink-soft)] mb-1" id={`${id}-why`}>{why}</p>
    {children}
  </div>
);

/** First visit: a few optional questions that answer "will my money last until payday?" straight away. */
export default function QuickStart({ onDone, onSkip }) {
  const [form, setForm] = useState({ balance: "", income: "", payday: "", emergency: "" });
  const [bills, setBills] = useState([blank()]);
  const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });
  const setBill = (i, patch) => setBills(bills.map((b, n) => (n === i ? { ...b, ...patch } : b)));

  const submit = async (e) => {
    e.preventDefault();
    const named = bills.filter((b) => b.name.trim() || b.amount);
    if (named.some((b) => !b.name.trim() || !(Number(b.amount) > 0) || !b.next_due)) { toast.error("Each bill needs a name, an amount and a date."); return; }
    if (!!form.income !== !!form.payday) { toast.error("Add both your income and the next date you get it."); return; }
    const body = {
      ...(form.balance !== "" && { balance: Number(form.balance) }),
      ...(form.income && { income: Number(form.income), payday: form.payday }),
      ...(form.emergency && { emergency_savings: Number(form.emergency) }),
      bills: named.map((b) => ({ ...b, name: b.name.trim(), amount: Number(b.amount) })),
    };
    if (Object.keys(body).length === 1 && !named.length) { toast.error("Fill in at least one box, or skip this for now."); return; }
    setBusy(true);
    const ok = await attempt(() => postOnce("/quick-start", body), "Couldn't save that. Please try again: nothing will be added twice.");
    setBusy(false);
    if (ok) onDone(ok);
  };

  return (
    <form onSubmit={submit} className="card p-5 md:p-6 space-y-4" data-testid="quick-start">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold">Will your money last until payday?</h2>
          <p className="text-sm text-[var(--ink-soft)]">Answer what you can. Every box is optional, and you can change everything later.</p>
        </div>
        <button type="button" onClick={onSkip} className="pill-btn btn-ghost text-sm whitespace-nowrap" data-testid="qs-skip">Skip for now</button>
      </div>
      <div className="grid sm:grid-cols-2 gap-4">
        <Field id="qs-balance" label="Money you have now" why="Bank and cash together. The forecast starts here.">
          <input id="qs-balance" data-testid="qs-balance" aria-describedby="qs-balance-why" className="input" type="number" min="0" step="0.01" inputMode="decimal" placeholder={sym()} value={form.balance} onChange={set("balance")} />
        </Field>
        <Field id="qs-emergency" label="Emergency savings, if any" why="Kept apart from spending money. Don't count it in the box before.">
          <input id="qs-emergency" data-testid="qs-emergency" aria-describedby="qs-emergency-why" className="input" type="number" min="0.01" step="0.01" inputMode="decimal" placeholder={sym()} value={form.emergency} onChange={set("emergency")} />
        </Field>
        <Field id="qs-income" label="Monthly income" why="Salary, stipend or allowance, as it reaches you.">
          <input id="qs-income" data-testid="qs-income" aria-describedby="qs-income-why" className="input" type="number" min="0.01" step="0.01" inputMode="decimal" placeholder={sym()} value={form.income} onChange={set("income")} />
        </Field>
        <Field id="qs-payday" label="Next payday" why="So we know how long your money has to last.">
          <input id="qs-payday" data-testid="qs-payday" aria-describedby="qs-payday-why" className="input" type="date" min={daysFromToday(1)} max={daysFromToday(366)} value={form.payday} onChange={set("payday")} />
        </Field>
      </div>
      <fieldset>
        <legend className="text-sm font-semibold">Bills that come every month</legend>
        <p className="text-xs text-[var(--ink-soft)] mb-2">Rent, phone, EMIs, fees. They are set aside before anything else.</p>
        <div className="space-y-2">
          {bills.map((b, i) => (
            <div key={i} className="grid grid-cols-2 sm:grid-cols-12 gap-2" data-testid={`qs-bill-${i}`}>
              <input aria-label={`Bill ${i + 1} name`} maxLength={200} className="input col-span-2 sm:col-span-4" placeholder="Rent" value={b.name} onChange={(e) => setBill(i, { name: e.target.value })} />
              <input aria-label={`Bill ${i + 1} amount`} className="input sm:col-span-2" type="number" min="0.01" step="0.01" inputMode="decimal" placeholder={sym()} value={b.amount} onChange={(e) => setBill(i, { amount: e.target.value })} />
              <select aria-label={`Bill ${i + 1} type`} className="input sm:col-span-3" value={b.category} onChange={(e) => setBill(i, { category: e.target.value })}>{KINDS.map((k) => <option key={k}>{k}</option>)}</select>
              <div className="col-span-2 sm:col-span-3 flex gap-1">
                <input aria-label={`Bill ${i + 1} next date`} className="input" type="date" value={b.next_due} onChange={(e) => setBill(i, { next_due: e.target.value })} />
                {bills.length > 1 && <button type="button" aria-label={`Remove bill ${i + 1}`} onClick={() => setBills(bills.filter((_, n) => n !== i))} className="p-2"><X size={16} /></button>}
              </div>
            </div>
          ))}
        </div>
        {bills.length < 10 && <button type="button" onClick={() => setBills([...bills, blank()])} className="text-sm font-semibold text-[var(--text-link)] mt-2 inline-flex items-center gap-1" data-testid="qs-add-bill"><Plus size={14} /> Another bill</button>}
      </fieldset>
      <button disabled={busy} className="pill-btn btn-primary" data-testid="qs-submit">{busy ? "Working it out…" : "Show me"}</button>
    </form>
  );
}
