import { useCallback, useEffect, useState } from "react";
import { api, apiErrorMessage } from "@/lib/api";
import { inr, sym } from "@/lib/currency";
import { postOnce } from "@/lib/postOnce";
import { confirmDelete } from "@/lib/useLoad";
import { toast } from "sonner";
import { Pencil, Plus, Trash2, Zap, PartyPopper } from "lucide-react";
import { LineChart, Line, XAxis, YAxis, ResponsiveContainer, Tooltip } from "recharts";


export default function Debts() {
  const [rows, setRows] = useState([]);
  const [name, setName] = useState("");
  const [bal, setBal] = useState("");
  const [apr, setApr] = useState("");
  const [minp, setMinp] = useState("");
  const [method, setMethod] = useState("avalanche");
  const [extra, setExtra] = useState(0);
  const [strategy, setStrategy] = useState(null);
  const [payAmt, setPayAmt] = useState({});
  const [impact, setImpact] = useState(null);
  const [edit, setEdit] = useState(null); // the debt being changed
  const [busy, setBusy] = useState(false); // true while saving, so a double tap does nothing

  const [loaded, setLoaded] = useState(false);
  const loadRows = async () => {
    try { setRows((await api.get("/debts")).data); setLoaded(true); }
    catch (e) { toast.error(apiErrorMessage(e, "Couldn't load your debts. Please try again.")); }
  };
  const loadStrategy = useCallback(async () => {
    try {
      const { data } = await api.get(`/debts/strategy?method=${method}&extra_payment=${extra}`);
      setStrategy(data);
    } catch {
      // The payoff plan is secondary; the debt list and its error toast still work.
    }
  }, [method, extra]);
  useEffect(() => { loadRows(); }, []);
  // Same triggers as before: method, extra (via loadStrategy) and rows.length.
  useEffect(() => { loadStrategy(); }, [loadStrategy, rows.length]);

  const add = async (e) => {
    e.preventDefault();
    if (!name || !bal || apr === "" || minp === "") { toast.error("Fill in all four boxes. Use 0 if there is no interest."); return; }
    setBusy(true);
    try {
      await postOnce("/debts", { name, balance: parseFloat(bal), apr: parseFloat(apr), min_payment: parseFloat(minp) });
      setName(""); setBal(""); setApr(""); setMinp("");
      toast.success("Debt added");
      loadRows();
    } catch (err) {
      toast.error(apiErrorMessage(err, "Couldn't add the debt. Please try again."));
    }
    setBusy(false);
  };
  const saveEdit = async (e) => {
    e.preventDefault();
    setBusy(true);
    try {
      await api.patch(`/debts/${edit.id}`, { name: edit.name, balance: parseFloat(edit.balance), apr: parseFloat(edit.apr), min_payment: parseFloat(edit.min_payment) });
      setEdit(null);
      toast.success("Debt updated");
      await loadRows();
      loadStrategy();
    } catch (err) {
      toast.error(apiErrorMessage(err, "Couldn't update the debt. Please try again."));
    }
    setBusy(false);
  };
  const del = async (d) => {
    if (!confirmDelete(`"${d.name}"`)) return;
    try { await api.delete(`/debts/${d.id}`); loadRows(); }
    catch (e) { toast.error(apiErrorMessage(e, "Couldn't delete the debt. Please try again.")); }
  };

  const quickPay = async (d, amount) => {
    const amt = parseFloat(amount);
    if (!amt || amt <= 0) return;
    setBusy(true);
    try {
      const { data } = await postOnce(`/debts/${d.id}/pay`, { amount: amt });
      setPayAmt({ ...payAmt, [d.id]: "" });
      setImpact({ ...data, debt_name: d.name });
      if (data.replayed) {
        toast.info("That payment was already saved");
      } else if (data.paid_off) {
        toast.success(`🎉 '${d.name}' is fully paid off! +${data.earned_points} NugPoints`);
      } else {
        toast.success(`${inr(data.paid)} recorded on ${d.name}${data.earned_points ? ` · +${data.earned_points} NugPoints` : ""}`);
      }
      await loadRows();
      loadStrategy();
    } catch (e) {
      toast.error(apiErrorMessage(e, "Couldn't record the payment. Please try again."));
    }
    setBusy(false);
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-4xl font-bold">Debt Optimizer</h1>
        <p className="text-[var(--ink-soft)] mt-1">Pay the highest interest first to spend the least, or the smallest debt first for quick wins.</p>
      </div>

      <form onSubmit={add} className="card p-6 grid md:grid-cols-12 gap-3" data-testid="debt-form">
        <input data-testid="debt-name" className="input md:col-span-4" aria-label="Debt name" maxLength={200} placeholder="e.g. HDFC Credit Card" value={name} onChange={e=>setName(e.target.value)} />
        <input data-testid="debt-balance" className="input md:col-span-2" aria-label="Balance" type="number" min="1" step="0.01" placeholder={`Balance ${sym()}`} value={bal} onChange={e=>setBal(e.target.value)} />
        <input data-testid="debt-apr" className="input md:col-span-2" aria-label="Interest rate per year" type="number" min="0" step="0.01" placeholder="APR %" value={apr} onChange={e=>setApr(e.target.value)} />
        <input data-testid="debt-min" className="input md:col-span-2" aria-label="Minimum monthly payment" type="number" min="0" step="0.01" placeholder={`Min pay ${sym()}`} value={minp} onChange={e=>setMinp(e.target.value)} />
        <button data-testid="debt-submit" disabled={busy} className="pill-btn btn-primary md:col-span-2 flex items-center justify-center gap-2"><Plus size={16}/> Add</button>
      </form>

      {impact && (
        <div className="card p-5 nudge-green animate-slide" data-testid="pay-impact-banner">
          <div className="flex items-center gap-3">
            <div className="p-2 rounded-full bg-white border border-[var(--border)]"><PartyPopper size={18} color="#16A34A"/></div>
            <div className="flex-1">
              <div className="font-semibold">
                {impact.paid_off
                  ? <>'{impact.debt_name}' is fully paid off!</>
                  : <>{inr(impact.paid)} paid on '{impact.debt_name}'</>}
              </div>
              <div className="text-sm text-[var(--ink-soft)]">
                {impact.interest_saved > 0 || impact.months_saved > 0 ? <>At your minimum payments, this saves about <b style={{color:'var(--text-good)'}}>{impact.months_saved} month{impact.months_saved===1?'':'s'}</b> and <b style={{color:'var(--text-good)'}}>{inr(impact.interest_saved)}</b> in future interest.</> : <>Your balance is now {inr(impact.new_balance)}.</>}{impact.earned_points > 0 && <> Earned <b>+{impact.earned_points} NugPoints</b>.</>}
              </div>
            </div>
            <button onClick={()=>setImpact(null)} className="text-xs font-semibold text-[var(--ink-soft)] hover:underline" data-testid="pay-impact-dismiss">Dismiss</button>
          </div>
        </div>
      )}

      <div className="grid md:grid-cols-2 gap-5">
        <div className="card p-6" data-testid="debt-list">
          <div className="text-lg font-semibold">Your debts</div>
          <p className="text-xs text-[var(--ink-soft)] mb-3">Pay through your bank first, then record it here. NugVio doesn't move money.</p>
          {rows.map(d => (
            <div key={d.id} className="py-3 border-b border-[var(--border)]">
              <div className="flex items-center justify-between">
                <div>
                  <div className="font-semibold">{d.name} {d.balance <= 0 && <span className="text-xs font-bold px-2 py-0.5 rounded-full" style={{background:'#DCFCE7', color:'#166534'}}>Paid off</span>}</div>
                  <div className="text-xs text-[var(--ink-soft)]">{inr(d.balance)} · {d.apr}% APR · min {inr(d.min_payment)}</div>
                </div>
                <div className="flex">
                <button onClick={() => setEdit(edit?.id === d.id ? null : { ...d })} aria-label={`Edit ${d.name}`} aria-expanded={edit?.id === d.id} data-testid={`debt-edit-${d.id}`} className="p-2 rounded-full hover:bg-slate-100"><Pencil size={16} color="#2563EB"/></button>
                <button onClick={()=>del(d)} aria-label={`Delete ${d.name}`} data-testid={`debt-del-${d.id}`} className="p-2 rounded-full hover:bg-slate-100"><Trash2 size={16} color="#F43F5E"/></button>
                </div>
              </div>
              {edit?.id === d.id && (
                <form onSubmit={saveEdit} className="grid grid-cols-2 gap-2 mt-2" data-testid={`debt-edit-form-${d.id}`}>
                  <label className="text-xs">Name<input className="input text-sm" required maxLength={200} value={edit.name} onChange={(e) => setEdit({ ...edit, name: e.target.value })} /></label>
                  <label className="text-xs">Balance now<input className="input text-sm" type="number" min="0" step="0.01" required value={edit.balance} onChange={(e) => setEdit({ ...edit, balance: e.target.value })} /></label>
                  <label className="text-xs">Interest % a year<input className="input text-sm" type="number" min="0" step="0.01" required value={edit.apr} onChange={(e) => setEdit({ ...edit, apr: e.target.value })} /></label>
                  <label className="text-xs">Minimum a month<input className="input text-sm" type="number" min="0" step="0.01" required value={edit.min_payment} onChange={(e) => setEdit({ ...edit, min_payment: e.target.value })} /></label>
                  <button disabled={busy} className="pill-btn btn-primary text-sm">Save changes</button>
                  <button type="button" onClick={() => setEdit(null)} className="pill-btn btn-ghost text-sm">Cancel</button>
                </form>
              )}
              {d.balance > 0 && (
                <div className="mt-2 flex items-center gap-1.5 flex-wrap" data-testid={`debt-quickpay-${d.id}`}>
                  <Zap size={13} color="#F97316"/>
                  {[500, 1000, 2000].map(a => (
                    <button key={a} data-testid={`debt-quick-${a}-${d.id}`} onClick={()=>quickPay(d, a)} disabled={busy} className="pill-btn btn-ghost text-xs px-3 py-1">+{inr(a)}</button>
                  ))}
                  <input data-testid={`debt-pay-input-${d.id}`} className="input text-xs !w-28 !py-1.5" aria-label={`Payment on ${d.name}`} type="number" min="1" placeholder={`${sym()} custom`}
                    value={payAmt[d.id] || ""} onChange={e=>setPayAmt({...payAmt, [d.id]: e.target.value})}/>
                  <button data-testid={`debt-pay-btn-${d.id}`} onClick={()=>quickPay(d, payAmt[d.id])} disabled={busy} className="pill-btn btn-orange text-xs px-3 py-1">Record</button>
                </div>
              )}
            </div>
          ))}
          {loaded && rows.length===0 && <div className="text-sm text-[var(--ink-soft)]">No debts recorded.</div>}
        </div>

        <div className="card p-6" data-testid="debt-strategy">
          <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
            <div className="text-lg font-semibold">Payoff plan</div>
            <div className="flex gap-2">
              <button data-testid="method-avalanche" aria-pressed={method==='avalanche'} onClick={()=>setMethod('avalanche')} className={`pill-btn text-sm ${method==='avalanche'?'btn-primary':'btn-ghost'}`}>Avalanche</button>
              <button data-testid="method-snowball" aria-pressed={method==='snowball'} onClick={()=>setMethod('snowball')} className={`pill-btn text-sm ${method==='snowball'?'btn-primary':'btn-ghost'}`}>Snowball</button>
            </div>
          </div>
          <p className="text-xs text-[var(--ink-soft)] mb-3">{method === "avalanche" ? "Highest interest first: costs the least overall." : "Smallest balance first: quicker wins, usually a little more interest."}</p>
          {strategy?.payable === false && (
            <div className="card p-4 nudge-red text-sm mb-3" role="alert" data-testid="debt-not-payable">
              At these payments your debts would never be cleared, because interest grows as fast as you pay. Move the slider below to see how much extra it takes, and ask your lender about lower-interest options.
            </div>
          )}
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-2 mb-3">
            <div className="card p-3">
              <div className="text-xs text-[var(--ink-soft)]">Payoff time</div>
              <div className="text-2xl font-bold">{strategy?.months ?? '–'}{strategy?.months != null && <span className="text-sm font-normal"> mo</span>}</div>
            </div>
            <div className="card p-3">
              <div className="text-xs text-[var(--ink-soft)]">Total interest</div>
              <div className="text-2xl font-bold" style={{color:'var(--text-bad)'}}>{inr(strategy?.total_interest)}</div>
            </div>
            <div className="card p-3 col-span-2 sm:col-span-1">
              <div className="text-xs text-[var(--ink-soft)]">Order</div>
              <div className="text-xs mt-1">{(strategy?.order || []).join(' → ') || '–'}</div>
            </div>
          </div>
          <div>
            <label htmlFor="extra-slider" className="text-xs text-[var(--ink-soft)]">Extra monthly payment: <b>{inr(extra)}</b></label>
            <input id="extra-slider" data-testid="extra-slider" type="range" min="0" max="10000" step="500" value={extra} onChange={e=>setExtra(parseInt(e.target.value))} className="w-full"/>
          </div>
          <div className="h-40 mt-3">
            <ResponsiveContainer>
              <LineChart data={strategy?.schedule || []}>
                <XAxis dataKey="month" hide/>
                <YAxis hide/>
                <Tooltip formatter={(v)=>[inr(v), "Remaining"]} labelFormatter={(l)=>`Month ${l}`}/>
                <Line type="monotone" dataKey="remaining_total" stroke="#F97316" strokeWidth={2.5} dot={false}/>
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>
    </div>
  );
}
