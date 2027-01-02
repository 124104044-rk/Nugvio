import { useState } from "react";
import { postOnce } from "@/lib/postOnce";
import { attempt, useLoad } from "@/lib/useLoad";
import LoadStatus from "@/components/LoadStatus";
import { toast } from "sonner";
import { useAuth } from "@/lib/auth";
import { moneyText } from "@/lib/currency";
import { Award, Trophy, History } from "lucide-react";

const COLOR = { orange: 'var(--orange)', coral: 'var(--coral)', green: 'var(--green)', blue: 'var(--blue)' };

export default function Rewards() {
  const { user, refresh } = useAuth();
  const page = useLoad("/rewards");
  const state = { points: 0, catalog: [], history: [], ...page.data };
  const [busy, setBusy] = useState(false);

  const redeem = async (r) => {
    if (!window.confirm(`Use ${r.points} NugPoints to unlock the "${r.title}" badge?`)) return;
    setBusy(true);
    const ok = await attempt(() => postOnce(`/rewards/redeem/${r.id}`), "Couldn't unlock that. Please try again.");
    setBusy(false);
    if (!ok) return;
    toast.success(ok.already ? "You already have this badge" : `Badge unlocked: ${r.title}`);
    page.reload(); refresh();
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-4xl font-bold">NugPoints</h1>
          <p className="text-[var(--ink-soft)] mt-1">Earn points by saving, paying down debt and learning. Use them to unlock badges.</p>
        </div>
        <div className="card p-4 nudge-red flex items-center gap-3" data-testid="rewards-balance">
          <Trophy size={22} color="#F43F5E"/>
          <div>
            <div className="text-xs text-[var(--ink-soft)]">Balance</div>
            <div className="text-3xl font-extrabold">{user?.nug_points ?? state.points}</div>
          </div>
        </div>
      </div>

      <LoadStatus {...page} />
      <div className="card p-4 nudge-blue text-sm" data-testid="rewards-preview-note">
        NugPoints have no cash value. They can't be exchanged for money, vouchers or discounts.
      </div>

      <div className="grid md:grid-cols-3 gap-5" data-testid="rewards-catalog">
        {state.catalog.map(r => {
          const canAfford = (user?.nug_points ?? 0) >= r.points;
          return (
            <div key={r.id} className="card p-5">
              <div className="w-full h-24 rounded-xl flex items-center justify-center text-white text-2xl font-bold" style={{background: COLOR[r.color]}}>
                <Award size={34} aria-hidden="true"/>
              </div>
              <div className="text-lg font-semibold mt-3">{r.title}</div>
              <div className="text-sm text-[var(--ink-soft)]">{r.about}</div>
              <div className="text-sm mt-1" style={{color:'var(--text-bad)'}}><b>{r.points}</b> NugPoints</div>
              <button data-testid={`redeem-${r.id}`} onClick={()=>redeem(r)} disabled={r.owned || !canAfford || busy} className={`pill-btn ${canAfford && !r.owned?'btn-primary':'btn-ghost'} mt-4 w-full`}>
                {r.owned ? "Unlocked" : canAfford ? "Unlock" : `Need ${r.points - (user?.nug_points ?? 0)} more`}
              </button>
            </div>
          );
        })}
      </div>

      <div className="card p-6" data-testid="rewards-history">
        <div className="flex items-center gap-2 mb-3"><History size={18}/><div className="text-lg font-semibold">Activity</div></div>
        {page.data && state.history.length===0 && <div className="text-sm text-[var(--ink-soft)]">No activity yet. Save toward a goal to earn NugPoints.</div>}
        {state.history.map(h => (
          <div key={h.id} className="py-2 border-b border-[var(--border)] flex items-center justify-between">
            <div>
              <div className="text-sm font-semibold">{moneyText(h.note)}</div>
              <div className="text-xs text-[var(--ink-soft)]">{new Date(h.at).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" })}</div>
            </div>
            <div className={`font-bold ${h.points >= 0 ? 'text-[var(--text-good)]' : 'text-[var(--text-bad)]'}`}>{h.points >= 0 ? '+' : ''}{h.points}</div>
          </div>
        ))}
      </div>
    </div>
  );
}
