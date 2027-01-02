import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, apiErrorMessage } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { moneyText } from "@/lib/currency";
import { attempt } from "@/lib/useLoad";
import CoachConsent from "@/components/CoachConsent";
import { Send, Bot, User, Sparkles } from "lucide-react";

const SESSION_KEY = "nugvio_coach_session";

const STATIC_SUGGESTIONS = [
  "What's my biggest money problem right now?",
  "How's my financial health looking?",
  "What should I do first this month?",
];

// Same limit as COACH_MAX_CHARS in backend/server.py.
export const COACH_MAX_CHARS = 1000;
export const COACH_TIMEOUT_MS = 120000;
export const COACH_ERROR_TEXT =
  "I'm having trouble connecting to your AI Coach right now. Your financial data is safe. Please try again in a moment.";
export const COACH_TIMEOUT_TEXT =
  "Your AI Coach is taking too long to answer. Your financial data is safe. Please try again in a moment.";
export const COACH_EMPTY_TEXT =
  "I couldn't put an answer together that time. Please try asking again.";

// Error kinds the backend marks as worth retrying (provider busy, timed out or unreachable).
const RETRYABLE = new Set(["rate_limited", "unavailable", "network", "timeout", "empty", "truncated"]);

// One id per question (8-64 of [A-Za-z0-9_-], as the backend requires). "Try again" resends the
// same id, so the server replays an answer that finished late, or retries a failure in place,
// instead of answering (and counting) the same question twice.
export const newRequestId = () =>
  "r" + Date.now().toString(36) + Math.random().toString(36).slice(2, 12).padEnd(10, "0");

