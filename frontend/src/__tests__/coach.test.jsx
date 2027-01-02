/**
 * AI Coach page reliability: history-load failures never blank the page, the
 * "coach is thinking…" indicator always clears, and failures show a friendly message.
 */
import React, { act } from "react";
import { createRoot } from "react-dom/client";

jest.mock("@/lib/api", () => ({ ...jest.requireActual("@/lib/api"), api: { get: jest.fn(), post: jest.fn(), patch: jest.fn() } }));
jest.mock("react-router-dom", () => ({ useNavigate: () => jest.fn() }));

const { api } = require("@/lib/api");
const { default: Coach, COACH_TIMEOUT_MS, COACH_ERROR_TEXT, COACH_TIMEOUT_TEXT, COACH_EMPTY_TEXT, newRequestId } = require("@/pages/Coach");

let mockUser = { name: "Asha", coach_ok_at: "2027-01-01" };
const mockSetUser = jest.fn();
jest.mock("@/lib/auth", () => ({ useAuth: () => ({ user: mockUser, setUser: mockSetUser }) }));

let container, root;
beforeEach(() => {
  container = document.createElement("div"); document.body.appendChild(container);
  root = createRoot(container); localStorage.clear(); jest.clearAllMocks();
  global.IS_REACT_ACT_ENVIRONMENT = true;
});
afterEach(() => { act(() => root.unmount()); container.remove(); });

// GET /action-center and GET /coach/history, configurable per test.
function mockGets({ history }) {
  api.get.mockImplementation((url) => {
    if (url.startsWith("/action-center")) return Promise.resolve({ data: { insights: [] } });
    if (url.startsWith("/coach/history")) return history();
    return Promise.reject(new Error("unexpected " + url));
  });
}
async function render() { await act(async () => { root.render(<Coach />); }); }
const text = () => container.textContent;
const $ = (id) => container.querySelector(`[data-testid="${id}"]`);
async function typeAndSend(value) {
  const input = $("coach-input");
  Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set.call(input, value);
  await act(async () => { input.dispatchEvent(new Event("input", { bubbles: true })); });
  await act(async () => { $("coach-form").dispatchEvent(new Event("submit", { bubbles: true, cancelable: true })); });
}
function deferred() { let resolve, reject; const p = new Promise((a, b) => { resolve = a; reject = b; }); return { p, resolve, reject }; }

test("history load failure keeps the page usable and a new conversation can start", async () => {
  mockGets({ history: () => Promise.reject(new Error("Network Error")) });
  api.post.mockResolvedValueOnce({ data: { reply: "Start with a budget.", actions: [] } });
  await render();
  expect($("coach-messages")).not.toBeNull();
  expect(text()).toContain("ask me anything about money");   // empty state with suggestions
  expect($("coach-send").disabled).toBe(false);
  await typeAndSend("Where do I start?");
  expect(text()).toContain("Where do I start?");
  expect(text()).toContain("Start with a budget.");
});

test("a non-array history response does not crash the page", async () => {
  mockGets({ history: () => Promise.resolve({ data: { detail: "oops" } }) });
  await render();
  expect($("coach-input")).not.toBeNull();
  expect(text()).toContain("ask me anything about money");
});

test("existing history is still displayed", async () => {
  mockGets({ history: () => Promise.resolve({ data: [
    { id: "1", role: "user", text: "Old question" },
    { id: "2", role: "coach", text: "Old answer", actions: [{ label: "Open goals", route: "/app/goals" }] },
  ] }) });
  await render();
  expect(text()).toContain("Old question");
  expect(text()).toContain("Old answer");
  expect($("coach-action-0").textContent).toContain("Open goals");
});

test("thinking indicator shows while waiting and clears after a reply", async () => {
  mockGets({ history: () => Promise.resolve({ data: [] }) });
  const d = deferred();
  api.post.mockReturnValueOnce(d.p);
  await render();
  await typeAndSend("How am I doing?");
  expect(text()).toContain("coach is thinking…");
  expect($("coach-send").disabled).toBe(true);
  await act(async () => { d.resolve({ data: { reply: "Pretty well.", actions: [] } }); });
  expect(text()).toContain("Pretty well.");
  expect(text()).not.toContain("coach is thinking…");
  expect($("coach-send").disabled).toBe(false);
});

