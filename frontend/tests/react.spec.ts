import { test, expect, type Page } from "@playwright/test";
import { randomUUID } from "node:crypto";
import type { accounts } from "../src/services/accounts";
declare global {
  var VashaAccounts: typeof accounts;
}
test.describe.configure({ mode: "parallel" });
test.beforeEach(({ page }) => {
  page.on("pageerror", (error) => {
    throw error;
  });
});
async function signIn(page: Page, name: string, password: string) {
  await page.fill("#username", name);
  await page.fill("#password", password);
  await expect(page.locator("#login-form .submit")).toBeDisabled();
  await page.check("#login-consent");
  await page.click("#login-form .submit");
}
async function start(page: Page, role: "ADMIN" | "USER") {
  await page.goto("/login");
  await page.waitForSelector("#username");
  const secret = randomUUID();
  await page.evaluate(async (secret) => {
    const hash = await VashaAccounts.hashPassword(secret);
    const admin = {
      ...VashaAccounts.list()[0],
      passwordHash: hash,
      change: false,
    };
    VashaAccounts.save([
      admin,
      { ...admin, id: "u2", username: "test", name: "Test User", role: "USER" },
    ]);
  }, secret);
  await signIn(page, role === "ADMIN" ? "admin" : "test", secret);
  await expect(page.locator(".va-welcome")).toBeVisible();
}
async function preference(page: Page, key: string, value: string) {
  await page.click(".vasha-settings-trigger");
  await page.click("[aria-controls=pref-" + key + "]");
  await page.click("button[name=" + key + "][value=" + value + "]");
}
for (const width of [390, 960, 1280]) {
  test("Home and login " + width, async ({ page }) => {
    await page.setViewportSize({ width, height: 850 });
    await page.goto("/");
    await expect(page.locator(".hero")).toBeVisible();
    await page.locator(".system-scene").scrollIntoViewIfNeeded();
    await expect(page.locator(".system-legend button").first()).toBeEnabled();
    await page.locator(".system-legend button").nth(1).click();
    await expect(page.locator(".system-legend button").nth(1)).toHaveAttribute(
      "aria-current",
      "step",
    );
    await preference(page, "motion", "paused");
    await expect(page.locator("html")).toHaveAttribute(
      "data-home-motion",
      "paused",
    );
    await page.goto("/login");
    await page.click("#account-help");
    await expect(page.locator("#recovery-screen")).toBeVisible();
    await page.click("#back-to-login");
    await page.click("#password-toggle");
    await expect(page.locator("#password")).toHaveAttribute("type", "text");
    await page.click("#theme-switch");
    await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
    await signIn(page, "absent", randomUUID());
    await expect(page.locator("#login-status")).not.toBeEmpty();
  });
  for (const role of ["ADMIN", "USER"] as const)
    test(role + " " + width, async ({ page }) => {
      await page.setViewportSize({ width, height: 850 });
      await start(page, role);
      await page.click(".va-session [data-nav=profile]");
      await expect(page.locator("[data-profile-tab]")).toHaveCount(7);
      await expect(page.locator("[data-action=profileEdit]")).toHaveCount(
        role === "ADMIN" ? 1 : 0,
      );
      await page.click(".va-nav [data-nav=analysis]");
      for (const language of ["vi", "en"]) {
        if (language === "en") {
          await preference(page, "theme", "dark");
          await preference(page, "language", "en");
        }
        for (let i = 0; i < 5; i++) {
          await page.locator(".analysis-heading + nav a").nth(i).click();
          await expect(page.locator(".analysis-empty")).toHaveText(
            language === "en"
              ? "No data source connected."
              : "Chưa kết nối nguồn dữ liệu.",
          );
        }
      }
      await page.goto("/dashboard/trends?city=Shanghai");
      await expect(
        page.locator(".analysis-heading + nav [aria-current]"),
      ).toHaveAttribute("href", /section=trends/);
      if (role === "USER") {
        await page.goto("/vasha-admin.html?view=accounts");
        await expect(page.locator(".va-welcome")).toBeVisible();
        await expect(page.locator("[data-action=create]")).toHaveCount(0);
      }
    });
}
test("Policy routes", async ({ page }) => {
  for (const name of ["dieu-khoan", "luu-tru", "quyen-rieng-tu"]) {
    await page.goto("/" + name + ".html");
    await expect(page.locator(".policy-index [aria-current]")).toHaveCount(1);
  }
});
test("Admin profile, account creation and first login", async ({ page }) => {
  await start(page, "ADMIN");
  await page.click(".va-account");
  await page.click("[data-action=profileEdit]");
  await page.click("[data-profile-tab=basic]");
  await page.fill("[data-employee=givenName]", "Test");
  await page.click("[data-action=profileSave]");
  await expect(page.locator("#va-header-name")).toHaveText("Test");
  await page.click(".va-session [data-nav=accounts]");
  await page.click("[data-action=create]");
  const secret = randomUUID();
  await page.fill("[name=name]", "Demo");
  await page.fill("[name=username]", "demo");
  await page.fill("[name=password]", secret);
  await page.click("[data-action=submitForm]");
  await page.click("[data-action=resetPassword]");
  const temp = randomUUID();
  await page.fill("[name=password]", temp);
  await page.click("#va-reset-password button[type=submit]");
  await expect(page.locator("#va-status")).toContainText("Đã cấp");
  await page.click(".va-logout");
  await signIn(page, "demo", temp);
  await expect(page.locator("[name=current_password]")).toBeHidden();
  await page.fill("[name=new_password]", secret);
  await page.fill("[name=confirm_password]", secret);
  await page.click("#change-form .submit");
  await expect(page.locator(".va-welcome")).toBeVisible();
  await expect(page).toHaveURL(/vasha-user/);
});
