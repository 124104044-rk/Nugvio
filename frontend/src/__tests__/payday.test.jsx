/** Retry protection, the payday answer, the first-time form, and honest empty states. */
import React, { act } from "react";
import { createRoot } from "react-dom/client";

jest.mock("@/lib/api", () => {
  const actual = jest.requireActual("@/lib/api");
  return { ...actual, api: { get: jest.fn(), post: jest.fn(), delete: jest.fn(), patch: jest.fn() } };
});
const mockSetUser = jest.fn();
jest.mock("@/lib/auth", () => ({ useAuth: () => ({ user: { name: "Asha Test", nug_points: 600 }, refresh: jest.fn(), setUser: mockSetUser }) }));
jest.mock("react-router-dom", () => ({ Link: ({ children, to, ...p }) => <a href={to} {...p}>{children}</a> }));
jest.mock("sonner", () => ({ toast: { success: jest.fn(), error: jest.fn(), info: jest.fn() } }));
jest.mock("recharts", () => new Proxy({}, { get: () => ({ children }) => <div>{children}</div> }));

const { api } = require("@/lib/api");
const { toast } = require("sonner");
const { postOnce } = require("@/lib/postOnce");
const { daysFromToday } = require("@/lib/dates");
const PaydayCard = require("@/components/PaydayCard").default;
const Dashboard = require("@/pages/Dashboard").default;
const ActionCenter = require("@/pages/ActionCenter").default;
const Goals = require("@/pages/Goals").default;
const Debts = require("@/pages/Debts").default;
const Rewards = require("@/pages/Rewards").default;
const Recap = require("@/pages/Recap").default;
const Emergency = require("@/pages/Emergency").default;
const NetWorth = require("@/pages/NetWorth").default;
const Expenses = require("@/pages/Expenses").default;
const Recurring = require("@/pages/Recurring").default;

let container, root;
beforeEach(() => {
  container = document.createElement("div"); document.body.appendChild(container);
  root = createRoot(container); localStorage.clear(); jest.resetAllMocks();
  global.IS_REACT_ACT_ENVIRONMENT = true;
  window.confirm = jest.fn(() => true);
});
afterEach(() => { act(() => root.unmount()); container.remove(); });

const $ = (id) => container.querySelector(`[data-testid="${id}"]`);
const text = () => container.textContent;
const render = (el) => act(async () => { root.render(el); });
const click = (el) => act(async () => { el.click(); });
const type = (el, value) => act(async () => {
  const proto = el.tagName === "SELECT" ? HTMLSelectElement : HTMLInputElement;
  Object.getOwnPropertyDescriptor(proto.prototype, "value").set.call(el, value);
  el.dispatchEvent(new Event(el.tagName === "SELECT" ? "change" : "input", { bubbles: true }));
});
const submit = (form) => act(async () => { form.dispatchEvent(new Event("submit", { bubbles: true, cancelable: true })); });
const serve = (routes) => api.get.mockImplementation((url) => (url in routes ? Promise.resolve({ data: routes[url] }) : Promise.reject(new Error("down"))));
const keys = () => api.post.mock.calls.map((c) => c[2].headers["Idempotency-Key"]);
const failed = (status) => Object.assign(new Error("x"), status ? { response: { status, data: {} } } : {});

// ---------- one action, one id ----------

test("after an unknown result the same action keeps its id; after a definite one it gets a new id", async () => {
  const go = () => postOnce("/expenses", { amount: 20 }).catch(() => {});
  api.post.mockRejectedValueOnce(failed()); await go();        // connection lost: maybe saved
  api.post.mockRejectedValueOnce(failed(503)); await go();     // server trouble: maybe saved
  api.post.mockResolvedValueOnce({ data: {} }); await go();    // saved
  api.post.mockRejectedValueOnce(failed(422)); await go();     // refused
  api.post.mockResolvedValueOnce({ data: {} }); await go();
  const [a, b, c, d, e] = keys();
  expect([a === b, b === c, c === d, d === e]).toEqual([true, true, false, false]);
  expect(keys().every((k) => /^[A-Za-z0-9_-]{8,50}$/.test(k))).toBe(true);
});

