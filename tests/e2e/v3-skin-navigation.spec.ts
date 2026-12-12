import { expect, test } from "@playwright/test";

test.skip(process.env.VITE_V3_VISUAL_SKIN !== "true" || process.env.VITE_V2_VISUAL_SHELL !== "true"
  || process.env.VITE_OVERVIEW_V2_ENABLED !== "true", "The production overview and Cabin shell must be enabled.");

test("temporary access, battery, weather and controls stay separate after resizing", async ({ page }) => {
  await page.route("**/api/v1/access", route => route.fulfill({ json: {
    schemaVersion: 1, revision: 1, baseProfile: "standard", effectiveProfile: "full",
    temporaryFull: true, temporaryFullExpiresAt: new Date(Date.now() + 900_000).toISOString(),
    pinConfigured: true, lockoutUntil: null, capabilities: {}
  } }));
  await page.route("**/api/v1/system/battery", route => route.fulfill({ json: {
    percentage: 100, charging: true, pluggedIn: true
  } }));
  await page.goto("/overview?motion=reduced");
  const header = page.getByTestId("product-header");
  await expect(header.getByTestId("temporary-access-indicator")).toBeVisible();
  await expect(header.locator(".cc-header-battery")).toHaveText("100%");
  await expect(header.locator(".weather-summary__temperature")).toHaveText(/\d+°/);
  await page.evaluate(() => document.fonts.ready);

  for (const [width, height] of [[1280,720], [1024,600], [740,414], [640,360], [720,1280], [390,844], [320,640]]) {
    await page.setViewportSize({ width, height });
    await expect.poll(() => header.evaluate(el => {
      const bad: string[] = [];
      const parts = Array.from(el.querySelectorAll<HTMLElement>(
        ".v2-header-time, .cc-header-battery, .temporary-access-chip, button:not(.temporary-access-chip button)"
      )).filter(part => part.clientWidth);
      for (const [index, part] of parts.entries()) {
        const rect = part.getBoundingClientRect();
        if (rect.left < 0 || rect.right > innerWidth + 1 || part.scrollWidth > part.clientWidth + 1) bad.push(part.className);
        if (part.matches("button") && Math.min(rect.width, rect.height) < 48) bad.push("small " + part.className);
        for (const other of parts.slice(index + 1)) {
          const box = other.getBoundingClientRect();
          if (Math.min(rect.right, box.right) > Math.max(rect.left, box.left) + 1
            && Math.min(rect.bottom, box.bottom) > Math.max(rect.top, box.top) + 1) {
            bad.push(part.className + " overlaps " + other.className);
          }
        }
      }
      const route = document.querySelector(".v2-route-content")!.getBoundingClientRect();
      if (route.bottom > innerHeight + 1 || route.height < 120) bad.push("route outside viewport");
      return bad;
    }), { message: `header layout at ${width} × ${height}` }).toEqual([]);
  }
});

test("device links scroll and move focus without activating a device or changing history", async ({ page }) => {
  const commands: string[] = [];
  page.on("request", request => {
    if (request.method() === "POST" && request.url().includes("/api/v1/actions/")) commands.push(request.url());
  });
  await page.goto("/overview?motion=reduced");
  const links = page.getByRole("navigation", { name: "Быстрый переход к устройству" });
  await expect(links).toBeVisible();
  const length = await page.evaluate(() => history.length);
  for (const [width, height] of [[1280,720], [720,1280], [390,844]]) {
    await page.setViewportSize({ width, height });
    await expect(page.getByTestId("route-overview-v2")).toHaveAttribute("data-layout-profile", width > height ? "landscape" : "portrait");
    const station = links.getByRole("button", { name: /Станция Mini 2/ });
    await station.tap();
    const card = page.getByRole("group", { name: "Станция Mini 2", exact: true });
    await expect(card).toBeFocused();
    await expect(card).toBeInViewport({ ratio: .7 });
    await links.getByRole("button", { name: /Кофемашина/ }).press("Enter");
    const coffee = page.getByRole("group", { name: "Кофемашина", exact: true });
    await expect(coffee).toBeFocused();
    await expect(coffee).toHaveCSS("outline-style", "solid");
    await expect(coffee).toBeInViewport({ ratio: .7 });
  }
  expect(commands).toEqual([]);
  expect(await page.evaluate(() => history.length)).toBe(length);
  await expect(page).toHaveURL(/\/overview\?/);
});

test("repeat taps return to the top without adding phantom Back entries", async ({ page }) => {
  await page.goto("/overview?motion=reduced");
  const home = page.getByRole("link", { name: "Дом", exact: true });
  await home.tap();
  await home.tap();
  await page.goBack();
  await expect(page.getByTestId("route-overview-v2")).toBeVisible();
  await page.getByRole("button", { name: /Перейти к виджету «Станция Mini 2»/ }).tap();
  const content = page.locator(".v2-route-content");
  await expect.poll(() => content.evaluate(el => el.scrollTop)).toBeGreaterThan(0);
  await page.getByRole("link", { name: "Обзор", exact: true }).tap();
  await expect.poll(() => content.evaluate(el => el.scrollTop)).toBe(0);
});

test("section picker keeps a single accessible close button in landscape", async ({ page }) => {
  await page.goto("/overview");
  for (const [width, height] of [[1280,720], [640,360]]) {
    await page.setViewportSize({ width, height });
    const opener = page.getByRole("button", { name: "Все разделы" });
    await opener.tap();
    const sheet = page.getByRole("dialog", { name: "Разделы" });
    await expect(sheet.getByRole("button")).toHaveCount(1);
    await expect(sheet.getByRole("link")).toHaveCount(13);
    await expect(sheet.locator(".cc-overlay__footer")).toHaveCount(0);
    const targets = await sheet.locator("a, button").evaluateAll(items =>
      items.map(item => item.getBoundingClientRect()).every(box => Math.min(box.width, box.height) >= 48));
    expect(targets).toBe(true);
    await page.keyboard.press("Escape");
    await expect(opener).toBeFocused();
  }
});
