/** The security headers and the public page must stay consistent with each other. */
const fs = require("fs");
const path = require("path");
const root = path.resolve(__dirname, "../..");
const headers = Object.fromEntries(
  JSON.parse(fs.readFileSync(path.join(root, "vercel.json"), "utf8")).headers[0].headers.map((h) => [h.key, h.value]));
const html = fs.readFileSync(path.join(root, "public/index.html"), "utf8");

test("all security headers are set", () => {
  expect(headers["X-Frame-Options"]).toBe("DENY");
  expect(headers["X-Content-Type-Options"]).toBe("nosniff");
  expect(headers["Referrer-Policy"]).toBeTruthy();
  expect(headers["Permissions-Policy"]).toContain("camera=()");
  const csp = headers["Content-Security-Policy"];
  expect(csp).toContain("script-src 'self';");           // no inline or third-party scripts
  expect(csp).toContain("frame-ancestors 'none'");
  expect(csp).toContain("object-src 'none'");
});

test("the page has no inline or tracking scripts (the CSP would block them)", () => {
  const scripts = html.match(/<script[^>]*>/g) || [];
  for (const s of scripts) expect(s).toMatch(/src="%PUBLIC_URL%\//);
  expect(html).not.toMatch(/posthog/i);
});
