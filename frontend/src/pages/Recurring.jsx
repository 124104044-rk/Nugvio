import { useState } from "react";
import { api } from "@/lib/api";
import { inr, sym } from "@/lib/currency";
import { categoryColor, EXPENSE_CATEGORIES, INCOME_SOURCES } from "@/lib/categories";
import { daysFromToday, showDate } from "@/lib/dates";
import { postOnce } from "@/lib/postOnce";
import { attempt, confirmDelete, useLoad } from "@/lib/useLoad";
import LoadStatus from "@/components/LoadStatus";
import { toast } from "sonner";
import { Plus, Trash2, Play, Pause, Zap, CalendarDays } from "lucide-react";

const OFTEN = { daily: "Daily", weekly: "Weekly", monthly: "Monthly", quarterly: "Every 3 months", half_yearly: "Every 6 months", yearly: "Yearly" };
const EMPTY = { items: [], monthly_committed: 0 };

export default function Recurring() {
  const page = useLoad("/recurring");
  const data = page.data || EMPTY;
  const load = page.reload;
  const debts = useLoad("/debts").data || [];
  const [type, setType] = useState("expense");
  const [name, setName] = useState("");
  const [amt, setAmt] = useState("");
  const [cat, setCat] = useState("Bills");
  const [freq, setFreq] = useState("monthly");
  const [nd, setNd] = useState(daysFromToday(1));
  const [busy, setBusy] = useState(false); // true while posting, so a double-tap can't post twice

  const pickType = (t) => { setType(t); setCat(t === "income" ? "Salary" : "Bills"); };
  const add = async (e) => {
    e.preventDefault();
    if (!name.trim() || !amt || !nd) { toast.error("Add a name, an amount and the next date."); return; }
    setBusy(true);
    const ok = await attempt(() => postOnce("/recurring", { name, amount: parseFloat(amt), category: cat, frequency: freq, next_due: nd, type }),
      "Couldn't save this. Please try again.");
    setBusy(false);
    if (!ok) return;
    setName(""); setAmt("");
    toast.success(type === "income" ? "Recurring income added" : "Recurring payment added");
    load();
  };
  const toggle = async (r) => { if (await attempt(() => api.patch(`/recurring/${r.id}`, { active: !r.active }), "Couldn't update this.")) load(); };
  const del = async (r) => {
    if (confirmDelete(`"${r.name}"`) && await attempt(() => api.delete(`/recurring/${r.id}`), "Couldn't delete this.")) load();
  };
  const linkDebt = async (r, debt_id) => { if (await attempt(() => api.patch(`/recurring/${r.id}`, { debt_id }), "Couldn't save the debt for this EMI.")) load(); };
  const post = async (r) => {
    setBusy(true);
    // Sending the date makes a repeat of this tap harmless, e.g. after a lost connection.
    const d = await attempt(() => api.post(`/recurring/${r.id}/post`, { due: r.next_due }), "Couldn't add this to your transactions.");
    if (d?.already_posted) toast.info(`This was already in your transactions. Next: ${showDate(d.next_due)}`);
    else if (d) toast.success(`Added ${inr(d.expense.amount)} to transactions. Next: ${showDate(d.next_due)}`);
    await load();
    setBusy(false);
  };
  const runAll = async () => {
    setBusy(true);
    const d = await attempt(() => api.post("/recurring/run-due"), "Couldn't post what's due.");
    if (d?.posted) toast.success(`${d.posted} transaction${d.posted === 1 ? "" : "s"} added`);
    else if (d) toast.info("Nothing due right now");
    await load();
    setBusy(false);
  };

  const dueCount = data.items.filter(i => i.is_due).length;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-4xl font-bold">Recurring</h1>
          <p className="text-[var(--ink-soft)] mt-1">Rent, EMIs, fees, subscriptions and the income you expect.</p>
        </div>
        <button data-testid="recurring-run-all" onClick={runAll} disabled={busy} className="pill-btn btn-primary inline-flex items-center gap-2"><Zap size={16}/> Post due now {dueCount ? `(${dueCount})` : ""}</button>
      </div>

      <LoadStatus {...page} />
      <div className="grid md:grid-cols-3 gap-4">
        <div className="card p-5" data-testid="recurring-stat-total">
          <div className="text-xs text-[var(--ink-soft)]">Total active</div>
          <div className="text-3xl font-bold">{data.items.filter(i=>i.active).length}</div>
        </div>
        <div className="card p-5" data-testid="recurring-stat-monthly">
          <div className="text-xs text-[var(--ink-soft)]">Going out per month, on average</div>
          <div className="text-3xl font-bold" style={{color:'var(--text-bad)'}}>{inr(data.monthly_committed)}</div>
        </div>
        <div className={`card p-5 ${dueCount ? 'nudge-orange' : 'nudge-green'}`} data-testid="recurring-stat-due">
          <div className="text-xs text-[var(--ink-soft)]">Due today or overdue</div>
          <div className="text-3xl font-bold">{dueCount}</div>
        </div>
      </div>

      <form onSubmit={add} className="card p-6 grid md:grid-cols-12 gap-3" data-testid="recurring-form">
        <div className="md:col-span-12 flex gap-1">
          <button type="button" aria-pressed={type === "expense"} data-testid="rec-type-expense" onClick={() => pickType("expense")} className={`pill-btn text-xs px-3 py-1.5 ${type === "expense" ? "btn-primary" : "btn-ghost"}`}>Money out</button>
          <button type="button" aria-pressed={type === "income"} data-testid="rec-type-income" onClick={() => pickType("income")} className={`pill-btn text-xs px-3 py-1.5 ${type === "income" ? "btn-primary" : "btn-ghost"}`}>Money in</button>
        </div>
        <input data-testid="rec-name" className="input md:col-span-3" aria-label="Name" maxLength={200} placeholder={type === "income" ? "Salary, allowance…" : "Rent, EMI, college fee…"} value={name} onChange={e=>setName(e.target.value)} />
        <input data-testid="rec-amount" className="input md:col-span-2" aria-label="Amount" type="number" min="0.01" step="0.01" placeholder={`${sym()} amount`} value={amt} onChange={e=>setAmt(e.target.value)} />
        <select data-testid="rec-category" className="input md:col-span-2" value={cat} onChange={e=>setCat(e.target.value)} aria-label="Category">{(type === "income" ? INCOME_SOURCES : EXPENSE_CATEGORIES).map(c=><option key={c}>{c}</option>)}</select>
        <select aria-label="How often" data-testid="rec-frequency" className="input md:col-span-2" value={freq} onChange={e=>setFreq(e.target.value)}>
          {Object.entries(OFTEN).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        <input aria-label="Next date" data-testid="rec-next-due" className="input md:col-span-2" type="date" value={nd} onChange={e=>setNd(e.target.value)} />
        <button disabled={busy} aria-label="Add recurring item" data-testid="rec-submit" className="pill-btn btn-primary md:col-span-1 flex items-center justify-center gap-2"><Plus size={16}/></button>
      </form>

      <div className="card p-0 overflow-x-auto" data-testid="recurring-list">
        <div className="min-w-[720px]">
        <div className="grid grid-cols-12 gap-2 p-4 text-xs uppercase tracking-wider text-[var(--ink-soft)] font-semibold border-b border-[var(--border)]">
          <div className="col-span-3">Name</div>
          <div className="col-span-2">Category</div>
          <div className="col-span-2">Frequency</div>
          <div className="col-span-2">Next due</div>
          <div className="col-span-1 text-right">Amount</div>
          <div className="col-span-2 text-right">Actions</div>
        </div>
        {data.items.map((r, i) => (
          <div key={r.id} className={`grid grid-cols-12 gap-2 p-4 items-center border-b border-[var(--border)] ${r.is_due ? 'bg-orange-50' : ''} ${!r.active ? 'opacity-60' : ''} animate-slide`} style={{animationDelay:`${i*20}ms`}}>
            <div className="col-span-3">
              <div className="font-semibold">{r.name}</div>
              {r.is_due && <div className="text-xs font-semibold" style={{color:'var(--text-warn)'}}>Due now</div>}
            </div>
            <div className="col-span-2">
              <span className="chip"><span className="tag-dot" style={{background: categoryColor(r.category)}}/>{r.category}</span>
              {r.category === "EMI" && r.type !== "income" && debts.length > 0 && (
                <select data-testid={`rec-debt-${r.id}`} aria-label={`Debt that ${r.name} pays`} className="input mt-1 text-xs py-1" value={debts.some((d) => d.id === r.debt_id) ? r.debt_id : ""} onChange={(e) => linkDebt(r, e.target.value)}>
                  <option value="">Match by name</option>
                  {debts.map((d) => <option key={d.id} value={d.id}>Pays {d.name}</option>)}
                </select>
              )}
            </div>
            <div className="col-span-2 text-sm flex items-center gap-1"><CalendarDays size={14}/> {OFTEN[r.frequency] || r.frequency}</div>
            <div className="col-span-2 text-sm">{showDate(r.next_due)}</div>
            <div className="col-span-1 text-right font-bold" style={{color: r.type === "income" ? "var(--text-good)" : "inherit"}}>{r.type === "income" ? "+" : ""}{inr(r.amount)}</div>
            <div className="col-span-2 flex justify-end gap-1">
              <button data-testid={`rec-post-${r.id}`} onClick={()=>post(r)} disabled={!r.active || busy} className="p-2 rounded-full hover:bg-slate-100" title="Add to transactions now" aria-label={`Add ${r.name} to transactions now`}><Play size={16} color="#2563EB"/></button>
              <button data-testid={`rec-toggle-${r.id}`} onClick={()=>toggle(r)} className="p-2 rounded-full hover:bg-slate-100" title={r.active?"Pause":"Resume"} aria-label={`${r.active ? "Pause" : "Resume"} ${r.name}`}>
                {r.active ? <Pause size={16}/> : <Play size={16} color="#16A34A"/>}
              </button>
              <button data-testid={`rec-del-${r.id}`} onClick={()=>del(r)} aria-label={`Delete ${r.name}`} className="p-2 rounded-full hover:bg-slate-100"><Trash2 size={16} color="#F43F5E"/></button>
            </div>
          </div>
        ))}
        {page.data && data.items.length===0 && <div className="p-6 text-[var(--ink-soft)]">No recurring transactions yet.</div>}
        </div>
      </div>
    </div>
  );
}
