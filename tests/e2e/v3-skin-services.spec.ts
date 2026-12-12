import { expect, test, type Page } from "@playwright/test";

test.skip(process.env.VITE_V2_VISUAL_SHELL !== "true", "The service catalog uses the V2 shell.");

function service(id: number, health = "healthy", group = "System") {
  return {
    id: `test-service-${id}`, title: `Сервис ${id}`, health, enabled: true,
    dataContract: "future.service.v1", source: "fixture", actions: [], data: {},
    summary: "Длинное описание состояния сервиса и причины последнего сбоя подключения",
    presentation: { category: "system", group, overview: "none", priority: 1, freshnessLabel: "25 сек назад" }
  };
}

async function catalog(page: Page, read: () => ReturnType<typeof service>[]) {
  const snapshot = await (await page.request.get("/api/v1/snapshot?scenario=ha-healthy")).json();
  await page.route("**/api/v1/snapshot**", route => route.fulfill({ json: { ...snapshot, services: read() } }));
  await page.goto("/services?motion=reduced");
  await expect(page.getByTestId("route-services-v2")).toBeVisible();
}

test("an empty or disabled catalog never reports success or reopens old details", async ({ page }) => {
  let services = [service(1, "degraded")];
  await catalog(page, () => services);
  await page.getByRole("button", { name: "Подробнее: Сервис 1" }).tap();
  const sheet = page.getByTestId("service-details-sheet");
  await expect(sheet).toBeVisible();
  services = [{ ...service(1), enabled: false }];
  await page.evaluate(() => document.dispatchEvent(new Event("visibilitychange")));
  const summary = page.getByTestId("services-attention-summary");
  await expect(summary).toContainText("Нет подключённых сервисов");
  await expect(summary.locator("[data-state]")).toHaveAttribute("data-state", "neutral");
  await expect(page.getByTestId("services-all-healthy")).toHaveCount(0);
  await expect(sheet).toHaveCount(0);
  services = [service(1, "degraded")];
  await page.evaluate(() => document.dispatchEvent(new Event("visibilitychange")));
  await expect(page.getByRole("button", { name: "Подробнее: Сервис 1" })).toBeVisible();
  await expect(sheet).toHaveCount(0);
  services = [];
  await page.reload();
  await expect(summary).toContainText("Нет подключённых сервисов");
});

for (const viewport of [{ width: 1280, height: 720 }, { width: 720, height: 1280 }, { width: 390, height: 844 }]) {
  test(`service groups, visibility and touch targets at ${viewport.width}px`, async ({ page }) => {
    await page.setViewportSize(viewport);
    const healthy = Array.from({ length: 5 }, (_, i) => service(i));
    await catalog(page, () => [...healthy, service(5, "healthy", "AVALAR"), service(6, "offline"), service(7, "stale"), service(8, "degraded")]);
    const summary = page.getByTestId("services-attention-summary");
    await expect(summary).toContainText("Требуют внимания · 3");
    await expect(summary).toContainText("В норме 6");
    await expect(summary).toContainText("С ограничениями 1");
    await expect(summary).toContainText("Устаревшие данные 1");
    await expect(summary).toContainText("Нет связи 1");
    await expect(page.getByTestId("route-services-v2")).not.toContainText("25 сек назад");
    const groups = page.getByTestId("services-healthy-groups");
    const system = groups.getByRole("button", { name: "Система 5 сервисов" });
    await expect(system).toHaveAttribute("aria-expanded", "false");
    expect(await system.evaluate(button => !!document.getElementById(button.getAttribute("aria-controls")!))).toBe(true);
    await system.press("Enter");
    await expect(system).toHaveAttribute("aria-expanded", "true");
    const expand = groups.getByRole("button", { name: "Раскрыть все" });
    await expand.tap();
    await expect(groups.locator('[aria-expanded="true"]')).toHaveCount(2);
    await expect(groups.locator(".health-row")).toHaveCount(6);
    const details = groups.getByRole("button", { name: "Подробнее: Сервис 5" });
    // Keep the tap on the name as the expanded list scrolls. Its hit area is
    // provided by the details button, so let Playwright target the containing row.
    const row = groups.getByTestId("health-row-test-service-5");
    const title = row.getByRole("heading", { name: "Сервис 5" });
    await expect(title).toBeVisible();
    const position = await title.evaluate(element => {
      const rowBox = element.closest(".health-row")!.getBoundingClientRect();
      const nameBox = element.getBoundingClientRect();
      return { x: nameBox.left - rowBox.left + nameBox.width / 2, y: nameBox.top - rowBox.top + nameBox.height / 2 };
    });
    await row.tap({ position });
    const sheet = page.getByTestId("service-details-sheet");
    await expect(sheet.getByRole("heading", { name: "Сервис 5" })).toBeVisible();
    await expect(sheet).toContainText("25 сек назад");
    await page.keyboard.press("Escape");
    await expect(details).toBeFocused();

    // The global pressed-button transform must not shrink the hit area between down and up.
    await title.scrollIntoViewIfNeeded();
    const box = (await title.boundingBox())!;
    await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
    await page.mouse.down();
    try {
      expect(await details.evaluate(button => {
        const name = button.closest(".health-row")!.querySelector("h3")!.getBoundingClientRect();
        return document.elementFromPoint(name.x + name.width / 2, name.y + name.height / 2) === button;
      })).toBe(true);
    } finally {
      await page.mouse.up();
    }
    await expect(sheet.getByRole("heading", { name: "Сервис 5" })).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(details).toBeFocused();
    expect(await page.getByTestId("route-services-v2").evaluate(root =>
      [...root.querySelectorAll("button,.health-row__summary span,.collapsible-group__copy")].every(el => {
        const { width, height } = el.getBoundingClientRect();
        return (!el.matches("button") || (width >= 48 && height >= 48)) && el.scrollWidth <= el.clientWidth + 1;
      })
    )).toBe(true);
    await groups.getByRole("button", { name: "Свернуть все" }).tap();
    await expect(groups.locator(".health-row")).toHaveCount(0);
  });
}
