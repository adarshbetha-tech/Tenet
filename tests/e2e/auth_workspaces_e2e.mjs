import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);

function loadChromium() {
  try {
    return require("playwright-core").chromium;
  } catch {
    const customPath = process.env.E2E_PW_CORE;
    if (customPath && fs.existsSync(customPath)) {
      return require(customPath).chromium;
    }
    throw new Error(
      "Unable to resolve 'playwright-core'. Set NODE_PATH or E2E_PW_CORE to your external playwright-core directory."
    );
  }
}

function resolveBrowserExecutable() {
  if (process.env.E2E_CHROME_PATH && fs.existsSync(process.env.E2E_CHROME_PATH)) {
    return process.env.E2E_CHROME_PATH;
  }
  const candidates = [
    "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",
    "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe",
    "/usr/bin/google-chrome",
    "/usr/bin/chromium",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
  ];
  return candidates.find((p) => fs.existsSync(p));
}

const BASE_URL = process.env.E2E_BASE_URL || "http://127.0.0.1:3000";
const API_URL = process.env.E2E_API_URL || "http://127.0.0.1:8000";

const consoleErrors = [];
const pageErrors = [];

function assert(cond, msg) {
  if (!cond) {
    throw new Error(`ASSERTION FAILED: ${msg}`);
  }
}

