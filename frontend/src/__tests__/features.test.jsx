/** Everyday flows added on top of the original pages: import, hidden amounts, forecast, account tools. */
import React, { act } from "react";
import { createRoot } from "react-dom/client";

jest.mock("@/lib/api", () => {
  const actual = jest.requireActual("@/lib/api");
  return { ...actual, api: { get: jest.fn(), post: jest.fn(), delete: jest.fn(), patch: jest.fn() } };
});
const mockRefresh = jest.fn();
const mockLogout = jest.fn();
jest.mock("@/lib/auth", () => ({ useAuth: () => ({ user: { name: "Asha Test", nug_points: 600, streak_days: 2 }, refresh: mockRefresh, logout: mockLogout, setUser: jest.fn() }) }));
jest.mock("@/lib/theme", () => ({ useTheme: () => ({ theme: "light", setTheme: jest.fn() }) }));
jest.mock("react-router-dom", () => {
  const A = ({ children, to }) => <a href={to}>{children}</a>;
  return { Link: A, NavLink: A, useNavigate: () => jest.fn() };
});
jest.mock("sonner", () => ({ toast: { success: jest.fn(), error: jest.fn(), info: jest.fn() } }));
jest.mock("recharts", () => {
  const Stub = ({ children }) => <div>{children}</div>;
  return new Proxy({}, { get: () => Stub });
});

const { api } = require("@/lib/api");
const { toast } = require("sonner");
const { inr, inrShort, moneyText, setAmountsHidden } = require("@/lib/currency");
const { showDate, dayOf } = require("@/lib/dates");
const Expenses = require("@/pages/Expenses").default;
const { splitAmount } = require("@/pages/Expenses");
const Cashflow = require("@/pages/Cashflow").default;
const Debts = require("@/pages/Debts").default;
const Emergency = require("@/pages/Emergency").default;
const Learn = require("@/pages/Learn").default;
const Settings = require("@/pages/Settings").default;
const SetupCard = require("@/components/SetupCard").default;
const Page = require("@/components/Page").default;
const AppShell = require("@/components/AppShell").default;

let container, root;
beforeEach(() => {
  container = document.createElement("div"); document.body.appendChild(container);
  root = createRoot(container); localStorage.clear(); jest.clearAllMocks();
  global.IS_REACT_ACT_ENVIRONMENT = true;
  window.confirm = jest.fn(() => true);
  window.scrollTo = jest.fn();
});
afterEach(() => { act(() => root.unmount()); container.remove(); });

const text = () => container.textContent;
const $ = (id) => container.querySelector(`[data-testid="${id}"]`);
const render = (el) => act(async () => { root.render(el); });
const click = (el) => act(async () => { el.click(); });
const type = (el, value) => act(async () => {
  const proto = el.tagName === "SELECT" ? HTMLSelectElement : el.tagName === "TEXTAREA" ? HTMLTextAreaElement : HTMLInputElement;
  Object.getOwnPropertyDescriptor(proto.prototype, "value").set.call(el, value);
  el.dispatchEvent(new Event(el.tagName === "SELECT" ? "change" : "input", { bubbles: true }));
});
const submit = (form) => act(async () => { form.dispatchEvent(new Event("submit", { bubbles: true, cancelable: true })); });
const WITH_KEY = { headers: { "Idempotency-Key": expect.any(String) } };
const serve = (routes) => api.get.mockImplementation((url) => (url in routes ? Promise.resolve({ data: routes[url] }) : Promise.reject(new Error("down"))));

test("money and dates are formatted for India, and missing values are not shown as zero", () => {
  expect([inr(150000), inr(-500), inr(0), inr(null), inr(NaN)]).toEqual(["₹1,50,000", "-₹500", "₹0", "–", "–"]);
  expect([inrShort(250000), inrShort(30000000), inrShort(900)]).toEqual(["2.5L", "3Cr", "900"]);
  expect(showDate("2026-12-01")).toBe("1 Dec 2026");
  expect(dayOf("2026-12-01")).toBe("2026-12-01");
  expect(showDate("rubbish")).toBe("–");
});

test("hidden amounts are also hidden inside sentences from the server", () => {
  setAmountsHidden(true);
  expect(inr(5000)).toBe("₹••••");
  expect(moneyText("Save ₹1,20,000/month, not ₹50.5 now")).toBe("Save ₹••••/month, not ₹•••• now");
  setAmountsHidden(false);
  expect(moneyText("Save ₹1,200")).toBe("Save ₹1,200");
});