test("a double tap sends one request, and a different amount is a different action", async () => {
  let answer;
  api.post.mockReturnValueOnce(new Promise((r) => { answer = r; })).mockResolvedValue({ data: {} });
  const both = [postOnce("/goals/g/contribute", { amount: 5 }), postOnce("/goals/g/contribute", { amount: 5 })];
  await postOnce("/goals/g/contribute", { amount: 6 });
  answer({ data: { ok: 1 } });
  expect((await Promise.all(both)).map((r) => r.data.ok)).toEqual([1, 1]);
  expect(api.post).toHaveBeenCalledTimes(2);
  expect(new Set(keys()).size).toBe(2);
});

test("an id isn't reused the next day", async () => {
  jest.useFakeTimers();
  api.post.mockRejectedValue(failed());
  await postOnce("/debts/d/pay", { amount: 9 }).catch(() => {});
  jest.setSystemTime(Date.now() + 11 * 60 * 1000);
  await postOnce("/debts/d/pay", { amount: 9 }).catch(() => {});
  jest.useRealTimers();
  expect(new Set(keys()).size).toBe(2);
});

const GOAL = { id: "g", title: "Trip", target_amount: 9000, saved_amount: 1000, target_date: "2099-01-01", status: "on_track", required_monthly: 500, committed_monthly: 0, priority: "high", emergency: false, active_months: 2 };
const AUTOPILOT = { goals: [GOAL], sips: [], plan: { needed_monthly: 500, monthly_room: 300, fits: false } };

test("adding to a goal again after a lost answer is not counted twice, and says so", async () => {
  serve({ "/goals-autopilot": AUTOPILOT });
  await render(<Goals />);
  await type($("contrib-input-g"), "500");
  api.post.mockRejectedValueOnce(failed());
  await click($("contrib-btn-g"));
  expect($("contrib-input-g").value).toBe("500");               // still there to try again
  api.post.mockResolvedValueOnce({ data: { earned_points: 5, replayed: true } });
  await click($("contrib-btn-g"));
  expect(keys()[0]).toBe(keys()[1]);
  expect(toast.success).toHaveBeenCalledWith("That was already saved");
});

// ---------- payday ----------

const PAYDAY = { status: "short", needs: [], payday: "2027-02-01", days: 22, income_name: "Salary", income_late: false, balance: 9000, bills: 5500, debt_payments: 0,
  everyday: 6600, daily_average: 300, after_bills: 3500, left: -3100, per_day: 159.09, runs_out: "2027-01-22",
  actions: [{ text: "Keep everyday spending to about ₹159 a day.", route: "/app/budgets", label: "Set a budget" }] };

test("the payday card says how short, from when, and what to do", async () => {
  await render(<PaydayCard data={{ payday: PAYDAY, balance_age_days: 12 }} details />);
  expect($("payday-title").textContent).toBe("Your money may not last until payday");
  expect($("payday-summary").textContent).toContain("₹3,100 short, from around 22 Jan 2027");
  expect($("payday-details").textContent).toContain("Bills due before payday−₹5,500");
  expect($("payday-actions").textContent).toContain("₹159 a day");
  expect($("payday-stale").textContent).toContain("12 days ago");
});

test("the payday card asks for what is missing instead of guessing", async () => {
  await render(<PaydayCard data={{ payday: { status: "unknown", needs: ["payday"], payday: null, actions: [] } }} />);
  expect(text()).toContain("NugVio needs your income and its next date");
  expect($("payday-need-balance")).toBeNull();
  expect(text()).not.toMatch(/₹0|NaN|undefined/);
});

test("without spending history the card says so", async () => {
  await render(<PaydayCard data={{ payday: { ...PAYDAY, status: "bills_covered", everyday: null, left: null, runs_out: undefined, per_day: 159 } }} details />);
  expect($("payday-summary").textContent).toContain("₹3,500 should be left after bills, before everyday spending");
  expect($("payday-details").textContent).toContain("Everyday spendingNot recorded yet");
});

const HOME = {
  "/health-score/breakdown": { overall: null, components: [], missing: ["budgets"], counted: 1, parts: 6, changes: [], actions: [] },
  "/nudges": [], "/goals": [], "/expenses?limit=6": [], "/setup-status": { steps: [], done: 5, total: 5 },
  "/cashflow/predict": { payday: { status: "unknown", needs: ["balance", "payday"], payday: null, actions: [] }, forecast: [], warnings: [], this_month: { has_data: false, spent: 0, received: 0 } },
};

