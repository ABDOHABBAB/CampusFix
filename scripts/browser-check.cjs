const { chromium } = require(process.env.CAMPUSFIX_PLAYWRIGHT || "playwright");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const base = process.env.CAMPUSFIX_URL || "http://127.0.0.1:5055";

async function verify() {
  fs.mkdirSync("evidence", { recursive: true });
  const browser = await chromium.launch({
    executablePath: process.env.CAMPUSFIX_BROWSER,
    args: ["--no-sandbox", "--disable-gpu", "--no-proxy-server"],
  });
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 960 } });
    await page.goto(base);
    assert.match(await page.title(), /CampusFix/);
    await page.screenshot({ path: "evidence/01-landing.png" });
    async function signIn(user, password) {
      const logout = page.getByRole("button", { name: "Sign out" });
      if (await logout.count()) await Promise.all([page.waitForURL(base + "/"), logout.click()]);
      await page.goto(base + "/login");
      await page.getByLabel("Email address").fill(user + "@campusfix.demo");
      await page.getByLabel("Password").fill(password);
      await page.getByRole("button", { name: "Sign in", exact: true }).click();
      await page.waitForURL("**/dashboard");
    }
    async function click(name) {
      await Promise.all([
        page.waitForNavigation(),
        page.getByRole("button", { name, exact: true }).click(),
      ]);
    }
    async function shows(text) {
      await page.getByText(text, { exact: true }).first().waitFor();
    }
    await signIn("student", "Student123!");
    await page.getByRole("link", { name: "Report a problem" }).first().click();
    await page.getByLabel("Title").fill("Projector loses HDMI signal");
    await page.locator("select[name=category]").selectOption("it");
    const room = await page.locator("select[name=room] option").filter({ hasText: "Lecture Hall 101" }).getAttribute("value");
    await page.locator("select[name=room]").selectOption(room);
    await page.getByLabel("Device or network").fill("Lecture hall projector");
    await page.locator("select[name=failure]").selectOption("Equipment");
    await page.getByLabel("Affected users").fill("42");
    await page.getByLabel("Description").fill("The projector loses its HDMI signal within a minute of starting a lecture.");
    await page.getByLabel("Interrupts teaching").check();
    await page.screenshot({ path: "evidence/02-projector-report.png", fullPage: true });
    await click("Submit report");
    await page.waitForURL(/\/requests\/\d+$/);
    const request = page.url();
    await signIn("admin", "Admin123!");
    await page.goto(request);
    await page.locator("select[name=status]").selectOption("Under Review");
    await click("Update status");
    assert.match(await page.locator(".rank").innerText(), /^Lina Farid/);
    await page.goto(base + "/settings");
    await page.locator("select[name=priority_policy]").selectOption("Teaching impact");
    await page.locator("select[name=assignment_policy]").selectOption("Longest available");
    await click("Save settings");
    await page.goto(base + "/requests?sort=recommendation");
    await page.getByText("Projector loses HDMI signal", { exact: true }).waitFor();
    await page.goto(request);
    assert.match(await page.locator(".rank").innerText(), /^Samir Ali/);
    await page.screenshot({ path: "evidence/03-review-and-recommendations.png", fullPage: true });
    await page.locator("select[name=tech]").selectOption({ label: "Lina Farid" });
    await click("Assign technician");
    page.once("dialog", dialog => dialog.accept());
    await click("Undo");
    await shows("Command Undone");
    await page.locator("select[name=tech]").selectOption({ label: "Samir Ali" });
    await click("Assign technician");
    await signIn("technician", "Tech123!");
    await page.goto(base + "/notifications");
    await shows("RequestAssigned");
    await page.goto(request);
    await page.setViewportSize({ width: 390, height: 844 });
    await click("Accept job");
    await click("Start work");
    await page.getByLabel("Progress update").fill("Reproduced the signal dropout with the existing cable.");
    await click("Post progress update");
    await page.getByLabel("Repair notes").fill("Replaced the HDMI cable and verified stable projection for ten minutes.");
    await click("Mark resolved");
    await shows("Request Resolved");
    await page.screenshot({ path: "evidence/04-mobile-repair.png", fullPage: true });
    await page.setViewportSize({ width: 1440, height: 960 });
    await signIn("student", "Student123!");
    await page.goto(base + "/notifications");
    await shows("RequestResolved");
    await page.goto(request);
    await click("Confirm repair");
    await shows("Request Closed");
    await page.screenshot({ path: "evidence/05-confirmed-closure.png", fullPage: true });
    await signIn("admin", "Admin123!");
    await page.goto(base + "/analytics");
    await shows("Average time to resolution");
    await page.screenshot({ path: "evidence/06-analytics.png", fullPage: true });
    console.log("Browser projector workflow passed across all three roles.");
  } finally {
    await browser.close();
  }
}

verify().catch(error => { console.error(error); process.exitCode = 1; });

