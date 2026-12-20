/**
 * Submission readiness: the Dashboard never shows false empty states while loading or after a
 * failed call, amounts use Indian grouping, write failures surface an error toast instead of
 * failing silently, and the exact SEBI disclaimer text is rendered.
 */
import React, { act } from "react";
import { createRoot } from "react-dom/client";

jest.mock("@/lib/api", () => {
  const actual = jest.requireActual("@/lib/api");
  return { ...actual, api: { get: jest.fn(), post: jest.fn(), delete: jest.fn(), patch: jest.fn() } };
});
jest.mock("@/lib/auth", () => ({ useAuth: () => ({ user: { name: "Asha Test", nug_points: 120 }, refresh: jest.fn() }) }));
jest.mock("react-router-dom", () => {
  const A = ({ children }) => <a href="#x">{children}</a>;
  return { Link: A, NavLink: A, useNavigate: () => jest.fn() };
});
jest.mock("sonner", () => ({ toast: { success: jest.fn(), error: jest.fn() } }));
jest.mock("recharts", () => {
  const Stub = ({ children }) => <div>{children}</div>;
  return new Proxy({}, { get: () => Stub });
});

const { api, apiErrorMessage } = require("@/lib/api");
const { toast } = require("sonner");
const { default: Dashboard } = require("@/pages/Dashboard");
const { default: Budgets } = require("@/pages/Budgets");
const { default: SebiDisclaimer, SEBI_DISCLAIMER } = require("@/components/SebiDisclaimer");

let container, root;
beforeEach(() => {
  container = document.createElement("div"); document.body.appendChild(container);
  root = createRoot(container); localStorage.clear(); jest.clearAllMocks();
  global.IS_REACT_ACT_ENVIRONMENT = true;
});
afterEach(() => { act(() => root.unmount()); container.remove(); });

const text = () => container.textContent;
const $ = (id) => container.querySelector(`[data-testid="${id}"]`);
async function render(el) { await act(async () => { root.render(el); }); }

const DASH = {
  "/health-score/breakdown": { overall: 72, target: 80, components: [] },
  "/nudges": [],
  "/cashflow/predict": { avg_daily_spend: 1234.4, forecast: [], warnings: [] },
  "/goals": [{ id: "g1", title: "Goa trip", saved_amount: 125000, target_amount: 250000 }],
  "/expenses?limit=6": [{ id: "e1", description: "Rent", category: "Rent", date: "2026-12-01", amount: 150000 }],
};
function mockDash(fail = []) {
  api.get.mockImplementation((url) =>
    fail.includes(url) ? Promise.reject(new Error("Network Error")) : Promise.resolve({ data: DASH[url] }));
}

test("dashboard shows Indian-formatted amounts when every call succeeds", async () => {
  mockDash();
  await render(<Dashboard />);
  expect(text()).toContain("₹1,50,000");             // recent expense
  expect(text()).toContain("₹1,25,000 / ₹2,50,000"); // goal progress
  expect(text()).toContain("Avg daily spend ₹1,234");
  expect($("dash-load-error")).toBeNull();
});

test("one failing dashboard call keeps the other cards and shows a retry, not a false empty state", async () => {
  mockDash(["/expenses?limit=6"]);
  await render(<Dashboard />);
  expect(text()).toContain("Goa trip");                 // other cards still render
  expect(text()).not.toContain("No expenses yet");       // no misleading empty state
  expect($("dash-recent-expenses").textContent).toContain("Couldn't load this right now.");
  expect($("dash-load-error")).not.toBeNull();

  mockDash();                                            // server recovers
  await act(async () => { $("dash-retry").click(); });
  expect($("dash-load-error")).toBeNull();
  expect(text()).toContain("₹1,50,000");
});

test("dashboard shows loading text, not empty states, while calls are pending", async () => {
  api.get.mockImplementation(() => new Promise(() => {}));
  await render(<Dashboard />);
  expect(text()).toContain("Loading…");
  expect(text()).not.toContain("No goals yet.");
  expect(text()).not.toContain("No expenses yet");
});

test("a rejected budget save shows an error toast instead of failing silently", async () => {
  api.get.mockImplementation((url) =>
    Promise.resolve({ data: url === "/budget-alerts" ? { alerts: [] } : [] }));
  api.post.mockRejectedValueOnce({ response: { status: 422, data: { detail: [
    { loc: ["body", "monthly_limit"], msg: "Input should be greater than 0" }] } } });
  await render(<Budgets />);
  const input = container.querySelector("input");
  Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set.call(input, "-5");
  await act(async () => { input.dispatchEvent(new Event("input", { bubbles: true })); });
  await act(async () => {
    container.querySelector("form").dispatchEvent(new Event("submit", { bubbles: true, cancelable: true }));
  });
  expect(toast.success).not.toHaveBeenCalled();
  expect(toast.error).toHaveBeenCalledWith("monthly limit: Input should be greater than 0");
});

test("apiErrorMessage prefers server detail and falls back for network errors", () => {
  expect(apiErrorMessage({ response: { data: { detail: "Goal not found" } } })).toBe("Goal not found");
  expect(apiErrorMessage(new Error("Network Error"), "Try again")).toBe("Try again");
});

test("SEBI disclaimer renders the exact required text", async () => {
  await render(<SebiDisclaimer />);
  const exact = "NUGVIO is not registered with SEBI as an Investment Adviser or Research Analyst. All insights, including those from the AI Coach, are for educational and informational purposes only and are not investment, tax or legal advice. Investments are subject to market risks. Please consult a SEBI-registered adviser before making investment decisions.";
  expect(SEBI_DISCLAIMER).toBe(exact);
  expect($("sebi-disclaimer").textContent).toBe(exact);
});

test("changed pages render real rows with Indian-formatted amounts", async () => {
  const data = {
    "/budgets": [{ category: "Food", monthly_limit: 15000, spent: 12500, pct: 83 }],
    "/budget-alerts": { alerts: [] },
    "/recurring": { items: [{ id: "r1", name: "Netflix", category: "Bills", frequency: "monthly",
      next_due: "2027-01-05", amount: 1499, active: true, is_due: false }], monthly_committed: 1499 },
    "/debts": [{ id: "d1", name: "Card", balance: 125000, apr: 36, min_payment: 5000 }],
    "/goals-autopilot": { goals: [{ id: "g1", title: "Goa trip", saved_amount: 125000, target_amount: 250000,
      target_date: "2027-06-01" }], sips: [] },
  };
  api.get.mockImplementation((url) => {
    const key = Object.keys(data).find((k) => url === k);
    return key ? Promise.resolve({ data: data[key] }) : Promise.reject(new Error("unmocked " + url));
  });
  const pages = [
    ["Budgets", "₹12,500 of ₹15,000"], ["Recurring", "₹1,499"],
    ["Debts", "min ₹5,000"], ["Goals", "Goa trip"],
  ];
  for (const [name, expected] of pages) {
    const { default: Page } = require(`@/pages/${name}`);
    await render(<Page />);
    expect(text()).toContain(expected);
  }
});

test("app shell shows the SEBI disclaimer under every page", async () => {
  const { default: AppShell } = require("@/components/AppShell");
  api.get.mockImplementation(() => new Promise(() => {}));
  await render(<AppShell><div>page body</div></AppShell>);
  expect(text()).toContain("page body");
  expect($("sebi-disclaimer").textContent).toBe(SEBI_DISCLAIMER);
});