async function main() {
  const chromium = loadChromium();
  const executablePath = resolveBrowserExecutable();
  const browser = await chromium.launch({
    ...(executablePath ? { executablePath } : {}),
    headless: process.env.E2E_HEADLESS !== "false",
    args: ["--no-sandbox", "--disable-gpu"],
  });

  const ts = Date.now();
  const testEmail = `e2e_${ts}@finsight.in`;
  const testPass = "Str0ngPass!2026";
  const newPass = "N3wStr0ngPass!2026";

  try {
    // 1. Landing page, public pages, custom 404, and unauthenticated redirects
    console.log("1. Checking landing page, public pages, 404, and unauthenticated redirects...");
    const anonCtx = await browser.newContext({ viewport: { width: 1280, height: 800 } });
    const anonPage = await anonCtx.newPage();
    anonPage.on("console", (m) => {
      if (m.type() === "error" && !anonPage.url().includes("nonexistent-route-xyz")) {
        consoleErrors.push(`[anon:${anonPage.url()}] ${m.text()}`);
      }
    });
    anonPage.on("pageerror", (e) => pageErrors.push(`[anon] ${e.message}`));

    await anonPage.goto(`${BASE_URL}/`, { waitUntil: "networkidle" });
    const heroText = await anonPage.textContent("body");
    assert(heroText.includes("Personal Finance"), "Landing shows Personal Finance");
    assert(heroText.includes("Minor Finance"), "Landing shows Minor Finance");
    assert(heroText.includes("Parent Finance"), "Landing shows Parent Finance");
    assert(heroText.includes("Business Finance"), "Landing shows Business Finance");

    for (const pubRoute of ["/about", "/privacy", "/terms", "/help", "/forgot-password", "/reset-password"]) {
      const resp = await anonPage.goto(`${BASE_URL}${pubRoute}`, { waitUntil: "domcontentloaded" });
      assert(resp && resp.status() === 200, `Public route ${pubRoute} returned 200`);
    }

    const notFoundResp = await anonPage.goto(`${BASE_URL}/nonexistent-route-xyz`, { waitUntil: "domcontentloaded" });
    assert(notFoundResp && notFoundResp.status() === 404, "Unknown route returns 404");

    for (const privRoute of ["/dashboard", "/select-workspace", "/parent", "/minor", "/business", "/settings"]) {
      await anonPage.goto(`${BASE_URL}${privRoute}`, { waitUntil: "domcontentloaded" });
      await anonPage.waitForURL(/\/login/, { timeout: 10000 });
      assert(anonPage.url().includes("/login"), `Unauthenticated ${privRoute} redirected to /login`);
    }
    await anonCtx.close();

    // 2. Main authenticated context & registration
    const ctx = await browser.newContext({ viewport: { width: 1280, height: 800 } });
    const page = await ctx.newPage();
    page.on("console", (m) => {
      if (m.type() === "error") {
        consoleErrors.push(`[auth:${page.url()}] ${m.text()}`);
      }
    });
    page.on("pageerror", (e) => pageErrors.push(`[auth:${page.url()}] ${e.message}`));

    console.log("2. Testing /register new user...");
    await page.goto(`${BASE_URL}/register`, { waitUntil: "networkidle" });
    await page.locator('input[type="text"]').first().fill("E2E Test User");
    await page.locator('input[type="email"]').fill(testEmail);
    const pwInputs = page.locator('input[type="password"]');
    await pwInputs.nth(0).fill(testPass);
    await pwInputs.nth(1).fill(testPass);
    await page.locator('input[type="checkbox"]').check();
    await page.locator('button[type="submit"]').click();
    await page.waitForURL(/\/select-workspace|\/dashboard/, { timeout: 15000 });

    // Confirm HttpOnly cookies set & NO token in localStorage
    const lsKeys = await page.evaluate(() => Object.keys(window.localStorage));
    assert(!lsKeys.some((k) => k.toLowerCase().includes("token") || k.toLowerCase().includes("jwt")), "No JWT stored in localStorage");

    // 3. Duplicate email rejection
    console.log("3. Testing duplicate email registration rejection...");
    const regAnonCtx = await browser.newContext({ viewport: { width: 1280, height: 800 } });
    const regPage = await regAnonCtx.newPage();
    await regPage.goto(`${BASE_URL}/register`, { waitUntil: "networkidle" });
    await regPage.locator('input[type="text"]').first().fill("Duplicate User");
    await regPage.locator('input[type="email"]').fill(testEmail);
    const rpw = regPage.locator('input[type="password"]');
    await rpw.nth(0).fill(testPass);
    await rpw.nth(1).fill(testPass);
    await regPage.locator('input[type="checkbox"]').check();
    await regPage.locator('button[type="submit"]').click();
    await regPage.waitForSelector('text=/already|exists|registered/i', { timeout: 8000 });

    // 4. Invalid login rejection
    console.log("4. Testing invalid login rejection...");
    await regPage.goto(`${BASE_URL}/login`, { waitUntil: "networkidle" });
    await regPage.locator('input[type="email"]').fill(testEmail);
    await regPage.locator('input[type="password"]').fill("WrongPassword!123");
    await regPage.locator('button[type="submit"]').click();
    await regPage.waitForSelector('text=/invalid|incorrect|failed/i', { timeout: 8000 });

    // 5. Valid login redirect
    console.log("5. Testing valid login...");
    await regPage.locator('input[type="password"]').fill(testPass);
    await regPage.locator('button[type="submit"]').click();
    await regPage.waitForURL(/\/select-workspace|\/dashboard/, { timeout: 15000 });
    await regAnonCtx.close();

    // 6. Workspace creation & switching across all 4 workspace types
    console.log("6. Creating Minor, Parent, and Business workspaces...");
    await page.goto(`${BASE_URL}/select-workspace`, { waitUntil: "networkidle" });

    const createWorkspace = async (name, typeLabel) => {
      await page.getByRole("button", { name: /Create Workspace/i }).first().click();
      await page.locator("#ws-name").fill(name);
      await page.locator('[role="dialog"] button[role="combobox"]').first().click();
      await page.getByRole("option", { name: new RegExp(typeLabel, "i") }).click();
      await page.locator('[role="dialog"] button[type="submit"]').click();
      await page.waitForSelector(`text="${name}"`, { timeout: 10000 });
    };

    await createWorkspace("Kid Wallet", "Minor Finance");
    await createWorkspace("Family Parent Hub", "Parent Finance");
    await createWorkspace("Kiran Kirana Store", "Business Finance");

    const wsBody = await page.textContent("body");
    assert(wsBody.includes("Kid Wallet"), "Created minor workspace visible");
    assert(wsBody.includes("Family Parent Hub"), "Created parent workspace visible");
    assert(wsBody.includes("Kiran Kirana Store"), "Created business workspace visible");

    const openWorkspaceCard = async (cardMatchText, expectedUrlRegex) => {
      await page.goto(`${BASE_URL}/select-workspace`, { waitUntil: "networkidle" });
      const card = page.locator("main div.grid > div", { hasText: cardMatchText }).first();
      await card.getByRole("button", { name: /Open Workspace|Continue Workspace/i }).click();
      await page.waitForURL(expectedUrlRegex, { timeout: 15000 });
    };

    // 7. Personal workspace & reload persistence
    console.log("7. Verifying Personal workspace & reload persistence...");
    await openWorkspaceCard("Personal", /\/dashboard/);
    await page.reload({ waitUntil: "networkidle" });
    assert(page.url().includes("/dashboard"), "Personal dashboard persists across reload");

    // 8. 403 UI guard on workspace mismatch
    console.log("8. Verifying UI 403 restriction when active workspace mismatch...");
    await page.goto(`${BASE_URL}/business`, { waitUntil: "networkidle" });
    const guardText = await page.textContent("body");
    assert(guardText.includes("403"), "Business route renders 403 restriction while Personal workspace is active");

    // 9. Role-aware navigation across all 4 workspaces
    console.log("9. Switching through all 4 workspaces and verifying role-aware sidebar & sub-routes...");
    const switchWsAndCheck = async (cardMatchText, expectedUrlRegex, navLinksToCheck) => {
      await openWorkspaceCard(cardMatchText, expectedUrlRegex);
      const sidebarText = await page.locator("aside").textContent();
      for (const linkInfo of navLinksToCheck) {
        assert(sidebarText.includes(linkInfo.label), `Sidebar shows '${linkInfo.label}'`);
        const navResp = await page.goto(`${BASE_URL}${linkInfo.href}`, { waitUntil: "networkidle" });
        assert(navResp && navResp.status() === 200, `Route ${linkInfo.href} returned HTTP 200`);
        const mainText = await page.locator("main").textContent();
        assert(!/Page Not Found|404\s*[—-]\s*Page/i.test(mainText), `Route ${linkInfo.href} main content is not 404`);
      }
    };

    await switchWsAndCheck("Kid Wallet", /\/minor/, [
      { label: "My Allowance", href: "/minor/allowance" },
      { label: "Spending Limits", href: "/minor/limits" },
      { label: "Approval Requests", href: "/minor/approvals" },
      { label: "Financial Learning", href: "/minor/learning" },
      { label: "Linked Parent", href: "/minor/parent-link" },
    ]);

    await switchWsAndCheck("Family Parent Hub", /\/parent/, [
      { label: "Linked Minors", href: "/parent/minors" },
      { label: "Manage Allowances", href: "/parent/allowances" },
      { label: "Minor Transactions", href: "/parent/minor-transactions" },
      { label: "Spending Controls", href: "/parent/controls" },
      { label: "Pending Approvals", href: "/parent/approvals" },
      { label: "Spending Analytics", href: "/parent/analytics" },
    ]);

    await switchWsAndCheck("Kiran Kirana Store", /\/business/, [
      { label: "Sales", href: "/business/sales" },
      { label: "Inventory", href: "/business/inventory" },
      { label: "Invoices", href: "/business/invoices" },
      { label: "Customers", href: "/business/customers" },
      { label: "Profit and Loss", href: "/business/profit-loss" },
      { label: "Cash Flow", href: "/business/cash-flow" },
    ]);

    await switchWsAndCheck("Personal", /\/dashboard/, [
      { label: "Accounts", href: "/accounts" },
      { label: "Transactions", href: "/transactions" },
      { label: "Categories", href: "/categories" },
      { label: "Expense Analysis", href: "/expense-analysis" },
      { label: "Budgets", href: "/budgets" },
      { label: "Financial Goals", href: "/goals" },
      { label: "Subscriptions", href: "/subscriptions" },
      { label: "Forecasts", href: "/forecasts" },
      { label: "AI Assistant", href: "/assistant" },
    ]);

    // 10. Create account inside Personal workspace
    console.log("10. Creating account in Personal workspace...");
    await page.goto(`${BASE_URL}/accounts`, { waitUntil: "networkidle" });
    await page.getByRole("button", { name: /Add Simulated Account/i }).click();
    await page.locator('input[placeholder*="HDFC Savings Reserve"]').fill("HDFC Primary E2E");
    await page.locator('input[placeholder*="HDFC Bank"]').fill("HDFC Bank");
    await page.locator('input[placeholder*="XX4392"]').fill("XX8842");
    await page.locator('[role="dialog"] button[type="submit"]').click();
    await page.waitForSelector('text="HDFC Primary E2E"', { timeout: 8000 });

    // 10B. TopBar Cmd+K search & Notification Center
    console.log("10B. Testing TopBar Search & Notification Center...");
    await page.locator('header button:has-text("Search")').click();
    await page.waitForSelector('[role="dialog"]', { timeout: 5000 });
    await page.keyboard.press("Escape");
    await page.locator('button[aria-label="Open notifications"]').click();
    await page.waitForSelector('text="Notification Center"', { timeout: 5000 });
    await page.keyboard.press("Escape");

    // 10C. Parent <-> Minor link acceptance + ₹3,000 threshold & cross-user 403
    console.log("10C. Verifying cross-user unauthorized workspace 403 rejection & Parent-Minor link...");
    const sessionData = await page.evaluate(async () => {
      const r = await fetch("/api/auth/session");
      return r.json();
    });
    const user1WsId = sessionData.workspaces[0].id;
    const minorWs = sessionData.workspaces.find((w) => w.workspace_type === "minor");
    const parentWs = sessionData.workspaces.find((w) => w.workspace_type === "parent");
    assert(minorWs && parentWs, "Both minor and parent workspaces found in session");

    const linkResp = await page.evaluate(
      async ({ pId, mId }) => {
        const res = await fetch(`/api/proxy/workspaces/${encodeURIComponent(pId)}/parent/links`, {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "X-Workspace-Id": pId,
            "X-CSRF-Token": decodeURIComponent(
              document.cookie
                .split(";")
                .map((c) => c.trim())
                .find((c) => c.startsWith("finsight_csrf="))
                ?.slice("finsight_csrf=".length) || ""
            ),
          },
          body: JSON.stringify({
            minor_workspace_id: mId,
            allowance_amount_minor: 500000,
            monthly_limit_minor: 1000000,
            approval_threshold_minor: 300000,
          }),
        });
        return { status: res.status, data: await res.json() };
      },
      { pId: parentWs.id, mId: minorWs.id }
    );
    assert(linkResp.status === 201 && linkResp.data.id, `Parent created link: ${linkResp.status}`);

    await openWorkspaceCard("Kid Wallet", /\/minor/);
    await page.goto(`${BASE_URL}/minor/parent-link`, { waitUntil: "networkidle" });
    await page.locator('input[placeholder*="Link ID"]').fill(linkResp.data.id);
    await page.getByRole("button", { name: /Accept Link/i }).click();
    await page.waitForTimeout(700);
    await page.goto(`${BASE_URL}/minor/allowance`, { waitUntil: "networkidle" });
    const allowanceBody = await page.textContent("body");
    assert(allowanceBody.includes("Active Link"), "Minor allowance page shows Active Link after acceptance");

    await openWorkspaceCard("Personal", /\/dashboard/);

    const alienCtx = await browser.newContext({ viewport: { width: 1280, height: 800 } });
    const alienPage = await alienCtx.newPage();
    await alienPage.goto(`${BASE_URL}/register`, { waitUntil: "networkidle" });
    await alienPage.locator('input[type="text"]').first().fill("Alien User");
    await alienPage.locator('input[type="email"]').fill(`alien_${ts}@finsight.in`);
    const apw = alienPage.locator('input[type="password"]');
    await apw.nth(0).fill(testPass);
    await apw.nth(1).fill(testPass);
    await alienPage.locator('input[type="checkbox"]').check();
    await alienPage.locator('button[type="submit"]').click();
    await alienPage.waitForURL(/\/select-workspace|\/dashboard/, { timeout: 15000 });
    const alienStatus = await alienPage.evaluate(async (targetWsId) => {
      const res = await fetch(`/api/proxy/workspaces/${encodeURIComponent(targetWsId)}/accounts`, {
        headers: { "X-Workspace-Id": targetWsId },
      });
      return res.status;
    }, user1WsId);
    assert(alienStatus === 403, `Cross-user workspace access must return 403, got ${alienStatus}`);
    await alienCtx.close();

    // 11. Settings: profile persistence & theme switching
    console.log("11. Testing profile persistence & theme switching in /settings...");
    await page.goto(`${BASE_URL}/settings`, { waitUntil: "networkidle" });
    await page.locator("#settings-fullname").fill("Updated E2E Name");
    await page.getByRole("button", { name: /Save Profile & Preferences/i }).click();
    await page.waitForTimeout(700);
    await page.reload({ waitUntil: "networkidle" });
    const persistedName = await page.locator("#settings-fullname").inputValue();
    assert(persistedName === "Updated E2E Name", `Expected updated name persisted, got: ${persistedName}`);

    await page.getByRole("button", { name: /^Dark$/i }).click();
    await page.waitForTimeout(200);
    const hasDark = await page.evaluate(() => document.documentElement.classList.contains("dark"));
    assert(hasDark, "Dark class applied to <html>");
    await page.reload({ waitUntil: "networkidle" });
    const darkAfterReload = await page.evaluate(() => document.documentElement.classList.contains("dark"));
    assert(darkAfterReload, "Dark theme persisted after page reload");
    await page.getByRole("button", { name: /^Light$/i }).click();

    // 12. Change password via /settings
    console.log("12. Testing Change Password API via /settings...");
    await page.locator("#pw-current").fill(testPass);
    await page.locator("#pw-new").fill(newPass);
    await page.locator("#pw-confirm").fill(newPass);
    await page.getByRole("button", { name: /Update Password/i }).click();
    await page.waitForTimeout(800);

    // 13. Mobile responsiveness & mobile navigation drawer
    console.log("13. Testing 375x812 mobile responsiveness & mobile navigation drawer...");
    await page.setViewportSize({ width: 375, height: 812 });
    await page.goto(`${BASE_URL}/dashboard`, { waitUntil: "networkidle" });
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 2);
    assert(!overflow, "No horizontal overflow on 375px mobile viewport");
    await page.locator('button[aria-label="Open navigation menu"]').click();
    await page.waitForSelector('[role="dialog"]', { timeout: 5000 });
    await page.keyboard.press("Escape");
    await page.setViewportSize({ width: 1280, height: 800 });

    // 14. Logout, JTI revocation & post-logout route blocking
    console.log("14. Testing logout, JTI token revocation & post-logout route block...");
    const cookies = await ctx.cookies();
    const accessCookie = cookies.find((c) => c.name === "finsight_access");
    assert(accessCookie && accessCookie.value, "Found HttpOnly finsight_access cookie before logout");

    await page.locator('button[aria-label="Open profile menu"]').click();
    await page.getByRole("button", { name: /Logout/i }).first().click();
    await page.waitForURL(/\/login/, { timeout: 10000 });

    const revRes = await fetch(`${API_URL}/api/v1/workspaces`, {
      headers: { Authorization: `Bearer ${accessCookie.value}` },
    });
    assert(revRes.status === 401, `Revoked token should return 401, got ${revRes.status}`);

    await page.goto(`${BASE_URL}/dashboard`, { waitUntil: "domcontentloaded" });
    await page.waitForURL(/\/login/, { timeout: 10000 });
    assert(page.url().includes("/login"), "Post-logout access to /dashboard blocked to /login");

    // 15. Re-login with updated password
    console.log("15. Logging in with updated password to confirm persistence...");
    await page.locator('input[type="email"]').fill(testEmail);
    await page.locator('input[type="password"]').fill(newPass);
    await page.locator('button[type="submit"]').click();
    await page.waitForURL(/\/select-workspace|\/dashboard/, { timeout: 15000 });

    await ctx.close();

    const unexpectedErrors = consoleErrors.filter(
      (e) =>
        !e.includes("Failed to load resource: the server responded with a status of 400") &&
        !e.includes("Failed to load resource: the server responded with a status of 401") &&
        !e.includes("Failed to load resource: the server responded with a status of 409")
    );

    console.log("\n=== E2E VERIFICATION SUMMARY ===");
    console.log(`Page errors: ${pageErrors.length}`);
    console.log(`Unexpected console errors: ${unexpectedErrors.length}`);
    if (pageErrors.length > 0) console.error("Page errors:", pageErrors);
    if (unexpectedErrors.length > 0) console.error("Console errors:", unexpectedErrors);

    assert(pageErrors.length === 0, `Expected 0 page errors, got ${pageErrors.length}`);
    assert(unexpectedErrors.length === 0, `Expected 0 unexpected console errors, got ${unexpectedErrors.length}`);
    console.log("ALL E2E SCENARIOS PASSED SUCCESSFULLY!");
  } finally {
    await browser.close();
  }
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
