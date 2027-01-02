import { useState } from "react";
import { api } from "@/lib/api";
import { inr } from "@/lib/currency";
import { attempt } from "@/lib/useLoad";
import { toast } from "sonner";
import { Calculator, Info } from "lucide-react";

export default function Tax() {
  const [income, setIncome] = useState(1200000);
  const [d80c, setD80c] = useState(150000);
  const [hra, setHra] = useState(120000);
  const [other, setOther] = useState(0);
  const [result, setResult] = useState(null);
  const [busy, setBusy] = useState(false);

  const estimate = async () => {
    if (!(parseFloat(income) >= 0)) { toast.error("Enter your yearly salary, like 1200000."); return; }
    setBusy(true);
    const data = await attempt(() => api.post("/tax/estimate", {
      annual_income: parseFloat(income), regime: "new", // both regimes are always compared
      // An empty box means nothing claimed.
      deductions_80c: parseFloat(d80c) || 0, hra: parseFloat(hra) || 0, other_deductions: parseFloat(other) || 0,
    }), "Couldn't work out the estimate. Please try again.");
    if (data) setResult(data);
    setBusy(false);
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-4xl font-bold">Tax Assistant</h1>
        <p className="text-[var(--ink-soft)] mt-1">Old regime vs New regime — get an educational estimate in seconds.</p>
      </div>

      <div className="grid md:grid-cols-2 gap-5">
        <div className="card p-6" data-testid="tax-form">
          <label htmlFor="tax-income" className="text-xs text-[var(--ink-soft)]">Yearly salary before tax (₹)</label>
          <input id="tax-income" min="0" data-testid="tax-income" className="input mt-1" type="number" value={income} onChange={e=>setIncome(e.target.value)}/>
          <div className="text-xs text-[var(--ink-soft)] mt-4">Deductions below only count in the old regime.</div>
          <div className="grid sm:grid-cols-3 gap-3 mt-3">
            <div>
              <label htmlFor="tax-80c" className="text-xs text-[var(--ink-soft)]">80C (LIC, PPF, ELSS)</label>
              <input id="tax-80c" min="0" data-testid="tax-80c" className="input mt-1" type="number" value={d80c} onChange={e=>setD80c(e.target.value)}/>
            </div>
            <div>
              <label htmlFor="tax-hra" className="text-xs text-[var(--ink-soft)]">HRA claimed</label>
              <input id="tax-hra" min="0" data-testid="tax-hra" className="input mt-1" type="number" value={hra} onChange={e=>setHra(e.target.value)}/>
            </div>
            <div>
              <label htmlFor="tax-other" className="text-xs text-[var(--ink-soft)]">Other deductions</label>
              <input id="tax-other" min="0" data-testid="tax-other" className="input mt-1" type="number" value={other} onChange={e=>setOther(e.target.value)}/>
            </div>
          </div>
          <button data-testid="tax-estimate" onClick={estimate} disabled={busy} className="pill-btn btn-primary mt-5 inline-flex items-center gap-2">
            <Calculator size={16}/> {busy ? "Calculating…" : "Estimate tax"}
          </button>
          <div className="text-xs text-[var(--ink-soft)] mt-3 flex items-center gap-1"><Info size={12}/> Educational only. Not filed tax advice.</div>
        </div>

        <div className="card p-6" data-testid="tax-result">
          {!result && <div className="text-[var(--ink-soft)]">Punch in your numbers to see the comparison.</div>}
          {result && (
            <>
              <div className="text-xs text-[var(--ink-soft)]">Lower tax with these numbers</div>
              <div className="text-3xl font-bold uppercase" style={{color: result.recommended==='new' ? 'var(--text-link)':'var(--text-warn)'}}>
                {result.recommended} regime
              </div>
              <div className="text-sm mt-1">{result.savings > 0 ? <>About <b>{inr(result.savings)}</b> less than the other regime.</> : "Both regimes come to the same tax."}</div>
              <div className="grid grid-cols-2 gap-3 mt-5">
                <div className={`card p-4 ${result.recommended==='new'?'nudge-green':''}`}>
                  <div className="text-xs text-[var(--ink-soft)]">New regime tax</div>
                  <div className="text-2xl font-bold">{inr(result.new_regime_tax)}</div>
                </div>
                <div className={`card p-4 ${result.recommended==='old'?'nudge-green':''}`}>
                  <div className="text-xs text-[var(--ink-soft)]">Old regime tax</div>
                  <div className="text-2xl font-bold">{inr(result.old_regime_tax)}</div>
                </div>
              </div>
              <div className="mt-4 text-xs text-[var(--ink-soft)]">{result.note}</div>
              {result.assumptions?.length > 0 && (
                <div className="mt-3 text-xs text-[var(--ink-soft)]" data-testid="tax-assumptions">
                  <div className="font-semibold text-[var(--ink)]">This is only right if</div>
                  <ul className="list-disc pl-4 mt-1 space-y-1">{result.assumptions.map((a) => <li key={a}>{a}</li>)}</ul>
                </div>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
}