test.each([
  ["network failure", Object.assign(new Error("Network Error"), { code: "ERR_NETWORK" }), () => COACH_ERROR_TEXT],
  ["client timeout", Object.assign(new Error("timeout of 120000ms exceeded"), { code: "ECONNABORTED" }), () => COACH_TIMEOUT_TEXT],
  ["server error", Object.assign(new Error("Request failed"), { response: { status: 500, data: { detail: "Traceback (most recent call last)" } } }), () => COACH_ERROR_TEXT],
])("%s: friendly message, indicator cleared, no internal details", async (_name, err, expected) => {
  mockGets({ history: () => Promise.resolve({ data: [] }) });
  api.post.mockRejectedValueOnce(err);
  await render();
  await typeAndSend("Help?");
  expect(text()).toContain(expected());
  expect($("coach-error")).not.toBeNull();
  expect($("coach-retry")).not.toBeNull();
  expect(text()).not.toContain("coach is thinking…");
  expect(text()).not.toContain("Traceback");
  expect($("coach-send").disabled).toBe(false);
  expect(text()).toContain("Help?");                 // the user's message is kept
});

test("the chat request (only) carries the Coach timeout", async () => {
  mockGets({ history: () => Promise.resolve({ data: [] }) });
  api.post.mockResolvedValueOnce({ data: { reply: "ok", actions: [] } });
  await render();
  await typeAndSend("Hi");
  expect(COACH_TIMEOUT_MS).toBe(120000);
  expect(api.post).toHaveBeenCalledWith("/coach/chat", expect.objectContaining({ text: "Hi" }), { timeout: 120000 });
  for (const call of api.get.mock.calls) expect(call.length).toBe(1);   // GETs unchanged: no per-request options
});

test.each([
  ["empty string", { reply: "", actions: [] }],
  ["whitespace", { reply: "   ", actions: [] }],
  ["missing reply", { actions: [] }],
  ["no body", undefined],
])("an empty reply (%s) is shown as an error, not as an answer", async (_name, data) => {
  mockGets({ history: () => Promise.resolve({ data: [] }) });
  api.post.mockResolvedValueOnce({ data });
  await render();
  await typeAndSend("How am I doing?");
  expect($("coach-error").textContent).toBe(COACH_EMPTY_TEXT);
  expect(text()).not.toContain("coach is thinking…");
  expect($("coach-send").disabled).toBe(false);
});

test("a classified backend failure is shown as an error and can be retried", async () => {
  mockGets({ history: () => Promise.resolve({ data: [] }) });
  api.post
    .mockResolvedValueOnce({ data: { reply: "I'm getting too many questions right now.", actions: [], error: "rate_limited" } })
    .mockResolvedValueOnce({ data: { reply: "Your surplus is ₹36,000.", actions: [] } });
  await render();
  await typeAndSend("Analyze my numbers");
  expect($("coach-error").textContent).toContain("too many questions");
  await act(async () => { $("coach-retry").click(); });
  expect(api.post).toHaveBeenLastCalledWith("/coach/chat", expect.objectContaining({ text: "Analyze my numbers" }), { timeout: 120000 });
  expect(text()).toContain("Your surplus is ₹36,000.");
});

test("a setup failure is shown without a retry button", async () => {
  mockGets({ history: () => Promise.resolve({ data: [] }) });
  api.post.mockResolvedValueOnce({ data: { reply: "AI Coach isn't available right now because of a setup problem.", actions: [], error: "config" } });
  await render();
  await typeAndSend("Hi");
  expect($("coach-error")).not.toBeNull();
  expect($("coach-retry")).toBeNull();
});

test("stored failure replies from history render as errors", async () => {
  mockGets({ history: () => Promise.resolve({ data: [
    { id: "1", role: "user", text: "Q" },
    { id: "2", role: "coach", text: "My brain is offline for a moment.", actions: [], error: "unavailable" },
  ] }) });
  await render();
  expect($("coach-error").textContent).toContain("offline");
});