test("a page that crashes shows a message instead of a blank screen", async () => {
  const quiet = jest.spyOn(console, "error").mockImplementation(() => {});
  const Broken = () => { throw new Error("boom"); };
  await render(<Page><Broken /></Page>);
  expect($("page-error")).not.toBeNull();
  quiet.mockRestore();
});

test("the eye button hides amounts on the open page without reloading it", async () => {
  api.get.mockImplementation(() => new Promise(() => {}));
  let mounts = 0;
  const Body = () => { React.useEffect(() => { mounts++; }, []); return <p>Balance {inr(4200)}</p>; };
  await render(<AppShell><Page><Body /></Page></AppShell>);
  expect(text()).toContain("Balance ₹4,200");
  await click($("hide-amounts"));
  expect(text()).toContain("Balance ₹••••");
  expect(mounts).toBe(1);
});

test("an amount typed at the end of the description is understood", async () => {
  expect(splitAmount("Zomato biryani 340")).toEqual(["Zomato biryani", "340"]);
  expect(splitAmount("Rent ₹12,000")).toEqual(["Rent", "12000"]);
  expect(splitAmount("Chai")).toEqual(["Chai", ""]);
  serve({ "/expenses?": [] });
  api.post.mockResolvedValue({ data: { category: "Food" } });
  await render(<Expenses />);
  await type($("expense-desc"), "Chai");
  await submit($("expense-form"));
  expect(toast.error).toHaveBeenCalledWith("Add what it was for and the amount.");
  await type($("expense-desc"), "Chai 20");
  await submit($("expense-form"));
  expect(api.post).toHaveBeenCalledWith("/expenses", { description: "Chai", amount: 20, category: undefined, type: "expense" }, WITH_KEY);
});

test("income keeps its source", async () => {
  serve({ "/expenses?": [{ id: "s", description: "Pay", amount: 30000, category: "Salary", type: "income", date: "2026-12-01" }] });
  api.patch.mockResolvedValue({ data: {} });
  await render(<Expenses />);
  await click($("edit-exp-s"));
  expect($("expense-category").value).toBe("Salary");
  await type($("expense-date"), "2026-12-02");
  await submit($("expense-form"));
  expect(api.patch).toHaveBeenCalledWith("/expenses/s", { description: "Pay", amount: 30000, type: "income", category: "Salary", date: "2026-12-02" });
});

test("deleting asks first", async () => {
  serve({ "/expenses?": [{ id: "e", description: "Chai", amount: 20, category: "Food", date: "2026-12-01" }] });
  api.delete.mockResolvedValue({ data: {} });
  await render(<Expenses />);
  window.confirm.mockReturnValueOnce(false);
  await click($("del-exp-e"));
  expect(api.delete).not.toHaveBeenCalled();
  await click($("del-exp-e"));
  expect(api.delete).toHaveBeenCalledWith("/expenses/e");
});

test("pasted messages are reviewed before saving, with duplicates left out", async () => {
  serve({ "/expenses?": [] });
  const item = { type: "expense", amount: 500, category: "Food", date: "2026-12-01", date_guessed: false };
  api.post.mockResolvedValueOnce({ data: { skipped: 1, items: [
    { ...item, description: "Zomato", import_key: "412345678901", duplicate: null },
    { ...item, description: "Metro", import_key: "512345678901", duplicate: "possible" },
    { ...item, description: "Rent", import_key: "612345678901", duplicate: "exact" }] } });
  await render(<Expenses />);
  await click($("import-open"));
  await type($("import-text"), "Rs 500 debited to Zomato");
  await click($("import-parse"));
  expect(api.post).toHaveBeenCalledTimes(1);           // nothing saved yet
  expect($("import-summary").textContent).toContain("Found 3");
  expect([0, 1, 2].map((n) => $(`import-pick-${n}`).checked)).toEqual([true, false, false]);
  expect($("import-pick-2").disabled).toBe(true);
  api.post.mockResolvedValueOnce({ data: { saved: 1, skipped_duplicates: 0 } });
  await click($("import-save"));
  expect(api.post).toHaveBeenLastCalledWith("/expenses/import", { items: [
    { type: "expense", amount: 500, description: "Zomato", category: "Food", date: "2026-12-01", import_key: "412345678901" }] });
});

