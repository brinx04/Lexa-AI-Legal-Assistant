import { expect, test } from "@playwright/test";

// The site built without a backend, as on Vercel: samples only.
// Run with `npm run e2e:demo`.

const PAGES = ["/", "/sample/offer", "/sample/checkout", "/sample/email"];

for (const path of PAGES) {
  test(`${path} says it is a demo and offers nothing that needs a server`, async ({ page }) => {
    const problems: string[] = [];
    page.on("pageerror", (e) => problems.push(e.message));
    page.on("console", (m) => { if (m.type() === "error") problems.push(m.text()); });
    page.on("request", (r) => { if (new URL(r.url()).pathname.startsWith("/api/")) problems.push(r.url()); });
    await page.goto(path, { waitUntil: "networkidle" });

    await expect(page.getByText(/sample demo/i).first()).toBeVisible();
    for (const href of ["/app", "/signin"]) await expect(page.locator(`a[href^="${href}"]`)).toHaveCount(0);
    await expect(page.getByText(/sign in|need an account/i)).toHaveCount(0);
    expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0);
    expect(problems).toEqual([]);
  });
}

test("addresses of the full product lead to a sample, and its API is not there", async ({ page }) => {
  for (const path of ["/app", "/app/compare", "/signin"]) {
    await page.goto(path);
    await expect(page).toHaveURL(/\/sample\/offer$/);
  }
  for (const path of ["/api/proxy/documents", "/api/events", "/api/auth/session"]) {
    expect((await page.request.get(path)).status(), path).toBe(404);
  }
});