test("the daily-allowance 429 shows the server's reason and offers no retry", async () => {
  mockGets({ history: () => Promise.resolve({ data: [] }) });
  const detail = "You've used today's 5 AI Coach messages. They reset at midnight (IST).";
  api.post.mockRejectedValueOnce(Object.assign(new Error("Request failed"), { response: { status: 429, data: { detail } } }));
  await render();
  await typeAndSend("One more?");
  expect($("coach-error").textContent).toBe(detail);
  expect($("coach-retry")).toBeNull();
  expect($("coach-send").disabled).toBe(false);
});

test("a busy 503 shows the server's reason and can be retried", async () => {
  mockGets({ history: () => Promise.resolve({ data: [] }) });
  const detail = "AI Coach is busy right now. Please try again in a moment.";
  api.post.mockRejectedValueOnce(Object.assign(new Error("Request failed"), { response: { status: 503, data: { detail } } }));
  await render();
  await typeAndSend("Hello?");
  expect($("coach-error").textContent).toBe(detail);
  expect($("coach-retry")).not.toBeNull();
});

test("a 429 without a string detail falls back to the generic message", async () => {
  mockGets({ history: () => Promise.resolve({ data: [] }) });
  api.post.mockRejectedValueOnce(Object.assign(new Error("Request failed"), { response: { status: 429, data: { detail: [{ msg: "x" }] } } }));
  await render();
  await typeAndSend("Hm?");
  expect($("coach-error").textContent).toBe(COACH_ERROR_TEXT);
});

// ---------- one answer per question (request_id) ----------
const ID_PATTERN = /^[A-Za-z0-9_-]{8,64}$/;
const sentIds = () => api.post.mock.calls.map(c => c[1].request_id);
const count = (needle) => text().split(needle).length - 1;

test("request ids match the backend's format and are unique", () => {
  const ids = new Set(Array.from({ length: 200 }, newRequestId));
  expect(ids.size).toBe(200);
  for (const id of ids) expect(id).toMatch(ID_PATTERN);
});

test("each new question gets its own request id", async () => {
  mockGets({ history: () => Promise.resolve({ data: [] }) });
  api.post.mockResolvedValue({ data: { reply: "ok", actions: [] } });
  await render();
  await typeAndSend("First?");
  await typeAndSend("Second?");
  const [a, b] = sentIds();
  expect(a).toMatch(ID_PATTERN);
  expect(b).toMatch(ID_PATTERN);
  expect(a).not.toBe(b);
});

test("Try again after a browser timeout resends the same request id without repeating the question", async () => {
  mockGets({ history: () => Promise.resolve({ data: [] }) });
  api.post
    .mockRejectedValueOnce(Object.assign(new Error("timeout of 120000ms exceeded"), { code: "ECONNABORTED" }))
    .mockResolvedValueOnce({ data: { reply: "The late answer.", actions: [], replayed: true } });
  await render();
  await typeAndSend("Analyze my numbers");
  expect(text()).toContain(COACH_TIMEOUT_TEXT);
  await act(async () => { $("coach-retry").click(); });
  const [first, second] = sentIds();
  expect(second).toBe(first);
  expect(count("Analyze my numbers")).toBe(1);        // question shown once
  expect(text()).not.toContain(COACH_TIMEOUT_TEXT);   // failure bubble replaced by the answer
  expect(text()).toContain("The late answer.");
});

test("a 409 'still being answered' keeps the question and can be retried with the same id", async () => {
  mockGets({ history: () => Promise.resolve({ data: [] }) });
  const detail = "This question is still being answered. Please wait a moment, then tap Try again.";
  api.post
    .mockRejectedValueOnce(Object.assign(new Error("Request failed"), { response: { status: 409, data: { detail } } }))
    .mockResolvedValueOnce({ data: { reply: "Done now.", actions: [] } });
  await render();
  await typeAndSend("Slow one");
  expect($("coach-error").textContent).toBe(detail);
  expect(text()).toContain("Slow one");
  await act(async () => { $("coach-retry").click(); });
  const [first, second] = sentIds();
  expect(second).toBe(first);
  expect(text()).toContain("Done now.");
  expect(count("Slow one")).toBe(1);
});

