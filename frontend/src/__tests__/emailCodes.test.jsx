/** Email codes on the website: sign-up, forgotten password, and confirming an older account. */
import React, { act } from "react";
import { createRoot } from "react-dom/client";

const mockNav = jest.fn();
let mockLocation = { hash: "" };
jest.mock("react-router-dom", () => ({
  useNavigate: () => mockNav, useLocation: () => mockLocation,
  Link: ({ children, to, ...p }) => <a href={to} {...p}>{children}</a>,
}));
jest.mock("sonner", () => ({ toast: { error: jest.fn(), success: jest.fn() } }));
jest.mock("@/lib/api", () => {
  const actual = jest.requireActual("@/lib/api");
  return { ...actual, api: { get: jest.fn(), post: jest.fn() } };
});
const { api, TOKEN_KEY } = require("@/lib/api");
const { AuthProvider } = require("@/lib/auth");
const AuthPage = require("@/pages/Auth").default;
const Forgot = require("@/pages/Forgot").default;
const AuthCallback = require("@/components/AuthCallback").default;
const AccountSettings = require("@/components/AccountSettings").default;

let container, root, emailOn, me;
const $ = (id) => container.querySelector(`[data-testid="${id}"]`);
const open = (el) => act(async () => { root.render(<AuthProvider>{el}</AuthProvider>); });
const type = (id, value) => act(async () => {
  Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set.call($(id), value);
  $(id).dispatchEvent(new Event("input", { bubbles: true }));
});
const submit = (id) => act(async () => { $(id).dispatchEvent(new Event("submit", { bubbles: true, cancelable: true })); });
const click = (id) => act(async () => { $(id).click(); });
const refuse = (status, detail) => api.post.mockRejectedValueOnce({ response: { status, data: { detail } } });

beforeEach(() => {
  jest.resetAllMocks(); localStorage.clear(); emailOn = true; me = null; mockLocation = { hash: "" };
  api.get.mockImplementation(async (url) => {
    if (url === "/auth/options") return { data: { email: emailOn } };
    if (me) return { data: me };
    throw Object.assign(new Error("401"), { response: { status: 401 } });
  });
  global.IS_REACT_ACT_ENVIRONMENT = true;
  container = document.createElement("div"); document.body.appendChild(container); root = createRoot(container);
});
afterEach(() => { act(() => root.unmount()); container.remove(); window.location.hash = ""; });

const fillSignup = async () => {
  await open(<AuthPage mode="signup" />);
  await type("auth-name", "Asha"); await type("auth-email", "a@x.in"); await type("auth-password", "Passw0rd!x");
};

test("sign-up asks for the code before anyone is logged in", async () => {
  await fillSignup();
  api.post.mockResolvedValueOnce({ data: { verify: true, ticket: "T1" } });
  await submit("auth-form");
  expect(mockNav).not.toHaveBeenCalled();
  expect(localStorage.getItem(TOKEN_KEY)).toBeNull();
  expect($("auth-password")).toBeNull();
  expect($("auth-form").textContent).toContain("We sent an email to a@x.in");
  await type("email-code", "1234 5678");
  refuse(400, "That code isn't right. 4 tries left.");
  await submit("auth-form");
  expect($("auth-error").textContent).toContain("4 tries left");
  api.post.mockResolvedValueOnce({ data: { id: "u", email: "a@x.in", token: "tok" } });
  await submit("auth-form");
  expect(api.post).toHaveBeenLastCalledWith("/auth/register/verify", { ticket: "T1", code: "1234 5678" });
  expect(localStorage.getItem(TOKEN_KEY)).toBe("tok");
  expect(mockNav).toHaveBeenCalledWith("/app");
});

test("sign-up works as before while email is off", async () => {
  await fillSignup();
  api.post.mockResolvedValueOnce({ data: { id: "u", email: "a@x.in", token: "tok" } });
  await submit("auth-form");
  expect(mockNav).toHaveBeenCalledWith("/app");
});

