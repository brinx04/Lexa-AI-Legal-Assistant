import { expect, test } from "@playwright/test";

// What a visitor without an account does. No API or database is running, so
// this also proves that the samples need neither.

test("a visitor opens a sample, opens a finding and sees its sentence in the text", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("link", { name: "Try a sample" }).first().click();
  await expect(page).toHaveURL(/\/sample\/offer$/);

  const card = page.locator("#f-0");
  await card.getByRole("button").first().click();
  await expect(card.getByText("Why it matters")).toBeVisible(); // the explanation, on a phone too
  await expect(card.locator("button").first()).toBeInViewport({ ratio: 0.9 });

  const quoteButton = card.getByRole("button").nth(1);
  const quote = (await quoteButton.locator("q, blockquote, .serif").first().innerText()).replace(/[“”"]/g, "").trim();
  await quoteButton.click();
  await expect(page.locator("#ev-0")).toBeInViewport();
  const highlight = page.locator('mark[data-active="true"]').first();
  await expect(highlight).toBeInViewport();
  const marked = await highlight.innerText();
  expect(quote).toContain(marked.trim().slice(0, 40));
});

for (const id of ["checkout", "offer", "email"]) {
  test(`the ${id} sample works without an account`, async ({ page }) => {
    const problems: string[] = [];
    page.on("pageerror", (e) => problems.push(e.message));
    page.on("request", (r) => { if (r.url().includes("/api/proxy") || r.url().includes("/api/events")) problems.push(r.url()); });
    await page.goto(`/sample/${id}`);
    await expect(page.locator("#f-0")).toBeVisible();
    await page.getByRole("tab", { name: /^Ask/ }).filter({ visible: true }).click();
    await expect(page.getByText("New questions need an account.")).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0);
    expect(problems).toEqual([]);
  });
}

test("the workspace still needs an account", async ({ page }) => {
  await page.goto("/app");
  await expect(page).toHaveURL(/\/signin/);
  expect((await page.request.get("/api/proxy/documents")).status()).toBe(401);
});