export default function Coach() {
  const nav = useNavigate();
  const { user, setUser } = useAuth();
  const stopSharing = async () => {
    const me = await attempt(() => api.patch("/me", { coach_ok: false }), "Couldn't save that. Please try again.");
    if (me) setUser(me);
  };
  const [msgs, setMsgs] = useState([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [sid] = useState(() => {
    let s = localStorage.getItem(SESSION_KEY);
    // The backend only accepts 1-100 of these characters; replace anything else with a fresh id.
    if (!s || !/^[A-Za-z0-9_-]{1,100}$/.test(s)) { s = "s-" + Math.random().toString(36).slice(2, 10); localStorage.setItem(SESSION_KEY, s); }
    return s;
  });
  const scrollRef = useRef(null);
  const [suggestions, setSuggestions] = useState(STATIC_SUGGESTIONS);

  useEffect(() => { (async () => {
    try {
      const { data } = await api.get("/action-center");
      const dynamic = data.insights
        .filter(i => i.severity === "high" || i.severity === "medium")
        .slice(0, 3)
        .map(i => `Help me with this: ${i.title}`);
      if (dynamic.length) setSuggestions([...dynamic, ...STATIC_SUGGESTIONS.slice(0, 2)]);
    } catch {}
  })(); }, []);

  useEffect(() => { (async () => {
    // If history can't load, keep the page usable: the user can still start chatting.
    try {
      const { data } = await api.get(`/coach/history?session_id=${sid}`);
      if (Array.isArray(data)) setMsgs(data);
    } catch {}
  })(); }, [sid]);

  useEffect(() => { if (scrollRef.current) scrollRef.current.scrollTop = scrollRef.current.scrollHeight; }, [msgs, busy]);

  // retryOf: the failed message being retried ({ id, retry: { text, requestId } }), if any.
  const send = async (textArg, retryOf) => {
    const text = (retryOf ? retryOf.retry.text : (textArg ?? input)).trim();
    if (!text || busy) return;
    const requestId = retryOf ? retryOf.retry.requestId : newRequestId();
    const retry = { text, requestId };
    if (retryOf) {
      // Same question again: drop the old failure bubble, don't repeat the question.
      setMsgs(m => m.filter(x => x.id !== retryOf.id));
    } else {
      setInput("");
      setMsgs(m => [...m, { id: 'u'+Date.now(), role: 'user', text }]);
    }
    setBusy(true);
    try {
      // Coach-only timeout, above the backend's own Gemini timeout, so a stalled request
      // always ends in the error path below instead of "thinking…" forever.
      const { data } = await api.post("/coach/chat", { session_id: sid, text, request_id: requestId },
                                      { timeout: COACH_TIMEOUT_MS });
      const reply = typeof data?.reply === "string" ? data.reply.trim() : "";
      if (!reply) {
        // An empty answer is a failure, not a reply.
        setMsgs(m => [...m, { id: 'e'+Date.now(), role: 'coach', text: COACH_EMPTY_TEXT, error: "empty", retry }]);
      } else if (data.error) {
        // The backend answered with a classified failure (e.g. AI provider busy or misconfigured).
        setMsgs(m => [...m, { id: 'e'+Date.now(), role: 'coach', text: reply, error: data.error,
                              retry: RETRYABLE.has(data.error) ? retry : undefined }]);
      } else {
        setMsgs(m => [...m, { id: 'c'+Date.now(), role: 'coach', text: reply,
                              actions: Array.isArray(data.actions) ? data.actions : [] }]);
      }
    } catch (err) {
      // 401s are handled globally (logout). The daily allowance (429), "still being answered"
      // (409) and "busy" (503) carry a user-facing reason; anything else gets generic text.
      const status = err?.response?.status;
      const detail = err?.response?.data?.detail;
      const timedOut = err?.code === "ECONNABORTED" || err?.code === "ETIMEDOUT";
      if ((status === 429 || status === 409 || status === 503) && typeof detail === "string" && detail) {
        setMsgs(m => [...m, { id: 'e'+Date.now(), role: 'coach',
                              error: status === 429 ? "limit" : status === 409 ? "in_progress" : "busy",
                              text: detail, retry: status === 429 ? undefined : retry }]);
      } else if (status === 422) {
        // The message itself was refused, so sending it again can't help: say why instead.
        setMsgs(m => [...m, { id: 'e'+Date.now(), role: 'coach', error: "invalid",
                              text: text.length > COACH_MAX_CHARS
                                ? `Please keep messages under ${COACH_MAX_CHARS.toLocaleString("en-IN")} characters.`
                                : apiErrorMessage(err, "I couldn't read that message. Please rephrase it.") }]);
      } else {
        setMsgs(m => [...m, { id: 'e'+Date.now(), role: 'coach', error: timedOut ? "timeout" : "request",
                              text: timedOut ? COACH_TIMEOUT_TEXT : COACH_ERROR_TEXT, retry }]);
      }
    } finally { setBusy(false); }
  };

  return (
    <div className="space-y-6 h-[calc(100vh-4rem)] flex flex-col">
      <div className="flex flex-wrap items-end justify-between gap-2 shrink-0">
        <div>
          <h1 className="text-4xl font-bold">AI Coach</h1>
          <p className="text-[var(--ink-soft)] mt-1">A smart friend, on tap. No jargon. No hype.</p>
          <p className="text-xs text-[var(--ink-soft)] mt-1" data-testid="coach-privacy-note">
            To answer, your question, recent chat and a summary of your finances are sent to Google Gemini (never your email or password). Please don't type card numbers, PINs or OTPs.
            {user?.coach_ok_at && <> <button type="button" onClick={stopSharing} className="underline font-semibold" data-testid="coach-stop">Stop sharing with Google</button></>}
          </p>
        </div>
        <div className="chip tint-blue" data-testid="coach-context-chip">
          <Sparkles size={13} color="#2563EB" /> <span className="font-semibold text-[var(--text-link)]">Sees your live numbers</span>
        </div>
      </div>

      {user && !user.coach_ok_at ? <CoachConsent /> : <>
      <div ref={scrollRef} aria-live="polite" className="card flex-1 overflow-y-auto p-4 md:p-6 space-y-4" data-testid="coach-messages">
        {msgs.length === 0 && (
          <div className="text-center text-[var(--ink-soft)] py-10">
            <Bot size={40} className="mx-auto mb-3" color="#2563EB"/>
            <div className="font-hand text-2xl" style={{color:'var(--text-bad)'}}>ask me anything about money</div>
            <div className="text-xs text-[var(--ink-soft)] mt-1">I can see your budgets, debts, goals and investments — so I'll answer with your real numbers.</div>
            <div className="mt-6 flex flex-wrap gap-2 justify-center">
              {suggestions.map((s,i) => (
                <button key={i} onClick={()=>send(s)} className="pill-btn btn-ghost text-sm" data-testid={`coach-suggestion-${i}`}>{moneyText(s)}</button>
              ))}
            </div>
          </div>
        )}
        {msgs.map(m => (
          <div key={m.id} className={`flex gap-3 ${m.role==='user' ? 'justify-end' : ''}`}>
            {m.role==='coach' && <div className="p-2 h-9 w-9 rounded-full bg-slate-100 flex items-center justify-center"><Bot size={16} color="#2563EB"/></div>}
            <div className={`max-w-[70%] p-4 rounded-2xl ${m.role==='user' ? 'bg-[var(--ink)] text-white rounded-br-sm' : 'bg-slate-50 border-l-4 border-[var(--orange)] rounded-bl-sm'}`}>
              <div className="text-sm whitespace-pre-wrap leading-relaxed" data-testid={m.error ? "coach-error" : undefined}>{moneyText(m.text)}</div>
              {m.role==='coach' && m.error && m.retry && (
                <div className="mt-3">
                  <button data-testid="coach-retry" disabled={busy} onClick={()=>send(undefined, m)} className="pill-btn btn-ghost text-xs">
                    Try again
                  </button>
                </div>
              )}
              {m.role==='coach' && m.actions?.length > 0 && (
                <div className="mt-3 flex flex-wrap gap-2">
                  {m.actions.map((a, i) => (
                    <button key={i} data-testid={`coach-action-${i}`} onClick={()=>nav(a.route)} className="pill-btn btn-primary text-xs">
                      {moneyText(a.label)} →
                    </button>
                  ))}
                </div>
              )}
            </div>
            {m.role==='user' && <div className="p-2 h-9 w-9 rounded-full bg-slate-100 flex items-center justify-center"><User size={16}/></div>}
          </div>
        ))}
        {busy && <div className="text-sm text-[var(--ink-soft)] flex items-center gap-2"><Bot size={14}/> coach is thinking…</div>}
      </div>

      <form onSubmit={(e)=>{e.preventDefault(); send();}} className="card p-3 flex gap-2 shrink-0" data-testid="coach-form">
        <input data-testid="coach-input" aria-label="Your message to the AI Coach" maxLength={COACH_MAX_CHARS} className="input flex-1" placeholder="Ask about money…" value={input} onChange={e=>setInput(e.target.value)} />
        <button data-testid="coach-send" disabled={busy} className="pill-btn btn-primary flex items-center gap-2"><Send size={16}/> Send</button>
      </form>
      </>}
    </div>
  );
}
