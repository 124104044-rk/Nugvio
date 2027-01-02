/**
 * Opens every page of the PRODUCTION build in a real browser (desktop, dark mobile, new user) and runs the main
 * flows with made-up data. Requests meant for the live server are redirected to LOCAL_API; everything else is blocked.
 * How to run it: docs/TESTING_GUIDE.md. Needs Playwright, which is not a project dependency.
 */
const http = require("http"),
  fs = require("fs"),
  path = require("path");
const { chromium } = require("playwright");
const B = path.resolve(process.env.BUILD_DIR || path.join(__dirname, "../build")),
  cfg = JSON.parse(fs.readFileSync(path.join(__dirname, "../vercel.json")));
const hdr = Object.fromEntries(cfg.headers[0].headers.map((h) => [h.key, h.value.replace("; upgrade-insecure-requests", "")]));
const types = {
  ".js": "text/javascript",
  ".css": "text/css",
  ".html": "text/html",
  ".json": "application/json",
  ".png": "image/png",
  ".svg": "image/svg+xml",
};
const srv = http
  .createServer((q, r) => {
    let f = path.join(B, decodeURIComponent(q.url.split("?")[0]));
    if (!fs.existsSync(f) || fs.statSync(f).isDirectory()) f = B + "/index.html";
    r.writeHead(200, { ...hdr, "content-type": types[path.extname(f)] || "application/octet-stream" });
    r.end(fs.readFileSync(f));
  })
  .listen(4173);
const API = "https://nugvio.onrender.com",
  LOCAL = process.env.LOCAL_API || "http://127.0.0.1:8099",
  SHOTS = process.env.SHOTS || path.join(__dirname, "shots");
