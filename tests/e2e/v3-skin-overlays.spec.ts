import { expect, test } from "@playwright/test";

test.skip(process.env.VITE_V3_VISUAL_SKIN !== "true" || process.env.VITE_V2_VISUAL_SHELL !== "true",
  "Run with the Cabin skin and V2 visual shell.");

test.beforeEach(async ({ page }) => {
  await page.goto("/coffee-diary?motion=reduced");
  await page.getByTestId("coffee-diary-add-bean").press("Enter");
  await expect(page.getByTestId("coffee-diary-bean-sheet")).toBeVisible();
});

test("dragging across the sheet edge preserves a draft, tapping the backdrop dismisses it", async ({ page }) => {
  const sheet = page.getByTestId("coffee-diary-bean-sheet");
  const field = page.getByTestId("coffee-diary-input-name");
  await field.fill("Черновик");
  const box = (await sheet.boundingBox())!;
  const inside = box.x + 70;
  const outside = box.x - 50;
  for (const [start, end] of [[inside, outside], [outside, inside]]) {
    await page.mouse.move(start, box.y + 40);
    await page.mouse.down();
    await page.mouse.move(end, box.y + 40, { steps: 5 });
    await page.mouse.up();
    await expect(field).toHaveValue("Черновик");
  }
  await page.touchscreen.tap(outside, box.y + 40);
  await expect(sheet).toHaveCount(0);
  await expect(page.getByTestId("coffee-diary-add-bean")).toBeFocused();
});

test("nested selection exposes only the active dialog and restores focus one layer at a time", async ({ page }) => {
  await page.setViewportSize({ width: 720, height: 1280 });
  const trigger = page.getByTestId("coffee-diary-input-preferred-drink");
  await trigger.press("Enter");
  const select = page.getByTestId("cc-select-sheet");
  await expect(select.getByRole("option", { selected: true })).toBeFocused();
  await expect(page.getByRole("dialog")).toHaveCount(1);
  await expect(page.getByTestId("coffee-diary-bean-sheet")).toHaveAttribute("inert", "");
  await page.keyboard.press("End");
  await expect(select.getByRole("option").last()).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(select.getByRole("button", { name: "Закрыть" })).toBeFocused();
  await page.keyboard.press("Shift+Tab");
  await expect(select.getByRole("option").last()).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(trigger).toBeFocused();
  await expect(page.getByRole("dialog", { name: "Добавить кофе" })).toBeVisible();
  await expect(page.locator(".app")).toHaveAttribute("inert", "");
  await page.keyboard.press("Escape");
  await expect(page.getByTestId("coffee-diary-add-bean")).toBeFocused();
});

test("the last disclosure stays reachable above the footer when available height shrinks", async ({ page }) => {
  const sheet = page.getByTestId("coffee-diary-bean-sheet");
  const disclosure = sheet.locator("summary");
  for (const viewport of [{ width: 1280, height: 300 }, { width: 480, height: 300 }]) {
    await page.setViewportSize(viewport);
    await disclosure.focus();
    await sheet.locator(".cc-overlay__body").evaluate(node => { node.scrollTop = node.scrollHeight; });
    await expect.poll(async () => disclosure.evaluate(node => {
      const field = node.getBoundingClientRect();
      const footer = node.closest(".cc-overlay")!.querySelector("footer")!.getBoundingClientRect();
      return field.bottom <= footer.top && node.contains(document.elementFromPoint(field.x + field.width / 2, field.y + field.height / 2));
    })).toBe(true);
    await disclosure.tap();
    await expect(sheet.locator("details")).toHaveAttribute("open", "");
    await disclosure.press("Enter");
    await expect(sheet.locator("details")).not.toHaveAttribute("open", "");
  }
});