test("'Forgot password?' shows only when codes can be sent", async () => {
  await open(<AuthPage mode="login" />);
  expect($("forgot-link").getAttribute("href")).toBe("/forgot");
  act(() => root.unmount()); root = createRoot(container); emailOn = false;
  await open(<AuthPage mode="login" />);
  expect($("forgot-link")).toBeNull();
});

test("a forgotten password is reset with the code, and the account gets a warning if it was never confirmed", async () => {
  await open(<Forgot />);
  await type("forgot-email", "a@x.in");
  api.post.mockResolvedValueOnce({ data: { ticket: "T2" } });
  await submit("forgot-form");
  expect($("forgot-text").textContent).toContain("If a@x.in has a NugVio account");
  await type("email-code", "11112222"); await type("forgot-password", "N3w-password");
  api.post.mockResolvedValueOnce({ data: { ok: true, google_linked: false, unconfirmed_before: true } });
  await submit("forgot-form");
  expect(api.post).toHaveBeenLastCalledWith("/auth/password/reset", { ticket: "T2", code: "11112222", new_password: "N3w-password" });
  expect($("reset-check").textContent).toContain("someone else may have added things");
  expect(localStorage.getItem(TOKEN_KEY)).toBeNull();
});

test("a new code can be asked for after a minute", async () => {
  jest.useFakeTimers();
  try {
    await open(<Forgot />);
    await type("forgot-email", "a@x.in");
    api.post.mockResolvedValue({ data: { ticket: "T3" } });
    await submit("forgot-form");
    expect($("code-resend").disabled).toBe(true);
    for (let i = 0; i < 60; i++) await act(async () => { jest.advanceTimersByTime(1000); });
    expect($("code-resend").disabled).toBe(false);
    await click("code-resend");
    expect(api.post).toHaveBeenLastCalledWith("/auth/code/resend", { ticket: "T3" });
    expect($("code-resend").disabled).toBe(true);
  } finally { jest.useRealTimers(); }
});

test("Connect Google hands its proof to the reset, which connects both", async () => {
  mockLocation = { hash: "#session_id=abc" }; window.location.hash = "#session_id=abc";
  api.post.mockRejectedValueOnce({ response: { status: 409, data: { detail: "x", link_token: "proof" } } });
  await open(<AuthCallback />);
  await click("link-forgot");
  expect(mockNav).toHaveBeenCalledWith("/forgot", { replace: true, state: { linkToken: "proof" } });
  act(() => root.unmount()); root = createRoot(container);
  mockLocation = { hash: "", state: { linkToken: "proof" } };
  await open(<Forgot />);
  await type("forgot-email", "a@x.in");
  api.post.mockResolvedValueOnce({ data: { ticket: "T4" } });
  await submit("forgot-form");
  await type("email-code", "11112222"); await type("forgot-password", "N3w-password");
  api.post.mockResolvedValueOnce({ data: { ok: true, google_linked: true, unconfirmed_before: false } });
  await submit("forgot-form");
  expect(api.post.mock.calls.at(-1)[1].link_token).toBe("proof");
  expect($("reset-done").textContent).toContain("with Google or your new password");
  expect($("reset-check")).toBeNull();
});

test("an older account can confirm its email in Settings", async () => {
  me = { email: "old@x.in", has_password: true, can_confirm_email: true };
  await open(<AccountSettings />);
  api.post.mockResolvedValueOnce({ data: { ticket: "T5" } });
  await submit("confirm-email");
  await type("email-code", "11112222");
  me = { ...me, can_confirm_email: false };
  api.post.mockResolvedValueOnce({ data: { ok: true } });
  await submit("confirm-email");
  expect(api.post).toHaveBeenLastCalledWith("/account/email/verify", { ticket: "T5", code: "11112222" });
  expect($("confirm-email")).toBeNull();
});