if (!/^http:\/\/(127\.0\.0\.1|localhost):/.test(LOCAL)) throw new Error("LOCAL_API must be a server on this computer");
fs.mkdirSync(SHOTS, { recursive: true });
const pages = [
  "",
  "/actions",
  "/expenses",
  "/recurring",
  "/budgets",
  "/cashflow",
  "/investments",
  "/networth",
  "/goals",
  "/emergency",
  "/debts",
  "/coach",
  "/learn",
  "/tax",
  "/rewards",
  "/recap",
  "/settings",
];
(async () => {
  const br = await chromium.launch();
  const problems = [];
  const open = async (name, opt) => {
    const c = await br.newContext(opt);
    const p = await c.newPage();
    await c.route(
      (u) => !u.href.startsWith("http://127.0.0.1:4173"),
      async (r) => {
        const u = r.request().url();
        if (!u.startsWith(API)) return r.abort(); // nothing leaves this machine
        try {
          const res = await r.fetch({ url: u.replace(API, LOCAL) });
          await r.fulfill({ response: res });
        } catch (e) {
          await r.abort();
        }
      },
    );
    p.on("pageerror", (e) => problems.push(name + " pageerror " + e.message));
    p.on("console", (m) => {
      if (m.type() === "error" && !/ERR_FAILED|ERR_BLOCKED|status of 401/.test(m.text()))
        problems.push(name + " console " + p.url() + " " + m.text().slice(0, 260));
    });
    p.on("dialog", (d) => d.accept());
    return p;
  };
  const visit = async (p, name, shot) => {
    for (const u of pages) {
      await p.goto("http://127.0.0.1:4173/app" + u);
      await p.waitForLoadState("networkidle");
      await p.waitForTimeout(250);
      const t = await p.innerText("main");
      if (/NaN|undefined|\[object|Infinity/.test(t))
        problems.push(name + u + " bad text: " + t.match(/.{0,40}(NaN|undefined|\[object|Infinity).{0,40}/s)[0]);
      if (await p.locator("[data-testid=page-error],[data-testid=load-error],[data-testid=dash-load-error]").count())
        problems.push(name + u + " error banner");
      const over = await p.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
      if (over > 1) problems.push(name + u + " sideways scroll " + over);
      if (shot) await p.screenshot({ path: `${SHOTS}/${name}${u.replace("/", "-") || "-home"}.png`, fullPage: true });
    }
  };
  const login = async (p, e, w) => {
    await p.goto("http://127.0.0.1:4173/login");
    await p.fill("input[type=email]", e);
    await p.fill("input[type=password]", w);
    await p.keyboard.press("Enter");
    await p.waitForURL("**/app");
  };
  const demo = async () => {
    const p = await open("desk", { viewport: { width: 1280, height: 800 } });
    await login(p, "demo@nugvio.in", "Nugvio@123");
    await visit(p, "desk", true);
  };
  const mob = async () => {
    const p = await open("mob", { viewport: { width: 375, height: 740 }, isMobile: true });
    await login(p, "demo@nugvio.in", "Nugvio@123");
    await p.evaluate(() => localStorage.setItem("nugvio_theme", "dark"));
    await visit(p, "mob", true);
  };
  const flow = async () => {
    const p = await open("new", { viewport: { width: 1280, height: 800 } });
    const em = "e2e" + Date.now() + "@example.com";
    const ok = (n, v) => {
      console.log((v ? "ok   " : "FAIL ") + n);
      if (!v) problems.push("flow " + n);
    };
    await p.goto("http://127.0.0.1:4173/signup");
    const i = p.locator("form input");
    await i.nth(0).fill("Asha Test");
    await p.fill("input[type=email]", em);
    await p.fill("input[type=password]", "Passw0rd!x");
    await p.keyboard.press("Enter");
    await p.waitForURL("**/app");
    await p.getByTestId("setup-card").waitFor();
    ok("setup card for a new user", true);
    await visit(p, "new", true);
    // The short first-time form. The first answer is lost on the way back: the data must still be added once.
    const loseAnswer = async (path) => {
      let lost = false;
      await p.route("**" + path, async (rt) => {
        if (lost || rt.request().method() !== "POST") return rt.fallback();
        lost = true;
        await rt.fetch({ url: rt.request().url().replace(API, LOCAL) });
        return rt.abort();
      });
    };
    const inDays = (n) => new Date(Date.now() + n * 864e5).toISOString().slice(0, 10);
    await loseAnswer("/api/quick-start");
    await p.goto("http://127.0.0.1:4173/app");
    await p.getByTestId("quick-start").waitFor();
    await p.screenshot({ path: SHOTS + "/quick-start.png", fullPage: true });
    await p.getByTestId("qs-balance").fill("20000");
    await p.getByTestId("qs-income").fill("30000");
    await p.getByTestId("qs-payday").fill(inDays(12));
    await p.getByLabel("Bill 1 name").fill("Rent");
    await p.getByLabel("Bill 1 amount").fill("8000");
    await p.getByTestId("qs-submit").click();
    await p.getByText("nothing will be added twice").waitFor();
    await p.getByTestId("qs-submit").click();
    await p.getByTestId("payday-card").waitFor();
    ok("payday answer after the short form", /covered until payday/.test(await p.getByTestId("payday-title").innerText()) && /₹12,000/.test(await p.getByTestId("payday-summary").innerText()));
    await p.screenshot({ path: SHOTS + "/payday.png", fullPage: true });
    await p.goto("http://127.0.0.1:4173/app/recurring");
    await p.getByText("+₹30,000").waitFor();
    ok("lost answer: form data added once", (await p.getByTestId("recurring-stat-total").innerText()).includes("2"));
    await p.goto("http://127.0.0.1:4173/app/networth");
    ok("lost answer: one account", /^₹20,000$/.test((await p.getByTestId("networth-value").innerText()).trim()));
    await p.goto("http://127.0.0.1:4173/app/goals");
    await p.getByTestId("goal-title").fill("Laptop");
    await p.getByTestId("goal-target").fill("50000");
    await p.getByTestId("goal-date").fill(inDays(200));
    await p.getByTestId("goal-submit").click();
    await p.getByText("₹0 / ₹50,000").waitFor();
    await loseAnswer("/contribute");
    await p.locator("[data-testid^=contrib-input-]").fill("500");
    await p.locator("[data-testid^=contrib-btn-]").click();
    await p.getByText("Couldn't add the contribution").waitFor();
    await p.locator("[data-testid^=contrib-btn-]").click();
    await p.getByText("already saved").waitFor();
    await p.getByText("₹500 / ₹50,000").waitFor();
    ok("lost answer: goal money added once", true);
    await p.locator("[data-testid^=goal-edit-]").first().click();
    await p.getByLabel("New target amount").fill("40000");
    await p.getByText("Save changes").click();
    await p.getByText("₹500 / ₹40,000").waitFor();
    ok("goal edited", true);
    await p.goto("http://127.0.0.1:4173/app/expenses");
    await p.getByTestId("expense-desc").fill("Zomato biryani 340");
    await p.getByTestId("expense-submit").click();
    await p.getByText("₹340").waitFor();
    ok("category picked", /Food/.test(await p.getByTestId("expense-list").innerText()));
    await p.getByTestId("import-open").click();
    const d = new Date().toISOString().slice(0, 10);
    await p
      .getByTestId("import-text")
      .fill(`Rs.1,250.00 debited from a/c **1234 on ${d} to VPA bigbasket@ybl (UPI Ref No 412345678901)\n\n123456 is your OTP`);
    await p.getByTestId("import-parse").click();
    await p.getByTestId("import-save").waitFor();
    await p.screenshot({ path: SHOTS + "/import.png", fullPage: true });
    await p.getByTestId("import-save").click();
    await p.getByText("₹1,250").waitFor();
    ok("import saved", true);
    await p.locator("[data-testid=hide-amounts]:visible").click();
    ok("amounts hidden", !/₹\d/.test(await p.innerText("main")));
    await p.locator("[data-testid=hide-amounts]:visible").click();
    await p.goto("http://127.0.0.1:4173/app/cashflow");
    await p.getByTestId("month-check").waitFor();
    ok("month covered", /covers the next 30 days/.test(await p.innerText("main")));
    await p.screenshot({ path: SHOTS + "/cashflow-new.png", fullPage: true });
    await p.goto("http://127.0.0.1:4173/app/coach");
    await p.getByTestId("coach-consent").waitFor();
    await p.screenshot({ path: SHOTS + "/consent.png", fullPage: true });
    await p.getByTestId("consent-adult").check();
    await p.getByTestId("consent-share").check();
    await p.getByTestId("consent-agree").click();
    await p.getByTestId("coach-form").waitFor();
    await p.getByTestId("coach-stop").click();
    await p.getByTestId("coach-consent").waitFor();
    ok("Coach asks first, and sharing can be stopped", true);
    await p.goto("http://127.0.0.1:4173/app/settings");
    const dl = p.waitForEvent("download");
    await p.getByTestId("export-data").click();
    const f = await (await dl).path();
    ok("export has data", /biryani/.test(fs.readFileSync(f, "utf8")));
    await p.getByTestId("pw-current").fill("Passw0rd!x");
    await p.getByTestId("pw-next").fill("NewPassw0rd");
    await p.getByTestId("pw-save").click();
    await p.getByText("Password changed").waitFor();
    await p.reload();
    await p.getByTestId("delete-open").waitFor();
    ok("still signed in after password change", true);
    await p.getByTestId("delete-open").click();
    await p.getByTestId("delete-word").fill("DELETE");
    await p.getByTestId("delete-password").fill("NewPassw0rd");
    await p.getByTestId("delete-confirm").click();
    await p.waitForURL("http://127.0.0.1:4173/");
    ok("account deleted, back on home page", true);
  };
  const small = async () => {
    const p = await open("small", { viewport: { width: 320, height: 640 }, isMobile: true });
    await login(p, "demo@nugvio.in", "Nugvio@123");
    await visit(p, "small", true);
  };
  const rs = await Promise.allSettled([demo(), mob(), flow(), small()]);
  rs.forEach((r, i) => r.status === "rejected" && problems.push("run " + i + " " + String(r.reason).slice(0, 500)));
  console.log("problems:", problems.length);
  [...new Set(problems)].forEach((x) => console.log(" -", x));
  await br.close();
  srv.close();
})();
