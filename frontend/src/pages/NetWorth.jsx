import { useState } from "react";
import { api } from "@/lib/api";
import { inr, sym } from "@/lib/currency";
import { postOnce } from "@/lib/postOnce";
import { useAuth } from "@/lib/auth";
import { showDate } from "@/lib/dates";
import { attempt, confirmDelete, useLoad } from "@/lib/useLoad";
import LoadStatus from "@/components/LoadStatus";
import { toast } from "sonner";
import { Plus, Trash2, Landmark, TrendingDown } from "lucide-react";

const KINDS = ["Bank", "Savings", "Cash", "Other"];

export default function NetWorth() {
  const page = useLoad("/networth");
  const d = page.data;
  const { setUser } = useAuth();
  const [busy, setBusy] = useState(false);
  const load = page.reload;
  const [form, setForm] = useState({ name: "", kind: "Bank", value: "" });

  const add = async (e) => {
    e.preventDefault();
    if (!form.name.trim() || form.value === "") { toast.error("Add a name and a value."); return; }
    setBusy(true);
    const ok = await attempt(() => postOnce("/assets", { name: form.name, kind: form.kind, value: parseFloat(form.value) }), "Couldn't add this. Please try again.");
    setBusy(false);
    if (!ok) return;
    setForm({ name: "", kind: "Bank", value: "" });
    toast.success("Asset added");
    load();
  };
  const del = async (a) => {
    if (confirmDelete(`"${a.name}"`) && await attempt(() => api.delete(`/assets/${a.id}`), "Couldn't delete this.")) load();
  };
  const edit = async (a) => {
    const v = window.prompt(`Current value of ${a.name}`, a.value);
    if (v === null) return;
    const n = Number(v.replace(/[₹,\s]/g, ""));
    if (!v.trim() || !Number.isFinite(n)) { toast.error("Please enter a number, like 42000."); return; }
    if (await attempt(() => api.patch(`/assets/${a.id}`, { value: n }), "Couldn't update this.")) { toast.success("Updated"); load(); }
  };

  const countSavings = async (inAccounts) => {
    const user = await attempt(() => api.patch("/me", { goal_savings_in_accounts: inAccounts }), "Couldn't save that. Please try again.");
    if (user) { setUser(user); load(); }
  };

  const assetsTotal = d?.assets?.total ?? 0;
  const liabTotal = d?.liabilities?.total ?? 0;
  const net = d?.net_worth ?? 0;
  const assetPct = assetsTotal + liabTotal > 0 ? (assetsTotal / (assetsTotal + liabTotal)) * 100 : 50;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-4xl font-bold">Net Worth</h1>
        <p className="text-[var(--ink-soft)] mt-1">What you own minus what you owe, from what you have added here.</p>
      </div>

      <LoadStatus {...page} />

      {d && <div className="card p-5 md:p-8" data-testid="networth-hero">
        <div className="text-xs uppercase tracking-wider text-[var(--ink-soft)] font-semibold">Your net worth</div>
        <div className="text-4xl md:text-6xl font-extrabold mt-1 break-words" style={{ color: net >= 0 ? "var(--text-good)" : "var(--text-bad)" }} data-testid="networth-value">{d.has_data === false ? "–" : inr(net)}</div>
        {d.has_data === false && <p className="text-sm text-[var(--ink-soft)] mt-1" data-testid="networth-empty">Nothing added yet. Start with your bank balance below.</p>}
        <div className="mt-5 h-4 rounded-full overflow-hidden flex">
          <div className="h-full" style={{ width: `${assetPct}%`, background: "#16A34A" }} />
          <div className="h-full" style={{ width: `${100 - assetPct}%`, background: "#F43F5E" }} />
        </div>
        <div className="flex justify-between text-sm mt-2">
          <span>Assets <b style={{ color: "var(--text-good)" }}>{inr(assetsTotal)}</b></span>
          <span>Liabilities <b style={{ color: "var(--text-bad)" }}>{inr(liabTotal)}</b></span>
        </div>
      </div>}

      <div className="grid lg:grid-cols-2 gap-5">
        <div className="space-y-4">
          <div className="flex items-center gap-2"><Landmark size={18} color="#16A34A" /><h2 className="text-lg font-bold">Assets</h2></div>

          <form onSubmit={add} className="card p-4 grid grid-cols-12 gap-2" data-testid="asset-form">
            <input data-testid="asset-name" aria-label="Asset name" maxLength={200} className="input col-span-12 sm:col-span-5" placeholder="e.g. SBI Savings" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
            <select data-testid="asset-kind" aria-label="Type of asset" className="input col-span-5 sm:col-span-3" value={form.kind} onChange={(e) => setForm({ ...form, kind: e.target.value })}>{KINDS.map((k) => <option key={k}>{k}</option>)}</select>
            <input data-testid="asset-value" aria-label="Value" className="input col-span-5 sm:col-span-3" type="number" min="0" step="0.01" placeholder={sym()} value={form.value} onChange={(e) => setForm({ ...form, value: e.target.value })} />
            <button disabled={busy} data-testid="asset-submit" aria-label="Add asset" className="pill-btn btn-primary !px-2 col-span-2 sm:col-span-1 flex items-center justify-center"><Plus size={16} /></button>
          </form>

          <div className="card p-0 overflow-hidden" data-testid="assets-list">
            {(d?.assets?.manual ?? []).map((a) => (
              <div key={a.id} className="flex items-center justify-between p-4 border-b border-[var(--border)]">
                <div>
                  <div className="font-semibold">{a.name}</div>
                  <div className="text-xs text-[var(--ink-soft)]">{a.kind} · updated {showDate(a.updated_at || a.created_at)}</div>
                </div>
                <div className="flex items-center gap-2">
                  <div className="font-bold">{inr(a.value)}</div>
                  <button data-testid={`asset-edit-${a.id}`} onClick={() => edit(a)} className="pill-btn btn-ghost text-xs px-3 py-1">Update</button>
                  <button data-testid={`asset-del-${a.id}`} onClick={() => del(a)} aria-label={`Delete ${a.name}`} className="p-2 rounded-full hover:bg-slate-100"><Trash2 size={15} color="#F43F5E" /></button>
                </div>
              </div>
            ))}
            {(d?.assets?.auto ?? []).map((a) => (
              <div key={a.id} className="flex items-center justify-between p-4 border-b border-[var(--border)] bg-slate-50" data-testid={`asset-auto-${a.id}`}>
                <div>
                  <div className="font-semibold">{a.name}</div>
                  <div className="text-xs text-[var(--ink-soft)]">{a.counted === false ? "Already inside your accounts, so not added again" : `${a.kind} · added up for you`}</div>
                  {a.kind === "Savings" && (
                    <label className="text-xs flex items-center gap-2 mt-2 cursor-pointer">
                      <input type="checkbox" data-testid="savings-in-accounts" checked={!!d.goal_savings_in_accounts} onChange={(e) => countSavings(e.target.checked)} />
                      This money sits in an account I listed above
                    </label>
                  )}
                </div>
                <div className={`font-bold ${a.counted === false ? "line-through opacity-60" : ""}`} style={{ color: "var(--text-good)" }}>{inr(a.value)}</div>
              </div>
            ))}
            {d && (d.assets?.manual ?? []).length === 0 && (d?.assets?.auto ?? []).length === 0 && (
              <div className="p-6 text-[var(--ink-soft)]">No assets yet. Add your bank balance above.</div>
            )}
          </div>
        </div>

        <div className="space-y-4">
          <div className="flex items-center gap-2"><TrendingDown size={18} color="#F43F5E" /><h2 className="text-lg font-bold">Liabilities</h2></div>
          <div className="card p-4 text-sm text-[var(--ink-soft)]">Pulled automatically from your Debts — credit cards, loans, EMIs.</div>
          <div className="card p-0 overflow-hidden" data-testid="liabilities-list">
            {(d?.liabilities?.items ?? []).map((l) => (
              <div key={l.id} className="flex items-center justify-between p-4 border-b border-[var(--border)]">
                <div>
                  <div className="font-semibold">{l.name}</div>
                  {l.apr != null && <div className="text-xs text-[var(--ink-soft)]">{l.apr}% APR</div>}
                </div>
                <div className="font-bold" style={{ color: "var(--text-bad)" }}>−{inr(l.value)}</div>
              </div>
            ))}
            {d && (d.liabilities?.items ?? []).length === 0 && <div className="p-6 text-[var(--ink-soft)]">No debts recorded. If you have any, add them on the Debts page.</div>}
          </div>
        </div>
      </div>
    </div>
  );
}
