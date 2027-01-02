import { useEffect, useState } from "react";
import { api, apiErrorMessage } from "@/lib/api";
import { inr, moneyText, sym } from "@/lib/currency";
import { EXPENSE_CATEGORIES as CATEGORIES } from "@/lib/categories";
import { confirmDelete } from "@/lib/useLoad";
import { toast } from "sonner";
import { Plus, Trash2, AlertTriangle } from "lucide-react";

export default function Budgets() {
  const [rows, setRows] = useState([]);
  const [alerts, setAlerts] = useState([]);
  const [cat, setCat] = useState("Food");
  const [limit, setLimit] = useState("");
  const [ideas, setIdeas] = useState([]);

  const [loaded, setLoaded] = useState(false);

  const load = async () => {
    try {
      const [b, a] = await Promise.all([api.get("/budgets"), api.get("/budget-alerts")]);
      setRows(b.data);
      setAlerts(a.data.alerts || []);
      setLoaded(true);
      api.get("/budgets/suggestions").then((r) => setIdeas(Array.isArray(r?.data) ? r.data : []), () => {}); // extra: the page works without it
    } catch (e) {
      toast.error(apiErrorMessage(e, "Couldn't load your budgets. Please try again."));
    }
  };
  useEffect(() => { load(); }, []);

  const add = async (e) => {
    e.preventDefault();
    if (!limit) return;
    try {
      await api.post("/budgets", { category: cat, monthly_limit: parseFloat(limit) });
      setLimit("");
      toast.success("Budget saved");
      load();
    } catch (err) {
      toast.error(apiErrorMessage(err, "Couldn't save the budget. Please try again."));
    }
  };

  const del = async (c) => {
    if (!confirmDelete(`the ${c} budget`)) return;
    try { await api.delete(`/budgets/${encodeURIComponent(c)}`); load(); }
    catch (e) { toast.error(apiErrorMessage(e, "Couldn't delete the budget. Please try again.")); }
  };

  const barColor = (pct) => pct >= 100 ? '#F43F5E' : pct >= 80 ? '#F97316' : '#2563EB';

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-4xl font-bold">Budgets</h1>
        <p className="text-[var(--ink-soft)] mt-1">Set a ceiling per category. NugVio will nudge you before you overshoot.</p>
      </div>

      {alerts.length > 0 && (
        <div className="card p-5 nudge-orange" data-testid="budget-alerts-inline">
          <div className="flex items-center gap-2 mb-3">
            <AlertTriangle size={18} color="#F97316"/>
            <div className="font-semibold">{alerts.length} budget alert{alerts.length>1?'s':''} this month</div>
          </div>
          <div className="grid md:grid-cols-3 gap-3">
            {alerts.map(a => (
              <div key={a.id} className="p-3 rounded-xl bg-white border border-[var(--border)]" data-testid={`inline-alert-${a.category}`}>
                <div className="flex items-center justify-between">
                  <div className="font-semibold text-sm">{a.category}</div>
                  <div className="text-xs font-bold" style={{color: a.level==='exceeded'?'var(--text-bad)':'var(--text-warn)'}}>{Math.round(a.pct)}%</div>
                </div>
                <div className="text-xs text-[var(--ink-soft)] mt-1">{moneyText(a.message)}</div>
              </div>
            ))}
          </div>
        </div>
      )}

      <form onSubmit={add} className="card p-6 grid md:grid-cols-12 gap-3" data-testid="budget-form">
        <select aria-label="Category" data-testid="budget-category" className="input md:col-span-5" value={cat} onChange={e=>setCat(e.target.value)}>
          {CATEGORIES.map(c=><option key={c}>{c}</option>)}
        </select>
        <input data-testid="budget-limit" className="input md:col-span-5" aria-label="Monthly limit" type="number" min="1" step="0.01" placeholder={`Monthly limit ${sym()}`} value={limit} onChange={e=>setLimit(e.target.value)} />
        <button data-testid="budget-submit" className="pill-btn btn-primary md:col-span-2 flex items-center justify-center gap-2"><Plus size={16}/> Save</button>
      </form>

      {ideas.length > 0 && (
        <div className="card p-5" data-testid="budget-ideas">
          <div className="font-semibold">Starting points from your own spending</div>
          <p className="text-sm text-[var(--ink-soft)] mb-3">Your monthly average, rounded up. Pick one, then lower it if you want to spend less.</p>
          <div className="flex flex-wrap gap-2">
            {ideas.map((s) => <button key={s.category} type="button" data-testid={`budget-idea-${s.category}`} onClick={() => { setCat(s.category); setLimit(String(s.monthly_limit)); }} className="pill-btn btn-ghost text-sm">{s.category} {inr(s.monthly_limit)}</button>)}
          </div>
        </div>
      )}

      <div className="grid md:grid-cols-2 gap-4">
        {rows.map((b, i) => {
          const pct = Math.min(100, (b.spent / b.monthly_limit) * 100);
          return (
            <div key={b.category} className="card p-5 animate-slide" style={{animationDelay:`${i*40}ms`}} data-testid={`budget-card-${b.category}`}>
              <div className="flex items-center justify-between">
                <div>
                  <div className="font-semibold text-lg">{b.category}</div>
                  <div className="text-xs text-[var(--ink-soft)]">{inr(b.spent)} of {inr(b.monthly_limit)}</div>
                </div>
                <button onClick={()=>del(b.category)} aria-label={`Delete ${b.category} budget`} className="p-2 rounded-full hover:bg-slate-100"><Trash2 size={16} color="#F43F5E"/></button>
              </div>
              <div className="h-2 mt-3 rounded-full bg-slate-100">
                <div className="h-2 rounded-full" style={{width:`${pct}%`, background: barColor(pct)}}/>
              </div>
              <div className="text-xs mt-2" style={{color: pct >= 100 ? "var(--text-bad)" : pct >= 80 ? "var(--text-warn)" : "var(--text-link)"}}>
                {pct >= 100 ? "Limit reached" : pct >= 80 ? "Almost at the limit" : "On track"}
              </div>
            </div>
          );
        })}
        {loaded && rows.length===0 && <div className="card p-6 text-[var(--ink-soft)]">No budgets yet. Add one above.</div>}
      </div>
    </div>
  );
}
