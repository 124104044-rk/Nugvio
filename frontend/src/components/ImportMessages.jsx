import { useState } from "react";
import { toast } from "sonner";
import { ClipboardPaste } from "lucide-react";
import { api } from "@/lib/api";
import { attempt } from "@/lib/useLoad";
import { EXPENSE_CATEGORIES, INCOME_SOURCES } from "@/lib/categories";
import { isoDay } from "@/lib/dates";

const MAX_TEXT = 20000; // same as MAX_TEXT in backend/txn_import.py
const DUPLICATE = {
  exact: "Already in NugVio",
  possible: "You already have this amount on this day",
};

/** Paste bank/UPI messages -> review what was found -> save the ticked ones. A website can't read SMS by itself. */
export default function ImportMessages({ onSaved }) {
  const [open, setOpen] = useState(false);
  const [text, setText] = useState("");
  const [found, setFound] = useState(null); // { items, skipped } after "Find transactions"
  const [busy, setBusy] = useState(false);

  const close = () => { setOpen(false); setText(""); setFound(null); };
  const edit = (i, patch) => setFound((f) => ({ ...f, items: f.items.map((x, n) => (n === i ? { ...x, ...patch } : x)) }));

  const parse = async () => {
    setBusy(true);
    const data = await attempt(() => api.post("/expenses/import/parse", { text }), "Couldn't read those messages. Please try again.");
    setBusy(false);
    // Likely duplicates start unticked, so the safe choice is the default.
    if (data) setFound({ ...data, items: data.items.map((i) => ({ ...i, pick: !i.duplicate })) });
  };

  const picked = (found?.items ?? []).filter((i) => i.pick);
  const valid = picked.every((i) => i.description.trim() && Number(i.amount) > 0 && i.date);
  const save = async () => {
    setBusy(true);
    const items = picked.map((i) => ({
      type: i.type, amount: Number(i.amount), description: i.description.trim(), category: i.category, date: i.date, import_key: i.import_key,
    }));
    const data = await attempt(() => api.post("/expenses/import", { items }), "Couldn't save those transactions. Please try again.");
    setBusy(false);
    if (!data) return;
    toast.success(`${data.saved} transaction${data.saved === 1 ? "" : "s"} added${data.skipped_duplicates ? `, ${data.skipped_duplicates} already saved` : ""}`);
    close();
    onSaved?.();
  };

  if (!open) {
    return (
      <button type="button" onClick={() => setOpen(true)} className="pill-btn btn-ghost text-sm inline-flex items-center gap-2" data-testid="import-open">
        <ClipboardPaste size={15} /> Paste bank messages
      </button>
    );
  }
  return (
    <div className="card p-4 md:p-6 space-y-3" data-testid="import-panel">
      <div>
        <div className="font-semibold">Add from bank or UPI messages</div>
        <p className="text-sm text-[var(--ink-soft)]">
          Copy your transaction SMS and paste them here, with a blank line between messages. Nothing is saved until you review it, and the message text itself is not stored.
        </p>
      </div>
      {!found ? (
        <>
          <textarea className="input" rows={5} maxLength={MAX_TEXT} value={text} onChange={(e) => setText(e.target.value)}
            aria-label="Bank or UPI messages" placeholder="Rs.240.00 debited from a/c XX1234 on 05-12-26 to VPA swiggy@upi. UPI Ref 412345678901" data-testid="import-text" />
          <div className="flex gap-2">
            <button type="button" className="pill-btn btn-primary text-sm" disabled={busy || !text.trim()} onClick={parse} data-testid="import-parse">{busy ? "Reading…" : "Find transactions"}</button>
            <button type="button" className="pill-btn btn-ghost text-sm" onClick={close}>Cancel</button>
          </div>
        </>
      ) : (
        <>
          <div className="text-sm" data-testid="import-summary">
            {found.items.length ? `Found ${found.items.length}. Check each one before saving.` : "No transactions found in that text."}
            {found.skipped > 0 && ` Skipped ${found.skipped} message${found.skipped === 1 ? "" : "s"} that ${found.skipped === 1 ? "isn't a completed payment" : "aren't completed payments"} (OTPs, offers, failed payments).`}
          </div>
          <div className="space-y-2">
            {found.items.map((i, n) => (
              <div key={i.import_key + n} className="p-3 rounded-xl border border-[var(--border)]" data-testid={`import-item-${n}`}>
                <div className="grid grid-cols-2 md:grid-cols-12 gap-2 items-center">
                  <label className="col-span-2 md:col-span-4 flex items-center gap-2">
                    <input type="checkbox" checked={i.pick} disabled={i.duplicate === "exact"} onChange={(e) => edit(n, { pick: e.target.checked })} aria-label={`Save ${i.description}`} data-testid={`import-pick-${n}`} />
                    <input className="input text-sm py-2" value={i.description} maxLength={200} onChange={(e) => edit(n, { description: e.target.value })} aria-label="Description" />
                  </label>
                  <input className="input text-sm py-2 md:col-span-2" type="number" min="0.01" step="0.01" value={i.amount} onChange={(e) => edit(n, { amount: e.target.value })} aria-label="Amount" />
                  <select className="input text-sm py-2 md:col-span-2" value={i.type} aria-label="Money in or out"
                    onChange={(e) => edit(n, { type: e.target.value, category: e.target.value === "income" ? "Income" : "Other" })}>
                    <option value="expense">Spent</option><option value="income">Received</option>
                  </select>
                  <select className="input text-sm py-2 md:col-span-2" value={i.category} onChange={(e) => edit(n, { category: e.target.value })} aria-label="Category">
                    {(i.type === "income" ? INCOME_SOURCES : EXPENSE_CATEGORIES).map((c) => <option key={c}>{c}</option>)}
                  </select>
                  <input className="input text-sm py-2 md:col-span-2" type="date" max={isoDay()} value={i.date} onChange={(e) => edit(n, { date: e.target.value, date_guessed: false })} aria-label="Date" />
                </div>
                {(i.duplicate || i.date_guessed) && (
                  <div className="text-xs font-semibold mt-1" style={{ color: "#C2410C" }}>
                    {[DUPLICATE[i.duplicate], i.date_guessed && "No date in the message, so today is filled in"].filter(Boolean).join(" · ")}
                  </div>
                )}
              </div>
            ))}
          </div>
          <div className="flex gap-2 flex-wrap">
            <button type="button" className="pill-btn btn-primary text-sm" disabled={busy || !picked.length || !valid} onClick={save} data-testid="import-save">
              {busy ? "Saving…" : `Save ${picked.length} selected`}
            </button>
            <button type="button" className="pill-btn btn-ghost text-sm" onClick={() => setFound(null)}>Back</button>
            <button type="button" className="pill-btn btn-ghost text-sm" onClick={close}>Cancel</button>
          </div>
        </>
      )}
    </div>
  );
}
