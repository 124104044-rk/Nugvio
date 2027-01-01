import { useState } from "react";
import { api } from "@/lib/api";
import { attempt, useLoad } from "@/lib/useLoad";
import LoadStatus from "@/components/LoadStatus";
import { toast } from "sonner";
import { Flame, Star, CheckCircle2, X } from "lucide-react";
import { useAuth } from "@/lib/auth";

export default function Learn() {
  const { user, refresh } = useAuth();
  const page = useLoad("/lessons");
  const data = page.data || { lessons: [], total_xp: 0 };
  const [active, setActive] = useState(null); // lesson
  const [answer, setAnswer] = useState(null);
  const [phase, setPhase] = useState("read"); // read | quiz | done
  const [result, setResult] = useState(null); // { correct, points } after the quiz
  const [busy, setBusy] = useState(false);

  const start = (l) => { setActive(l); setPhase("read"); setAnswer(null); };
  const submitQuiz = async () => {
    if (answer === null) return;
    const correct = active.quiz[0].answer === answer;
    setBusy(true);
    const data = await attempt(() => api.post("/lessons/complete", { lesson_id: active.id, score: correct ? 100 : 40 }), "Couldn't save your result. Please try again.");
    setBusy(false);
    if (!data) return; // stay on the quiz so it can be sent again
    if (data.earned_points) toast.success(`+${data.earned_points} NugPoints`);
    setResult({ correct, points: data.earned_points || 0 });
    setPhase("done");
    page.reload(); refresh();
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-4xl font-bold">Learn</h1>
          <p className="text-[var(--ink-soft)] mt-1">Bite-sized money lessons. Ace the quiz, earn NugPoints.</p>
        </div>
        <div className="flex gap-3">
          <div className="chip"><Star size={14} color="#F97316"/> <b>{data.total_xp}</b> XP</div>
          <div className="chip"><Flame size={14} color="#F43F5E"/> {user?.streak_days ?? 0} day streak</div>
        </div>
      </div>

      <LoadStatus {...page} />
      <div className="grid md:grid-cols-3 gap-4">
        {data.lessons.map((l, i) => (
          <div key={l.id} className="card p-5 animate-slide" style={{animationDelay:`${i*30}ms`}} data-testid={`lesson-card-${l.id}`}>
            <div className="flex items-center justify-between">
              <div className="chip">{l.minutes} min · {l.xp} XP</div>
              {l.completed && <span className="chip" style={{background:'#DCFCE7', color:'#166534', borderColor:'#BBF7D0'}}><CheckCircle2 size={12}/> Done</span>}
            </div>
            <div className="text-lg font-semibold mt-3">{l.title}</div>
            <div className="text-sm text-[var(--ink-soft)] mt-1 line-clamp-2">{l.body.slice(0, 90)}…</div>
            <button data-testid={`lesson-open-${l.id}`} onClick={()=>start(l)} className="pill-btn btn-ghost text-sm mt-4">{l.completed ? "Review" : "Start →"}</button>
          </div>
        ))}
      </div>

      {active && (
        <div className="fixed inset-0 bg-black/40 z-50 flex items-center justify-center p-4" onClick={()=>setActive(null)}>
          <div role="dialog" aria-modal="true" aria-label={active.title} className="card p-5 md:p-8 max-w-xl w-full max-h-[90vh] overflow-y-auto bg-white" onClick={e=>e.stopPropagation()} data-testid="lesson-modal">
            <div className="flex items-center justify-between mb-4">
              <div className="chip">{active.minutes} min · {active.xp} XP</div>
              <button aria-label="Close lesson" onClick={()=>setActive(null)} className="p-2 hover:bg-slate-100 rounded-full"><X size={18}/></button>
            </div>
            <h2 className="text-2xl font-bold">{active.title}</h2>

            {phase === "read" && (
              <>
                <p className="text-[var(--ink)] mt-3 leading-relaxed">{active.body}</p>
                <button data-testid="lesson-to-quiz" onClick={()=>setPhase("quiz")} className="pill-btn btn-primary mt-6">Take the quiz →</button>
              </>
            )}

            {phase === "quiz" && (
              <>
                <div className="text-lg font-semibold mt-3">{active.quiz[0].q}</div>
                <div className="space-y-2 mt-3">
                  {active.quiz[0].options.map((o, i) => (
                    <button key={i} aria-pressed={answer===i} onClick={()=>setAnswer(i)} className={`w-full text-left p-3 rounded-xl border ${answer===i ? 'border-[var(--blue)] bg-slate-100' : 'border-[var(--border)] bg-white hover:bg-slate-50'}`} data-testid={`quiz-opt-${i}`}>
                      {o}
                    </button>
                  ))}
                </div>
                <button data-testid="quiz-submit" onClick={submitQuiz} disabled={answer === null || busy} className="pill-btn btn-orange mt-6 disabled:opacity-50">Submit</button>
              </>
            )}

            {phase === "done" && (
              <div className="text-center mt-4">
                <div className="text-5xl" aria-hidden="true">{result?.correct ? "🎉" : "📘"}</div>
                <div className="text-xl font-bold mt-2">{result?.correct ? "Correct! Lesson complete" : "Not quite, but lesson complete"}</div>
                {!result?.correct && <div className="text-sm mt-2">The answer is: <b>{active.quiz[0].options[active.quiz[0].answer]}</b></div>}
                <div className="text-sm text-[var(--ink-soft)] mt-1" data-testid="lesson-points">{result?.points ? `+${result.points} NugPoints added to your wallet.` : "You've already earned the points for this lesson."}</div>
                <button onClick={()=>setActive(null)} className="pill-btn btn-primary mt-6">Close</button>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
