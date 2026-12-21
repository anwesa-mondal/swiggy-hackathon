import { test, expect, type Page } from "@playwright/test";
async function connect(page: Page, role = "Student") {
  const origin = process.env.PW_API_ORIGIN;
  if (!origin || !/^http:\/\/127\.0\.0\.1:\d+$/.test(origin))
    throw Error("Run the isolated preview_campus --check-browser harness.");
  await page.routeWebSocket("**/gateway/campus-bids/live*", (socket) =>
    socket.close(),
  );
  await page.route("**/gateway/**", async (route) => {
    const path = new URL(route.request().url()).pathname.replace(
      "/gateway",
      "/api/v1",
    );
    const url = new URL(route.request().url());
    const response = await route.fetch({ url: origin + path + url.search });
    await route.fulfill({ response });
  });
  await page.addInitScript((r) => {
    sessionStorage.setItem("preview-role", r);
  }, role);
  await page.goto("/");
}
test("remember the campus gate, share a cart, unlock a tier, plan and track food", async ({
  browser,
  page,
}) => {
  await connect(page);
  await page.getByRole("button", { name: "Main Gate", exact: true }).click();
  await expect(page.getByRole("link", { name: "Swiggy Campus" })).toBeVisible();
  await page.reload();
  await expect(page.getByRole("button", { name: /Main Gate/ })).toBeVisible();
  await page.getByRole("link", { name: /Join shared cart/ }).click();
  await page.getByRole("button", { name: "Add", exact: true }).first().click();
  await expect(page.getByText("Restaurant minimum reached")).toBeVisible();
  await page.getByRole("button", { name: "Confirm group order" }).click();
  await expect(page.getByRole("button", { name: /Mock pay/ })).toBeVisible();
  await page.getByRole("link", { name: "Campus Bids", exact: true }).click();
  await page.getByRole("button", { name: "Compare meals" }).first().click();
  const bid = page
    .locator('[data-slot="card"]')
    .filter({ hasText: "Wow! China" });
  await expect(bid).toContainText("9 meals committed");
  const second = await browser.newPage({
    viewport: { width: 390, height: 844 },
  });
  await connect(second, "Friend");
  await second
    .getByRole("button", { name: "Kaveri Hostel Gate", exact: true })
    .click();
  await second.goto(page.url());
  await expect(second.getByText("9 meals committed")).toBeVisible();
  await bid.getByRole("button", { name: "Lock my meal" }).click();
  await page.getByRole("checkbox").check();
  await page.getByRole("button", { name: "Confirm commitment" }).click();
  await expect(second.getByText("10 meals committed")).toBeVisible({
    timeout: 15000,
  });
  const overflow = await second.evaluate(() =>
    Array.from(document.querySelectorAll("*"))
      .filter((el) => el.getBoundingClientRect().right > innerWidth + 1)
      .map((el) => el.tagName + "." + el.className)
      .slice(0, 12),
  );
  expect(overflow).toEqual([]);
  await second.close();
  await page.getByRole("link", { name: "Chat to Cart", exact: true }).click();
  await page
    .getByRole("textbox", { name: "Message Chat to Cart" })
    .fill(
      "Pizza and a chocolate cake for 5 people. Total budget 2000 rupees. Reserve 500 rupees for cake and the remaining 1500 for pizza.",
    );
  await page.getByRole("button", { name: "Send message" }).click();
  await expect(
    page.getByRole("heading", { name: "Food for 5 people" }),
  ).toBeVisible({ timeout: 60000 });
  const increase = page
    .getByRole("button", { name: /Increase .*Pizza|Increase .*Supreme/i })
    .first();
  const itemName = (await increase.getAttribute("aria-label"))!.replace(
    "Increase ",
    "",
  );
  await increase.click();
  const qty = page
    .getByRole("button", { name: "Decrease " + itemName })
    .locator("..")
    .locator("b");
  await expect(qty).toHaveText("3");
  await page.getByRole("button", { name: "Decrease " + itemName }).click();
  await expect(qty).toHaveText("2");
  await page.reload();
  await expect(qty).toHaveText("2");
  await expect(
    page.getByRole("tab", { name: "premium", exact: true }),
  ).toBeVisible();
  await page.getByText("Browse dishes and lock items").click();
  await page.getByRole("button", { name: "Lock item" }).last().click();
  await expect(
    page.getByRole("button", { name: "Unlock" }).first(),
  ).toBeVisible();
  await page.getByRole("button", { name: "Swap", exact: true }).first().click();
  await expect(page.getByRole("dialog")).toBeVisible();
  await page.keyboard.press("Escape");
  await page.getByRole("button", { name: "Create shared carts" }).click();
  await expect(
    page.getByRole("link", { name: "Open shared cart 1", exact: true }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Review mock checkout" }).click();
  await page.getByRole("button", { name: /Confirm mock payment/ }).click();
  await page.getByRole("button", { name: "Track order" }).click();
  await expect(
    page.getByText("confirmed", { exact: true }).first(),
  ).toBeVisible();
});