test("the send button is disabled while a question is in flight", async () => {
  mockGets({ history: () => Promise.resolve({ data: [] }) });
  const d = deferred();
  api.post.mockReturnValueOnce(d.p);
  await render();
  await typeAndSend("Once");
  await typeAndSend("Twice?");                         // ignored while busy
  expect(api.post).toHaveBeenCalledTimes(1);
  await act(async () => { d.resolve({ data: { reply: "ok", actions: [] } }); });
});

test("a cut-off (truncated) reply shows the partial text as an error with Try again, then the full answer", async () => {
  mockGets({ history: () => Promise.resolve({ data: [] }) });
  const partial = "Your surplus is ₹36,000 and\n\n(My answer got cut off before I could finish — tap Try again for the full answer.)";
  api.post
    .mockResolvedValueOnce({ data: { reply: partial, actions: [], error: "truncated" } })
    .mockResolvedValueOnce({ data: { reply: "Your surplus is ₹36,000 and your savings rate is 60%.", actions: [] } });
  await render();
  await typeAndSend("Analyze my numbers");
  expect($("coach-error").textContent).toContain("got cut off");
  expect($("coach-retry")).not.toBeNull();
  await act(async () => { $("coach-retry").click(); });
  expect(api.post.mock.calls[1][1].request_id).toBe(api.post.mock.calls[0][1].request_id);
  expect($("coach-error")).toBeNull();
  expect(text()).toContain("your savings rate is 60%.");
});

test("the privacy note names the AI provider and the input is capped", async () => {
  mockGets({ history: () => Promise.resolve({ data: [] }) });
  await render();
  expect($("coach-privacy-note").textContent).toContain("Google Gemini");
  expect($("coach-input").maxLength).toBe(1000);
});

test("a 422 explains the problem and offers no pointless retry", async () => {
  mockGets({ history: () => Promise.resolve({ data: [] }) });
  api.post.mockRejectedValueOnce(Object.assign(new Error("x"), { response: { status: 422, data: { detail: [{ loc: ["body", "text"], msg: "String should have at most 1000 characters" }] } } }));
  await render();
  await typeAndSend("hello there");
  expect($("coach-error").textContent).toContain("at most 1000 characters");
  expect($("coach-retry")).toBeNull();
  await typeAndSend("x".repeat(1001));
  expect(api.post).toHaveBeenCalledTimes(2);
});

test("an unusable saved session id is replaced", async () => {
  localStorage.setItem("nugvio_coach_session", "bad id!");
  mockGets({ history: () => Promise.resolve({ data: [] }) });
  await render();
  expect(localStorage.getItem("nugvio_coach_session")).toMatch(/^s-[a-z0-9]+$/);
});

// ---------- agreeing to Google Gemini ----------

test("the Coach asks once before anything is sent, and sharing can be stopped", async () => {
  mockGets({ history: () => Promise.resolve({ data: [] }) });
  mockUser = { name: "Asha" };
  await render();
  expect($("coach-form")).toBeNull();
  expect($("consent-agree").disabled).toBe(true);
  await act(async () => { $("consent-adult").click(); });
  expect($("consent-agree").disabled).toBe(true);
  await act(async () => { $("consent-share").click(); });
  api.patch.mockResolvedValueOnce({ data: { name: "Asha", coach_ok_at: "now" } });
  await act(async () => { $("consent-agree").click(); });
  expect(api.patch).toHaveBeenCalledWith("/me", { coach_ok: true });
  expect(mockSetUser).toHaveBeenCalledWith({ name: "Asha", coach_ok_at: "now" });
  mockUser = { name: "Asha", coach_ok_at: "now" };
  await render();
  expect($("coach-form")).not.toBeNull();
  api.patch.mockResolvedValueOnce({ data: { name: "Asha" } });
  await act(async () => { $("coach-stop").click(); });
  expect(api.patch).toHaveBeenLastCalledWith("/me", { coach_ok: false });
});
