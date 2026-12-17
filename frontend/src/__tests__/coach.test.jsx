/**
 * AI Coach page reliability: history-load failures never blank the page, the
 * "coach is thinking…" indicator always clears, and failures show a friendly message.
 */
import React, { act } from "react";
import { createRoot } from "react-dom/client";

jest.mock("@/lib/api", () => ({ api: { get: jest.fn(), post: jest.fn() } }));
jest.mock("react-router-dom", () => ({ useNavigate: () => jest.fn() }));

const { api } = require("@/lib/api");
const { default: Coach, COACH_TIMEOUT_MS, COACH_ERROR_TEXT } = require("@/pages/Coach");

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
  ["network failure", Object.assign(new Error("Network Error"), { code: "ERR_NETWORK" })],
  ["client timeout", Object.assign(new Error("timeout of 120000ms exceeded"), { code: "ECONNABORTED" })],
  ["server error", Object.assign(new Error("Request failed"), { response: { status: 500, data: { detail: "Traceback (most recent call last)" } } })],
])("%s: friendly message, indicator cleared, no internal details", async (_name, err) => {
  mockGets({ history: () => Promise.resolve({ data: [] }) });
  api.post.mockRejectedValueOnce(err);
  await render();
  await typeAndSend("Help?");
  expect(text()).toContain(COACH_ERROR_TEXT);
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