const FORECAST = { avg_daily_spend: 0, forecast: [], warnings: [], starting_balance: null, upcoming: [], confidence: "low", notes: ["No expected income is set"],
  month_check: { expected_income: null, bills: 0, debt_payments: 0, everyday: 0, total_outgo: 0, left_over: null, status: "unknown" } };

test("cashflow asks for a balance instead of inventing one", async () => {
  serve({ "/cashflow/predict": FORECAST });
  await render(<Cashflow />);
  expect($("cashflow-no-balance")).not.toBeNull();
  expect($("month-check").textContent).toContain("Not set");
});

test("cashflow shows a shortfall and what is coming up", async () => {
  serve({ "/cashflow/predict": { ...FORECAST, starting_balance: 5000, forecast: [{ day: 1, date: "2027-01-02", balance: -2000 }],
    warnings: [{ day: 1, date: "2027-01-02", message: "Balance may fall below ₹2,000 around 2 Jan" }],
    upcoming: [{ name: "PG Rent", amount: 12000, type: "expense", category: "Rent", date: "2027-01-02", due: "2027-01-02", overdue: false }],
    month_check: { ...FORECAST.month_check, expected_income: 5000, bills: 12000, total_outgo: 12000, left_over: -7000, status: "short" } } });
  await render(<Cashflow />);
  expect($("month-check").textContent).toContain("₹7,000 short");
  expect($("cashflow-upcoming").textContent).toContain("−₹12,000");
  expect($("cashflow-warning").textContent).toContain("2 Jan");
});

test("a page that can't load says so and recovers on Retry", async () => {
  serve({});
  await render(<Cashflow />);
  expect($("load-error")).not.toBeNull();
  serve({ "/cashflow/predict": FORECAST });
  await click($("load-retry"));
  expect($("load-error")).toBeNull();
  expect($("month-check")).not.toBeNull();
});

test("debts that never clear are explained, not shown as 0 months", async () => {
  serve({ "/debts": [], "/debts/strategy?method=avalanche&extra_payment=0": { payable: false, months: null, total_interest: null, order: [], schedule: [] } });
  await render(<Debts />);
  expect($("debt-not-payable")).not.toBeNull();
  expect($("debt-strategy").textContent).toContain("Payoff time–");
});

test("emergency fund doesn't call a new user fully covered", async () => {
  serve({ "/emergency-fund?months=6": { has_data: false, gap: 0, current: 0, recommended: 0, coverage_pct: 0, monthly_essentials: 0, plans: [], goal_id: null } });
  await render(<Emergency />);
  expect($("ef-no-data")).not.toBeNull();
  expect($("ef-gap").textContent).toContain("–");
});

test("a wrong quiz answer shows the right one, and a repeat doesn't claim points", async () => {
  serve({ "/lessons": { total_xp: 0, lessons: [{ id: "l1", title: "SIP", minutes: 3, xp: 20, body: "Body text", completed: true, quiz: [{ q: "Q?", options: ["A", "B"], answer: 1 }] }] } });
  await render(<Learn />);
  await click($("lesson-open-l1"));
  await click($("lesson-to-quiz"));
  await click($("quiz-opt-0"));
  api.post.mockRejectedValueOnce(new Error("down"));
  await click($("quiz-submit"));
  expect($("quiz-submit")).not.toBeNull();              // a failed save keeps the quiz open
  api.post.mockResolvedValueOnce({ data: { already_completed: true } });
  await click($("quiz-submit"));
  expect($("lesson-modal").textContent).toContain("The answer is: B");
  expect($("lesson-points").textContent).toContain("already earned");
});

test("the set-up list shows what is left and can be hidden for good", async () => {
  serve({ "/setup-status": { done: 1, total: 2, steps: [{ key: "balance", done: true }, { key: "goal", done: false }] } });
  await render(<SetupCard />);
  expect($("setup-card").textContent).toContain("1 of 2 done");
  await click($("setup-hide"));
  expect($("setup-card")).toBeNull();
  expect(localStorage.getItem("nugvio_setup_hidden")).toBe("1");
});