test("a new user gets the short form, and a failed save is retried without doubling anything", async () => {
  serve(HOME);
  await render(<Dashboard />);
  expect($("dash-score").textContent).toBe("–");
  expect($("score-none").textContent).toContain("No score yet");
  expect($("dash-month")).toBeNull();
  await submit($("quick-start"));
  expect(api.post).not.toHaveBeenCalled();                     // nothing filled in
  await type($("qs-balance"), "15000");
  await type($("qs-income"), "40000");
  await submit($("quick-start"));
  expect(toast.error).toHaveBeenLastCalledWith("Add both your income and the next date you get it.");
  await type($("qs-payday"), daysFromToday(12));
  api.post.mockRejectedValueOnce(failed());
  await submit($("quick-start"));
  expect($("qs-balance").value).toBe("15000");
  const answer = { ...HOME["/cashflow/predict"], payday: { ...PAYDAY, status: "enough", left: 7600 } };
  api.post.mockResolvedValueOnce({ data: answer });
  serve({ ...HOME, "/cashflow/predict": answer });
  await submit($("quick-start"));
  expect(api.post.mock.calls[1].slice(0, 2)).toEqual(["/quick-start", { balance: 15000, income: 40000, payday: daysFromToday(12), bills: [] }]);
  expect(keys()[0]).toBe(keys()[1]);
  expect($("payday-title").textContent).toContain("Yes, your money should last");
});

test("the short form can be skipped and stays away", async () => {
  serve(HOME);
  await render(<Dashboard />);
  await click($("qs-skip"));
  expect($("quick-start")).toBeNull();
  expect($("payday-card")).not.toBeNull();
  expect(localStorage.getItem("nugvio_quickstart_skipped")).toBe("1");
});

test("this month's money in and out is on the dashboard once there is any", async () => {
  serve({ ...HOME, "/cashflow/predict": { ...HOME["/cashflow/predict"], this_month: { has_data: true, received: 40000, spent: 12500 } } });
  await render(<Dashboard />);
  expect($("dash-month").textContent).toBe("Received this month₹40,000Spent this month₹12,500Difference so far₹27,500");
});

// ---------- score, recap, rewards ----------

test("the score shows what isn't counted, how it works and why it changed", async () => {
  serve({ "/action-center": { insights: [] }, "/health-score/breakdown": { overall: 54, delta: -4, changes: ["Spending dropped -4 pts"], counted: 5, parts: 6, missing: [], actions: [],
    components: [{ key: "savings", label: "Savings", points: 13, max: 25, pct: 52, counted: true, how: "Money in your goals." }, { key: "investments", label: "Investments", points: 0, max: 10, pct: 0, counted: false, how: "x" }] } });
  await render(<ActionCenter />);
  expect($("score-comp-investments").textContent).toContain("Not counted");
  expect($("score-comp-savings").textContent).toContain("13/25");
  expect($("score-comp-savings").textContent).toContain("Money in your goals.");
  expect($("score-changes").textContent).toContain("Since last week (-4)Spending dropped -4 pts");
});

test("an empty week isn't presented as spending nothing, and missing parts aren't shown as null", async () => {
  serve({ "/recap/weekly": { has_data: false, period: { from: "2027-01-04", to: "2027-01-10" }, saved: 0, spent: 0, spend_delta: 0, goal_progress_pct: null, budget_used_pct: null, streak_days: 0, health_score: null, health_delta: null } });
  await render(<Recap />);
  expect($("recap-empty")).not.toBeNull();
  expect($("recap-goals")).toBeNull();
  expect($("recap-health").textContent).toContain("–");
  const copied = jest.fn().mockResolvedValue();
  Object.assign(navigator, { clipboard: { writeText: copied } });
  await click($("recap-share"));
  expect(copied.mock.calls[0][0]).not.toMatch(/null|undefined|NaN/);
});

