import { useCallback, useEffect, useState, useRef } from "react";
import { api, apiErrorMessage } from "@/lib/api";
import { toast } from "sonner";
import { Plus, Trash2, Sparkles, Pencil, Search, X } from "lucide-react";
import { inr, sym } from "@/lib/currency";
import { categoryColor, EXPENSE_CATEGORIES, INCOME_SOURCES } from "@/lib/categories";
import { dayOf, isoDay, showDate } from "@/lib/dates";
import { postOnce } from "@/lib/postOnce";
import { confirmDelete } from "@/lib/useLoad";
import ImportMessages from "@/components/ImportMessages";

// "Zomato biryani 340" -> ["Zomato biryani", "340"]: lets people type the amount at the end.
export const splitAmount = (s) => {
  const m = /^(.*\S)\s+(?:₹|rs\.?\s?)?(\d[\d,]*(?:\.\d{1,2})?)$/i.exec(s.trim());
  return m ? [m[1], m[2].replace(/,/g, "")] : [s.trim(), ""];
};

const PAGE = 200; // how many transactions the server sends at a time

export default function Expenses() {
  const [rows, setRows] = useState([]);
  const [desc, setDesc] = useState("");
  const [amt, setAmt] = useState("");
  const [cat, setCat] = useState("");
  const [type, setType] = useState("expense");
  const [date, setDate] = useState(isoDay());
  const [busy, setBusy] = useState(false);
  const [aiHint, setAiHint] = useState(null);
  const [editing, setEditing] = useState(null);

  const [q, setQ] = useState("");
  const [fType, setFType] = useState("all");
  const [fCat, setFCat] = useState("");
  const [fFrom, setFFrom] = useState("");
  const [fTo, setFTo] = useState("");
  const debounce = useRef(null);
  const hintTimer = useRef(null);
  const latest = useRef(0);

  const [loaded, setLoaded] = useState(false);
  const [more, setMore] = useState(false); // true: older transactions exist beyond the ones shown
  const query = useRef("");

  // Stable fetcher (uses only state setters), so the mount effect runs exactly once.
  const fetchRows = useCallback(async (q, skip = 0) => {
    const call = ++latest.current; // while typing in search, an older reply must not replace a newer one
    query.current = q;
    try {
      const { data } = await api.get(`/expenses?${q}${skip ? `${q ? "&" : ""}skip=${skip}` : ""}`);
      if (call !== latest.current) return;
      setRows((old) => (skip ? [...old, ...data.filter((r) => !old.some((o) => o.id === r.id))] : data));
      setMore(data.length === PAGE);
      setLoaded(true);
    } catch (e) {
      toast.error(apiErrorMessage(e, "Couldn't load your transactions. Please try again."));
    }
  }, []);

  const load = (params = {}) => {
    const p = new URLSearchParams();
    if (params.q ?? q) p.set("q", params.q ?? q);
    const t = params.fType ?? fType;
    if (t !== "all") p.set("type", t);
    if (params.fCat ?? fCat) p.set("category", params.fCat ?? fCat);
    if (params.fFrom ?? fFrom) p.set("date_from", params.fFrom ?? fFrom);
    if (params.fTo ?? fTo) p.set("date_to", params.fTo ?? fTo);
    return fetchRows(p.toString());
  };
  // Initial filters are all empty, so the first request is unchanged: GET /expenses?
  useEffect(() => { fetchRows(""); }, [fetchRows]);

  const onSearch = (v) => {
    setQ(v);
    clearTimeout(debounce.current);
    debounce.current = setTimeout(() => load({ q: v }), 350);
  };
  const setFilter = (patch) => {
    if (patch.fType !== undefined) setFType(patch.fType);
    if (patch.fCat !== undefined) setFCat(patch.fCat);
    if (patch.fFrom !== undefined) setFFrom(patch.fFrom);
    if (patch.fTo !== undefined) setFTo(patch.fTo);
    load(patch);
  };
  const clearFilters = () => {
    setQ(""); setFType("all"); setFCat(""); setFFrom(""); setFTo("");
    load({ q: "", fType: "all", fCat: "", fFrom: "", fTo: "" });
  };

  const suggest = (v) => {
    setDesc(v);
    setAiHint(null);
    clearTimeout(hintTimer.current);
    if (type !== "expense" || v.trim().length <= 3) return;
    // Wait for a pause in typing instead of asking the server on every key.
    hintTimer.current = setTimeout(async () => {
      try { setAiHint((await api.post("/expenses/categorize", { description: v })).data.category); } catch {}
    }, 400);
  };
  const pickType = (t) => { if (t !== type) { setType(t); setCat(t === "income" ? "Income" : ""); setAiHint(null); } };

  const startEdit = (r) => {
    setEditing({ ...r, type: r.type === "income" ? "income" : "expense" }); // old entries have no type
    setDesc(r.description);
    setAmt(String(r.amount));
    setCat(r.category);
    setDate(dayOf(r.date));
    setType(r.type === "income" ? "income" : "expense");
    window.scrollTo({ top: 0, behavior: "smooth" });
  };
  const cancelEdit = () => { setEditing(null); setDesc(""); setAmt(""); setCat(""); setType("expense"); setDate(isoDay()); setAiHint(null); };

  const submit = async (e) => {
    e.preventDefault();
    const [name, typedAmount] = amt ? [desc.trim(), amt] : splitAmount(desc);
    if (!name || !typedAmount) { toast.error("Add what it was for and the amount."); return; }
    const category = cat || undefined; // undefined: the server picks one
    setBusy(true);
    try {
      if (editing) {
        await api.patch(`/expenses/${editing.id}`, {
          description: name, amount: parseFloat(typedAmount), type, category,
          ...(date && date !== dayOf(editing.date) ? { date } : {}), // unchanged dates keep their time
        });
        toast.success("Transaction updated");
        cancelEdit();
      } else {
        // Today is left out so the server records the time too, keeping the newest entry on top.
        await postOnce("/expenses", { description: name, amount: parseFloat(typedAmount), category, type, ...(date && date !== isoDay() ? { date } : {}) });
        setDesc(""); setAmt(""); setCat(type === "income" ? "Income" : ""); setDate(isoDay()); setAiHint(null);
        toast.success(type === "income" ? "Income added" : "Expense added");
      }
      load();
    } catch (err) { toast.error(apiErrorMessage(err, "Couldn't save the transaction. Please try again.")); }
    finally { setBusy(false); }
  };

  const del = async (r) => {
    if (!confirmDelete(`"${r.description}"`)) return;
    try {
      await api.delete(`/expenses/${r.id}`);
      if (editing?.id === r.id) cancelEdit();
      load();
    } catch (e) {
      toast.error(apiErrorMessage(e, "Couldn't delete the transaction. Please try again."));
    }
  };

  const hasFilters = q || fType !== "all" || fCat || fFrom || fTo;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-4xl font-bold">Transactions</h1>
        <p className="text-[var(--ink-soft)] mt-1">Type it like you'd say it. NugVio picks the category.</p>
      </div>

      <form onSubmit={submit} className="card p-4 md:p-6" data-testid="expense-form">
        <div className="flex items-center justify-between gap-2 mb-3">
          <div className="flex items-center gap-2 text-sm text-[var(--ink-soft)]">
            <Sparkles size={14} color="#F97316"/>
            <span className="hidden sm:inline">{editing ? "Editing transaction" : 'Smart add — try "Zomato biryani 340"'}</span>
            <span className="sm:hidden">{editing ? "Editing" : "Smart add"}</span>
          </div>
          <div className="flex gap-1">
            <button type="button" data-testid="type-expense" aria-pressed={type==="expense"} onClick={()=>pickType("expense")} className={`pill-btn text-xs px-3 py-1.5 ${type==="expense" ? "btn-primary" : "btn-ghost"}`}>Expense</button>
            <button type="button" data-testid="type-income" aria-pressed={type==="income"} onClick={()=>pickType("income")} className={`pill-btn text-xs px-3 py-1.5 ${type==="income" ? "btn-primary" : "btn-ghost"}`}>Income</button>
          </div>
        </div>
        <div className="grid grid-cols-2 md:grid-cols-12 gap-3">
          <input data-testid="expense-desc" aria-label="Description" maxLength={200} className="input col-span-2 md:col-span-4" placeholder={type==="income" ? "Salary, freelance payment…" : "What did you spend on?"} value={desc} onChange={e=>suggest(e.target.value)} />
          <input data-testid="expense-amount" aria-label="Amount" className="input md:col-span-2" type="number" min="0.01" step="0.01" placeholder={`${sym()} amount`} value={amt} onChange={e=>setAmt(e.target.value)} />
          <select data-testid="expense-category" aria-label={type === "income" ? "Income source" : "Category"} className="input md:col-span-2" value={cat} onChange={e=>setCat(e.target.value)}>
            {type === "expense" && editing?.type !== "expense" && <option value="">{aiHint ? `Auto: ${aiHint}` : "Auto category"}</option>}
            {(type === "income" ? INCOME_SOURCES : EXPENSE_CATEGORIES).map(c => <option key={c} value={c}>{c}</option>)}
            {cat && ![...EXPENSE_CATEGORIES, ...INCOME_SOURCES].includes(cat) && <option value={cat}>{cat}</option>}
          </select>
          <input data-testid="expense-date" aria-label="Date" className="input col-span-2 md:col-span-2" type="date" max={isoDay()} value={date} onChange={e=>setDate(e.target.value)} />
          <button data-testid="expense-submit" disabled={busy} className="pill-btn btn-primary col-span-2 md:col-span-2 flex items-center justify-center gap-2">
            {editing ? <><Pencil size={15}/> Update</> : <><Plus size={16}/> Add</>}
          </button>
        </div>
        {editing && (
          <button type="button" data-testid="cancel-edit" onClick={cancelEdit} className="text-xs font-semibold text-[var(--ink-soft)] mt-2 hover:underline">Cancel editing</button>
        )}
      </form>

      <ImportMessages onSaved={load} />

      <div className="card p-4" data-testid="filters-bar">
        <div className="flex flex-col md:flex-row gap-2 md:items-center">
          <div className="relative flex-1">
            <Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-[var(--ink-soft)]" />
            <input aria-label="Search transactions" data-testid="tx-search" className="input !pl-9" placeholder="Search transactions…" value={q} onChange={e=>onSearch(e.target.value)} />
          </div>
          <div className="flex gap-1">
            {["all","expense","income"].map(t => (
              <button key={t} data-testid={`filter-${t}`} onClick={()=>setFilter({ fType: t })} className={`pill-btn text-xs px-3 py-1.5 capitalize ${fType===t ? "btn-primary" : "btn-ghost"}`}>{t}</button>
            ))}
          </div>
        </div>
        <div className="flex flex-wrap gap-2 mt-2 items-center">
          <select aria-label="Filter by category" data-testid="filter-category" className="input !w-auto text-sm py-2 min-w-[130px]" value={fCat} onChange={e=>setFilter({ fCat: e.target.value })}>
            <option value="">All categories</option>
            {[...EXPENSE_CATEGORIES, ...INCOME_SOURCES].map(c => <option key={c} value={c}>{c}</option>)}
          </select>
          <input aria-label="From date" data-testid="filter-from" className="input !w-auto text-sm py-2" type="date" value={fFrom} onChange={e=>setFilter({ fFrom: e.target.value })} />
          <span className="text-xs text-[var(--ink-soft)]">to</span>
          <input aria-label="To date" data-testid="filter-to" className="input !w-auto text-sm py-2" type="date" value={fTo} onChange={e=>setFilter({ fTo: e.target.value })} />
          {hasFilters && (
            <button data-testid="filter-clear" onClick={clearFilters} className="chip hover:opacity-70"><X size={12}/> Clear</button>
          )}
        </div>
      </div>

      <div className="card p-0 overflow-hidden" data-testid="expense-list">
        {rows.map((r, i) => {
          const isIncome = r.type === "income";
          return (
            <div key={r.id} className="flex items-center gap-3 p-4 border-b border-[var(--border)] hover:bg-slate-50 animate-slide" style={{animationDelay:`${Math.min(i,15)*20}ms`}}>
              <div className="flex-1 min-w-0">
                <div className="font-semibold truncate">{r.description}</div>
                <div className="text-xs text-[var(--ink-soft)] flex items-center gap-2 mt-0.5">
                  {showDate(r.date)}
                  <span className="chip"><span className="tag-dot" style={{background: categoryColor(r.category)}}/>{r.category}</span>
                </div>
              </div>
              <div className="font-bold whitespace-nowrap" style={{ color: isIncome ? "var(--text-good)" : "inherit" }}>
                {isIncome ? "+" : ""}{inr(r.amount)}
              </div>
              <div className="flex">
                <button data-testid={`edit-exp-${r.id}`} onClick={()=>startEdit(r)} aria-label={`Edit ${r.description}`} className="p-2 rounded-full hover:bg-slate-100"><Pencil size={15} color="#2563EB"/></button>
                <button data-testid={`del-exp-${r.id}`} onClick={()=>del(r)} aria-label={`Delete ${r.description}`} className="p-2 rounded-full hover:bg-slate-100"><Trash2 size={15} color="#F43F5E"/></button>
              </div>
            </div>
          );
        })}
        {more && <button type="button" data-testid="expenses-more" onClick={() => fetchRows(query.current, rows.length)} className="w-full p-4 text-sm font-semibold text-[var(--text-link)]">Show older transactions</button>}
        {loaded && rows.length===0 && <div className="p-6 text-[var(--ink-soft)]">{hasFilters ? "No transactions match your filters." : "No transactions yet."}</div>}
      </div>
    </div>
  );
}