test("changing the password stores the new token so this device stays signed in", async () => {
  localStorage.setItem("nugvio_token", "old");
  serve({ "/auth/me": { has_password: true } });
  api.post.mockResolvedValueOnce({ data: { ok: true, token: "new" } });
  await render(<Settings />);
  await type($("pw-current"), "Passw0rd!x"); await type($("pw-next"), "NewPassw0rd");
  await submit($("pw-save").closest("form"));
  expect(api.post).toHaveBeenCalledWith("/account/password", { current_password: "Passw0rd!x", new_password: "NewPassw0rd" });
  expect(localStorage.getItem("nugvio_token")).toBe("new");
});

test("deleting the account needs the word and the password", async () => {
  serve({ "/auth/me": { has_password: true } });
  api.post.mockResolvedValue({ data: { ok: true } });
  await render(<Settings />);
  await click($("delete-open"));
  await type($("delete-word"), "delete");
  expect($("delete-confirm").disabled).toBe(true);
  await type($("delete-word"), "DELETE"); await type($("delete-password"), "pw");
  await submit($("delete-form"));
  expect(api.post).toHaveBeenCalledWith("/account/delete", { confirm: "DELETE", password: "pw" });
  expect(mockLogout).toHaveBeenCalled();
});

test("Google users aren't asked for a password they don't have", async () => {
  serve({ "/auth/me": { has_password: false } });
  await render(<Settings />);
  expect($("pw-google")).not.toBeNull();
  expect($("pw-current")).toBeNull();
});

test("a setting that fails to save goes back to what it was", async () => {
  serve({ "/auth/me": { has_password: true } });
  api.patch.mockRejectedValueOnce(new Error("down"));
  await render(<Settings />);
  await click($("toggle-risk_alerts"));
  expect($("toggle-risk_alerts").getAttribute("aria-pressed")).toBe("true");
  expect(toast.error).toHaveBeenCalled();
});

test("the landing page doesn't advertise vouchers or a paid plan that don't exist", async () => {
  const Landing = require("@/pages/Landing").default;
  await render(<Landing />);
  expect(text()).not.toMatch(/Premium|₹199|14 days|Amazon|BookMyShow|Myntra|IRCTC/);
  expect(text()).toContain("partner vouchers aren't available yet");
  expect(container.querySelector('#pricing a[href="/signup"]').textContent).toBe("Start free");
});

test("overdue income is shown as not counted", async () => {
  serve({ "/cashflow/predict": { ...FORECAST, month_check: { ...FORECAST.month_check, overdue_income: 10000 },
    upcoming: [{ name: "Stipend", amount: 5000, type: "income", category: "Salary", date: "2027-01-02", due: "2026-11-10", overdue: true, status: "overdue" }] } });
  await render(<Cashflow />);
  expect($("month-check").textContent).toContain("Overdue income (not counted)₹10,000");
  expect($("cashflow-upcoming").textContent).toContain("Was due 10 Nov 2026. Not counted until you post it");
});

test("posting sends the due date, and an EMI can be matched to its debt", async () => {
  const Recurring = require("@/pages/Recurring").default;
  const emi = { id: "r1", name: "Bike EMI", amount: 2000, category: "EMI", frequency: "monthly", next_due: "2027-01-05", active: true, type: "expense" };
  serve({ "/recurring": { items: [emi], monthly_committed: 2000 }, "/debts": [{ id: "d1", name: "Bike loan" }, { id: "d2", name: "Card" }] });
  api.post.mockResolvedValue({ data: { expense: { amount: 2000 }, next_due: "2027-02-05", already_posted: true } });
  api.patch.mockResolvedValue({ data: { ok: true } });
  await render(<Recurring />);
  await click($("rec-post-r1"));
  expect(api.post).toHaveBeenCalledWith("/recurring/r1/post", { due: "2027-01-05" });
  expect(toast.info).toHaveBeenCalledWith(expect.stringContaining("already in your transactions"));
  await type($("rec-debt-r1"), "d2");
  expect(api.patch).toHaveBeenCalledWith("/recurring/r1", { debt_id: "d2" });
});

test("the tax page lists what the estimate assumes", async () => {
  const Tax = require("@/pages/Tax").default;
  api.post.mockResolvedValue({ data: { new_regime_tax: 0, old_regime_tax: 0, recommended: "new", savings: 0, note: "n", assumptions: ["You are under 60."] } });
  await render(<Tax />);
  await click($("tax-estimate"));
  expect($("tax-assumptions").textContent).toContain("You are under 60.");
});
