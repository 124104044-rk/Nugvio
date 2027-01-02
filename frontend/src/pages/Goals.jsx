import { useEffect, useState } from "react";
import { api, apiErrorMessage } from "@/lib/api";
import { inr, sym } from "@/lib/currency";
import { daysFromToday, showDate } from "@/lib/dates";
import { postOnce } from "@/lib/postOnce";
import { confirmDelete } from "@/lib/useLoad";
import { toast } from "sonner";
import { Pencil, Plus, Trash2, Target, Zap } from "lucide-react";
import { useAuth } from "@/lib/auth";

const STATUS = {
  ahead: { label: "Ahead of schedule", bg: "#DCFCE7", color: "#166534" },
  on_track: { label: "On track", bg: "#DBEAFE", color: "#1E40AF" },
  behind: { label: "Behind schedule", bg: "#FFEDD5", color: "#9A3412" },
  done: { label: "Reached", bg: "#DCFCE7", color: "#166534" },
  missed: { label: "Date has passed", bg: "#FFEDD5", color: "#9A3412" },
};
const PRIORITY = { high: "First", normal: "Normal", low: "Can wait" };

export default function Goals() {
  const { refresh } = useAuth();
  const [rows, setRows] = useState([]);
  const [sips, setSips] = useState([]);
  const [title, setTitle] = useState("");
  const [tgt, setTgt] = useState("");
  const [date, setDate] = useState("");
  const [contribution, setContribution] = useState({});
  const [pilot, setPilot] = useState({});
  const [plan, setPlan] = useState(null);
  const [edit, setEdit] = useState(null); // the goal being changed
  const [busy, setBusy] = useState(false); // true while saving, so a double tap does nothing

  const [loaded, setLoaded] = useState(false);

  const load = async () => {
    try {
      const { data } = await api.get("/goals-autopilot");
      setRows(data.goals || []); setSips(data.sips || []); setPlan(data.plan || null);
      setLoaded(true);
    } catch (e) {
      toast.error(apiErrorMessage(e, "Couldn't load your goals. Please try again."));
    }
  };
  useEffect(() => { load(); }, []);

  const add = async (e) => {
    e.preventDefault();
    if (!title || !tgt || !date) return;
    setBusy(true);
    try {
      await postOnce("/goals", { title, target_amount: parseFloat(tgt), target_date: date });
      setTitle(""); setTgt(""); setDate("");
      toast.success("Goal added");
      load();
    } catch (err) {
      toast.error(apiErrorMessage(err, "Couldn't add the goal. Please try again."));
    }
    setBusy(false);
  };

  const contribute = async (id) => {
    const amt = parseFloat(contribution[id] || 0);
    if (!amt) return;
    setBusy(true);
    try {
      const { data } = await postOnce(`/goals/${id}/contribute`, { amount: amt });
      setContribution({ ...contribution, [id]: "" });
      toast.success(data.replayed ? "That was already saved" : data.earned_points ? `+${data.earned_points} NugPoints earned` : "Added");
      load(); refresh();
    } catch (e) {
      toast.error(apiErrorMessage(e, "Couldn't add the contribution. Please try again."));
    }
    setBusy(false);
  };

  const saveEdit = async (e) => {
    e.preventDefault();
    setBusy(true);
    try {
      await api.patch(`/goals/${edit.id}`, { title: edit.title, target_amount: parseFloat(edit.target_amount), target_date: edit.target_date, priority: edit.priority, emergency: edit.emergency });
      setEdit(null);
      toast.success("Goal updated");
      load();
    } catch (err) {
      toast.error(apiErrorMessage(err, "Couldn't update the goal. Please try again."));
    }
    setBusy(false);
  };

  const del = async (g) => {
    if (!confirmDelete(`"${g.title}"`)) return;
    try { await api.delete(`/goals/${g.id}`); load(); }
    catch (e) { toast.error(apiErrorMessage(e, "Couldn't delete the goal. Please try again.")); }
  };

  const saveAutopilot = async (g) => {
    const p = pilot[g.id] || {};
    try {
      await api.patch(`/goals/${g.id}/autopilot`, {
        monthly_commit: p.commit !== undefined ? (parseFloat(p.commit) || 0) : g.monthly_commit,
        linked_sip_id: p.sip !== undefined ? p.sip : (g.linked_sip_id || ""),
      });
      toast.success("Autopilot updated");
      load();
    } catch (e) {
      toast.error(apiErrorMessage(e, "Couldn't update autopilot. Please try again."));
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-2">
        <div>
          <h1 className="text-4xl font-bold">Goals</h1>
          <p className="text-[var(--ink-soft)] mt-1">Pick a goal and a date. NugVio works out what it takes each month.</p>
        </div>
        <div className="font-hand text-2xl" style={{color:'var(--text-bad)'}}>save = earn points ★</div>
      </div>

      <form onSubmit={add} className="card p-6 grid md:grid-cols-12 gap-3" data-testid="goal-form">
        <input data-testid="goal-title" className="input md:col-span-5" aria-label="Goal" maxLength={200} placeholder="MacBook, Bali trip, MBA…" value={title} onChange={e=>setTitle(e.target.value)} />
        <input data-testid="goal-target" className="input md:col-span-3" aria-label="Target amount" type="number" min="1" step="1" placeholder={`Target ${sym()}`} value={tgt} onChange={e=>setTgt(e.target.value)} />
        <input aria-label="Target date" min={daysFromToday(1)} data-testid="goal-date" className="input md:col-span-2" type="date" value={date} onChange={e=>setDate(e.target.value)} />
        <button data-testid="goal-submit" disabled={busy} className="pill-btn btn-primary md:col-span-2 flex items-center justify-center gap-2"><Plus size={16}/> Add</button>
      </form>

      {plan && plan.needed_monthly > 0 && (
        <div className={`card p-5 text-sm ${plan.fits === false ? "nudge-orange" : "nudge-blue"}`} data-testid="goals-plan">
          <b>All your goals together need about {inr(plan.needed_monthly)} a month.</b>{" "}
          {plan.monthly_room == null ? "Add your income in Recurring to see if a usual month can cover that."
            : plan.fits ? `A usual month leaves about ${inr(plan.monthly_room)}, so this fits.`
            : plan.monthly_room <= 0 ? "A usual month has nothing left over right now. Moving some dates, or pausing a goal, is a fair choice."
            : `A usual month leaves about ${inr(plan.monthly_room)}. Move a date, or put the most important goal first.`}
        </div>
      )}

      <div className="grid md:grid-cols-2 gap-5">
        {rows.map((g, i) => {
          const pct = Math.min(100, (g.saved_amount / g.target_amount) * 100);
          const S = STATUS[g.status] || STATUS.on_track;
          const p = pilot[g.id] || {};
          const shortfall = g.committed_monthly < g.required_monthly;
          return (
            <div key={g.id} className="card p-6 animate-slide" style={{animationDelay:`${i*40}ms`}} data-testid={`goal-card-${g.id}`}>
              <div className="flex items-start justify-between">
                <div>
                  <div className="flex items-center gap-2">
                    <div className="chip"><Target size={12}/> Goal</div>
                    <span className="text-xs font-bold px-2 py-0.5 rounded-full" style={{background: S.bg, color: S.color}} data-testid={`goal-status-${g.id}`}>{S.label}</span>
                  </div>
                  <div className="text-2xl font-bold mt-2">{g.title}</div>
                  <div className="text-sm text-[var(--ink-soft)]">by {showDate(g.target_date)}{g.priority && g.priority !== "normal" ? ` · ${PRIORITY[g.priority]}` : ""}{g.active_months > 0 ? ` · added to in ${g.active_months} of the last 3 months` : ""}</div>
                </div>
                <div className="flex">
                <button onClick={() => setEdit(edit?.id === g.id ? null : { ...g })} aria-label={`Edit ${g.title}`} aria-expanded={edit?.id === g.id} data-testid={`goal-edit-${g.id}`} className="p-2 rounded-full hover:bg-slate-100"><Pencil size={16} color="#2563EB"/></button>
                <button onClick={()=>del(g)} aria-label={`Delete ${g.title}`} data-testid={`goal-del-${g.id}`} className="p-2 rounded-full hover:bg-slate-100"><Trash2 size={16} color="#F43F5E"/></button>
                </div>
              </div>

              {edit?.id === g.id && (
                <form onSubmit={saveEdit} className="grid grid-cols-2 gap-2 mt-3" data-testid={`goal-edit-form-${g.id}`}>
                  <input className="input text-sm col-span-2" aria-label="Goal name" required maxLength={200} value={edit.title} onChange={(e) => setEdit({ ...edit, title: e.target.value })} />
                  <input className="input text-sm" aria-label="New target amount" type="number" min="1" step="0.01" required value={edit.target_amount} onChange={(e) => setEdit({ ...edit, target_amount: e.target.value })} />
                  <input className="input text-sm" aria-label="New target date" type="date" required value={edit.target_date} onChange={(e) => setEdit({ ...edit, target_date: e.target.value })} />
                  <select className="input text-sm" aria-label="Priority" value={edit.priority || "normal"} onChange={(e) => setEdit({ ...edit, priority: e.target.value })}>{Object.entries(PRIORITY).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
                  <label className="text-sm flex items-center gap-2"><input type="checkbox" checked={!!edit.emergency} onChange={(e) => setEdit({ ...edit, emergency: e.target.checked })} /> Emergency fund</label>
                  <button disabled={busy} className="pill-btn btn-primary text-sm">Save changes</button>
                  <button type="button" onClick={() => setEdit(null)} className="pill-btn btn-ghost text-sm">Cancel</button>
                </form>
              )}

              <div className="mt-4 h-3 rounded-full bg-slate-100">
                <div className="h-3 rounded-full" style={{width:`${pct}%`, background: pct>=70?'#16A34A':'#2563EB'}}/>
              </div>
              <div className="text-sm mt-2">{inr(g.saved_amount)} / {inr(g.target_amount)} <span className="text-[var(--ink-soft)]">({Math.round(pct)}%)</span></div>

              <div className={`mt-3 card p-3 text-sm ${g.status === "behind" ? "nudge-orange" : "nudge-blue"}`} data-testid={`goal-pace-${g.id}`}>
                {g.status === "done" ? <>🎉 You reached this goal.</>
                  : g.status === "missed" ? <><b>{inr(g.target_amount - g.saved_amount)}</b> is still to go. Pick a new date that works for you.</>
                  : g.status === "behind"
                  ? <>⏰ Behind by ~<b>{Math.abs(g.months_off)} months</b>. Save <b>{inr(g.required_monthly)}/month</b> to still reach it in time.</>
                  : g.status === "ahead"
                  ? <>🎉 <b>{inr(g.variance)}</b> ahead of pace. Needs <b>{inr(g.required_monthly)}/month</b> from here.</>
                  : <>💡 Save <b>{inr(g.required_monthly)}/month</b> to hit this in time.</>}
              </div>

              <div className="mt-3 card p-3" data-testid={`goal-autopilot-${g.id}`}>
                <div className="flex items-center gap-1.5 text-xs uppercase tracking-wider font-bold text-[var(--ink-soft)]"><Zap size={12}/> Autopilot</div>
                <div className="grid grid-cols-12 gap-2 mt-2">
                  <input data-testid={`goal-commit-${g.id}`} className="input col-span-4 text-sm" aria-label={`Monthly amount for ${g.title}`} type="number" min="0" placeholder={`${sym()}/month`}
                    value={p.commit !== undefined ? p.commit : (g.monthly_commit || "")}
                    onChange={e=>setPilot({...pilot, [g.id]: {...p, commit: e.target.value}})}/>
                  <select aria-label={`SIP linked to ${g.title}`} data-testid={`goal-sip-${g.id}`} className="input col-span-5 text-sm"
                    value={p.sip !== undefined ? p.sip : (g.linked_sip_id || "")}
                    onChange={e=>setPilot({...pilot, [g.id]: {...p, sip: e.target.value}})}>
                    <option value="">No SIP linked</option>
                    {sips.map(s=><option key={s.id} value={s.id}>{s.name} ({inr(s.monthly_amount)})</option>)}
                  </select>
                  <button data-testid={`goal-autopilot-save-${g.id}`} onClick={()=>saveAutopilot(g)} className="pill-btn btn-ghost col-span-3 text-xs">Save</button>
                </div>
                <div className="text-xs mt-2" data-testid={`goal-committed-${g.id}`}>
                  Committed: <b>{inr(g.committed_monthly)}/mo</b> · Needed: <b>{inr(g.required_monthly)}/mo</b>
                  {g.committed_monthly > 0 && (
                    <span className="font-semibold" style={{color: shortfall ? "var(--text-warn)" : "var(--text-good)"}}>
                      {" "}· {shortfall ? `add ${inr(g.required_monthly - g.committed_monthly)}/mo more` : "fully funded"}
                    </span>
                  )}
                  {g.projected_delay_months != null && g.projected_delay_months > 0.5 && (
                    <span className="font-semibold" style={{color:"var(--text-bad)"}}> · projected {Math.round(g.projected_delay_months)} mo late</span>
                  )}
                </div>
              </div>

              <div className="flex gap-2 mt-4">
                <input data-testid={`contrib-input-${g.id}`} className="input" aria-label={`Add money to ${g.title}`} placeholder={`${sym()} add`} type="number" min="1" value={contribution[g.id]||""} onChange={e=>setContribution({...contribution, [g.id]: e.target.value})}/>
                <button data-testid={`contrib-btn-${g.id}`} onClick={()=>contribute(g.id)} disabled={busy} className="pill-btn btn-orange whitespace-nowrap">Save →</button>
              </div>
            </div>
          );
        })}
        {loaded && rows.length===0 && <div className="card p-6 text-[var(--ink-soft)]">No goals yet. Add one above.</div>}
      </div>
    </div>
  );
}
