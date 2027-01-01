/** Google sign-in: switching accounts in one browser, and connecting Google to a password account. */
import React, { act } from "react";
import { createRoot } from "react-dom/client";

const mockNav = jest.fn();
const mockLocation = { hash: "#session_id=abc" };
jest.mock("react-router-dom", () => ({ useNavigate: () => mockNav, useLocation: () => mockLocation }));
jest.mock("sonner", () => ({ toast: { error: jest.fn() } }));
jest.mock("@/lib/api", () => {
  const actual = jest.requireActual("@/lib/api");
  return { ...actual, api: { get: jest.fn(), post: jest.fn() } };
});
const { api, TOKEN_KEY } = require("@/lib/api");
const { AuthProvider, useAuth } = require("@/lib/auth");
const AuthCallback = require("@/components/AuthCallback").default;

let container, root;
const Who = () => <p data-testid="who">{String(useAuth().user?.email ?? useAuth().user)}</p>;
const $ = (id) => container.querySelector(`[data-testid="${id}"]`);
const open = () => act(async () => { root.render(<AuthProvider><AuthCallback /><Who /></AuthProvider>); });
beforeEach(() => {
  jest.clearAllMocks(); localStorage.clear(); window.location.hash = "#session_id=abc";
  global.IS_REACT_ACT_ENVIRONMENT = true;
  container = document.createElement("div"); document.body.appendChild(container); root = createRoot(container);
});
afterEach(() => { act(() => root.unmount()); container.remove(); window.location.hash = ""; });

test("signing in with Google drops the token of the last person on this browser", async () => {
  localStorage.setItem(TOKEN_KEY, "someone-elses-token");
  api.post.mockResolvedValue({ data: { id: "g", email: "g@x.in" } });
  await open();
  expect(localStorage.getItem(TOKEN_KEY)).toBeNull();
  expect($("who").textContent).toBe("g@x.in");
  expect(mockNav).toHaveBeenCalledWith("/app", expect.anything());
});

test("a password account asks for its password once before Google is connected", async () => {
  api.post.mockRejectedValueOnce({ response: { status: 409, data: { detail: "This email already has a NugVio password.", link_token: "proof" } } });
  await open();
  expect($("google-link-form").textContent).toContain("already has a NugVio password");
  expect(mockNav).not.toHaveBeenCalled();
  const input = $("link-password");
  const submit = () => act(async () => { $("google-link-form").dispatchEvent(new Event("submit", { bubbles: true, cancelable: true })); });
  await act(async () => {
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set.call(input, "secret-pw");
    input.dispatchEvent(new Event("input", { bubbles: true }));
  });
  api.post.mockRejectedValueOnce({ response: { status: 401, data: { detail: "That isn't the password for this account." } } });
  await submit();
  expect($("link-error").textContent).toContain("isn't the password");
  api.post.mockResolvedValueOnce({ data: { id: "p", email: "p@x.in", token: "new-token" } });
  await submit();
  expect(api.post).toHaveBeenLastCalledWith("/auth/google/link", { link_token: "proof", password: "secret-pw" });
  expect(localStorage.getItem(TOKEN_KEY)).toBe("new-token");
  expect(mockNav).toHaveBeenCalledWith("/app", expect.anything());
});

test("any other Google failure goes back to the login page", async () => {
  api.post.mockRejectedValueOnce({ response: { status: 503, data: { detail: "busy" } } });
  await open();
  expect($("who").textContent).toBe("false");
  expect(mockNav).toHaveBeenCalledWith("/login", { replace: true });
});