test("rewards are badges without cash value", async () => {
  serve({ "/rewards": { points: 600, history: [], catalog: [{ id: "badge-starter", title: "Steady Starter", about: "You began.", points: 300, color: "green", owned: true }, { id: "badge-saver", title: "Smart Saver", about: "Habit.", points: 500, color: "blue", owned: false }] } });
  await render(<Rewards />);
  expect($("rewards-preview-note").textContent).toContain("no cash value");
  expect(text()).not.toMatch(/Amazon|Starbucks|Zomato|voucher is/i);
  expect($("redeem-badge-starter").disabled).toBe(true);
  api.post.mockResolvedValueOnce({ data: { ok: true } });
  await click($("redeem-badge-saver"));
  expect(toast.success).toHaveBeenCalledWith("Badge unlocked: Smart Saver");
});

// ---------- editing ----------

test("a goal can be changed, and the page says if a month can pay for all goals", async () => {
  serve({ "/goals-autopilot": AUTOPILOT });
  await render(<Goals />);
  expect($("goals-plan").textContent).toContain("A usual month leaves about ₹300");
  await click($("goal-edit-g"));
  await type(container.querySelector('[aria-label="New target amount"]'), "8000");
  await type(container.querySelector('[aria-label="Priority"]'), "low");
  api.patch.mockResolvedValueOnce({ data: { ok: true } });
  await submit($("goal-edit-form-g"));
  expect(api.patch).toHaveBeenCalledWith("/goals/g", { title: "Trip", target_amount: 8000, target_date: "2099-01-01", priority: "low", emergency: false });
  expect($("goal-edit-form-g")).toBeNull();
});

test("a debt can be corrected", async () => {
  const debt = { id: "d", name: "Card", balance: 5000, apr: 40, min_payment: 300 };
  serve({ "/debts": [debt], "/debts/strategy?method=avalanche&extra_payment=0": {} });
  await render(<Debts />);
  await click($("debt-edit-d"));
  await type($("debt-edit-form-d").querySelectorAll("input")[1], "4200.5");
  api.patch.mockResolvedValueOnce({ data: { ok: true } });
  await submit($("debt-edit-form-d"));
  expect(api.patch).toHaveBeenCalledWith("/debts/d", { name: "Card", balance: 4200.5, apr: 40, min_payment: 300 });
});

test("the emergency target is remembered", async () => {
  const fund = { has_data: true, gap: 0, coverage_pct: 100, recommended: 1, current: 1, plans: [], goal_id: "g" };
  serve({ "/emergency-fund?months=6": fund, "/emergency-fund?months=3": fund });
  await render(<Emergency />);
  api.patch.mockResolvedValueOnce({ data: { emergency_months: 3 } });
  await click($("ef-months-3"));
  expect(api.patch).toHaveBeenCalledWith("/me", { emergency_months: 3 });
  expect(mockSetUser).toHaveBeenCalledWith({ emergency_months: 3 });
});

test("nothing recorded isn't a net worth of zero", async () => {
  serve({ "/networth": { has_data: false, net_worth: 0, assets: { manual: [], auto: [], total: 0 }, liabilities: { items: [], total: 0 } } });
  await render(<NetWorth />);
  expect($("networth-value").textContent).toBe("–");
});

test("older transactions can be opened, and a yearly fee can be planned", async () => {
  const row = (i) => ({ id: `e${i}`, description: `x${i}`, amount: 1, category: "Food", date: "2026-12-01" });
  const first = Array.from({ length: 200 }, (_, i) => row(i));
  serve({ "/expenses?": first, "/expenses?skip=200": [row(199), row(200)] });
  await render(<Expenses />);
  await click($("expenses-more"));
  expect($("edit-exp-e200")).not.toBeNull();
  expect(container.querySelectorAll('[data-testid^="edit-exp-"]').length).toBe(201);      // the overlapping one isn't repeated
  expect($("expenses-more")).toBeNull();
  serve({ "/recurring": { items: [], monthly_committed: 0 }, "/debts": [] });
  await render(<Recurring />);
  await type($("rec-name"), "College fee"); await type($("rec-amount"), "60000"); await type($("rec-frequency"), "yearly");
  api.post.mockResolvedValueOnce({ data: { id: "r" } });
  await submit($("recurring-form"));
  expect(api.post.mock.calls[0][1]).toMatchObject({ name: "College fee", amount: 60000, frequency: "yearly" });
});
