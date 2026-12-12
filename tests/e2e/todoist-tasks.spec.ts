import { expect, test, type Page } from "@playwright/test";
import { unlockTouchLockIfNeeded } from "./touch-lock-test-helpers";

const task = { id: "6Task", project_id: "6Project", content: "Купить кофе", description: "Зёрна", priority: 4, due: { date: "2026-11-06", timezone: null, is_recurring: false, string: "today" } };
async function fixtures(page: Page, options: { writes?: boolean; error?: string } = {}) {
  await page.clock.setFixedTime(new Date("2026-11-06T10:00:00Z"));
  let tasks = [{ ...task }];
  const calls: { path: string; body: Record<string, unknown> }[] = [];
  await page.route("**/api/v1/access", (route) => route.fulfill({ json: { schemaVersion: 1, revision: 1, baseProfile: "standard", effectiveProfile: "standard", temporaryFull: false, temporaryFullExpiresAt: null, pinConfigured: true, lockoutUntil: null, confirmationPolicy: { actionConfirmationRequired: true, mode: "profile_default" }, capabilities: { "todoist.tasks.write": { capability: "todoist.tasks.write", minimumProfile: "standard", effectiveProfile: "standard", allowed: options.writes !== false, availability: options.writes === false ? "profile_blocked" : "allowed" } } } }));
  await page.route("**/api/v1/todoist/**", async (route) => {
    const request = route.request(); const url = new URL(request.url()); const path = url.pathname;
    if (request.method() === "POST") {
      calls.push({ path, body: request.postDataJSON() as Record<string, unknown> });
      if (options.error === "outcome_uncertain") return route.fulfill({ status: 503, json: { detail: options.error } });
      if (path.endsWith("/close")) tasks = [];
      else if (path.endsWith("/move")) tasks[0].project_id = request.postDataJSON().project_id;
      else if (path.endsWith("/6Task")) tasks[0] = { ...tasks[0], ...request.postDataJSON() };
      else tasks.push({ ...task, ...request.postDataJSON(), priority: 5 - Number(String(request.postDataJSON().priority ?? "p4").slice(1)), id: "6NewTask" });
      return route.fulfill({ json: { provider: "todoist", accepted: true } });
    }
    if (path.endsWith("/status")) return route.fulfill({ json: { provider: "todoist", enabled: true, configured: true, activeSource: "todoist", writesEnabled: options.writes !== false } });
    if (options.error && options.error !== "outcome_uncertain" && path.endsWith("/tasks")) return route.fulfill({ status: 502, json: { detail: options.error } });
    return route.fulfill({ json: { provider: "todoist", activeSource: "todoist", generatedAt: "2026-11-06T10:00:00Z", lastSyncedAt: "2026-11-06T10:00:00Z", results: path.endsWith("/projects") ? [{ id: "6Project", name: "Личное" }, { id: "6Other", name: "Работа" }] : tasks, nextCursor: null } });
  });
  await page.goto("/tasks");
  await expect(page.getByTestId("todoist-tasks")).toBeVisible();
  await unlockTouchLockIfNeeded(page);
  return calls;
}

test("Todoist opens all active tasks on entry and restores that view on return", async ({ page }) => {
  const reads: string[] = [];
  page.on("request", request => {
    const url = new URL(request.url());
    if (request.method() === "GET" && url.pathname === "/api/v1/todoist/tasks") reads.push(url.searchParams.get("view")!);
  });
  await fixtures(page);
  await expect(page.locator(".todoist-freshness")).toContainText("Подключён");
  await expect(page.locator(".todoist-freshness")).not.toContainText("Обновлено");
  const period = page.getByLabel("Период задач");
  await expect(period.getByRole("button", { name: "Все", exact: true })).toHaveAttribute("aria-pressed", "true");
  await period.getByRole("button", { name: "Сегодня" }).click();
  await expect.poll(() => reads.at(-1)).toBe("today");
  await page.goto("/home");
  await page.goto("/tasks");
  await expect(period.getByRole("button", { name: "Все", exact: true })).toHaveAttribute("aria-pressed", "true");
  await expect.poll(() => reads.at(-1)).toBe("all");
  expect(reads[0]).toBe("all");
});

async function chooseField(page: Page, name: string, value: string, label: string) {
  if (process.env.VITE_V3_VISUAL_SKIN === "true" && process.env.VITE_V2_VISUAL_SHELL === "true") {
    const trigger = page.getByRole("button", { name: new RegExp(`^${name} ·`) });
    await trigger.tap();
    await page.getByRole("option", { name: label, exact: true }).tap();
    await expect(trigger).toHaveAccessibleName(`${name} · ${label}`);
  } else {
    await page.getByLabel(name, { exact: true }).selectOption(value);
  }
}

test("filters fit in one landscape row and stay reachable after rotation", async ({ page }) => {
  await fixtures(page);
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.setViewportSize({ width: 1280, height: 720 });
  const controls = page.locator(".todoist-controls");
  await expect(controls).toBeVisible();
  expect(await controls.evaluate(node => node.clientHeight)).toBeLessThanOrEqual(60);
  await page.setViewportSize({ width: 720, height: 1280 });
  expect(await controls.evaluate(node => node.scrollWidth <= node.clientWidth)).toBe(true);
  await chooseField(page, "Проект", "6Other", "Работа");
  await expect(controls.getByRole("button", { name: "Обновить" })).toBeEnabled();
});

test("incomplete due date remains visible beside the submit action and sends no request", async ({ page }) => {
  const calls = await fixtures(page);
  await page.getByRole("button", { name: "Новая задача" }).tap();
  await page.getByLabel("Название", { exact: true }).fill("Проверить фильтры");
  await page.getByRole("button", { name: "Без времени" }).tap();
  const submit = page.getByRole("button", { name: "Сохранить", exact: true });
  await submit.press("Enter");
  await expect(page.getByRole("alert")).toBeInViewport();
  await expect(submit).toBeFocused();
  expect(calls).toHaveLength(0);
});

for (const theme of ["day", "night"]) {
  test(`Todoist touch geometry and mutations at 1280x720 ${theme}`, async ({ page }, testInfo) => {
    const calls = await fixtures(page);
    await page.goto(`/tasks?theme=${theme}`);
    await expect(page.getByTestId("todoist-tasks")).toBeVisible();
    await unlockTouchLockIfNeeded(page);
    await expect(page.getByText("Купить кофе", { exact: true })).toBeVisible();
    await expect(page.getByText(/P1 · Личное/)).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
    // Translated entry frames can produce fractional bounds for a 48px button.
    await page.getByTestId("todoist-tasks").evaluate(async element => {
      const route = element.closest(".v2-route-content") ?? element;
      await Promise.all(route.getAnimations({ subtree: true }).filter(animation => animation.effect?.getTiming().iterations === 1)
        .map(animation => animation.finished.catch(() => undefined)));
    });
    for (const control of await page.getByTestId("todoist-tasks").locator("button,select").all()) {
      const box = await control.boundingBox();
      expect(box?.height).toBeGreaterThanOrEqual(48);
      expect(box?.width).toBeGreaterThanOrEqual(48);
    }
    await page.screenshot({ path: testInfo.outputPath(`todoist-${theme}.png`), fullPage: true });
    await page.getByRole("button", { name: "Новая задача" }).click();
    await page.getByLabel("Название", { exact: true }).fill("Заказать фильтры");
    await chooseField(page, "Приоритет", "p2", "p2");
    await chooseField(page, "Проект задачи", "6Other", "Работа");
    await page.getByRole("button", { name: "Сохранить", exact: true }).click();
    await expect(page.getByText("Заказать фильтры", { exact: true })).toBeVisible();
    await page.getByRole("button", { name: /Купить кофе P1/ }).click();
    await page.getByLabel("Описание", { exact: true }).fill("Обновлено");
    await page.getByRole("button", { name: "Сохранить", exact: true }).click();
    await expect(page.getByRole("dialog")).toHaveCount(0);
    await page.getByRole("button", { name: /Купить кофе P1/ }).click();
    await chooseField(page, "Проект задачи", "6Other", "Работа");
    await expect(page.getByRole("button", { name: "Сохранить", exact: true })).toHaveCount(0);
    await page.getByRole("button", { name: "Перенести в проект" }).click();
    await expect(page.getByRole("dialog")).toHaveCount(0);
    await page.getByRole("button", { name: "Завершить: Купить кофе", exact: true }).click();
    await expect(page.getByText("Активных задач в этом разделе нет.")).toBeVisible();
    expect(calls.map((call) => call.path)).toEqual(["/api/v1/todoist/tasks", "/api/v1/todoist/tasks/6Task", "/api/v1/todoist/tasks/6Task/move", "/api/v1/todoist/tasks/6Task/close"]);
    expect(calls[0].body).toMatchObject({ priority: "p2", project_id: "6Other" });
    expect(calls[1].body).toEqual({ description: "Обновлено" });
  });
}
for (const error of ["offline", "invalid_token", "rate_limited", "outcome_uncertain"]) {
  test(`honest ${error} state without live Todoist`, async ({ page }) => {
    const calls = await fixtures(page, { error });
    if (error === "outcome_uncertain") {
      await page.getByRole("button", { name: "Завершить: Купить кофе", exact: true }).click();
      await expect(page.getByText(/Исход команды неизвестен/)).toBeVisible(); expect(calls).toHaveLength(1);
      await expect(page.getByText("Купить кофе", { exact: true })).toBeVisible();
    } else await expect(page.getByRole("alert")).toBeVisible();
  });
}
test("read-only controls are disabled", async ({ page }) => {
  const calls = await fixtures(page, { writes: false });
  await expect(page.getByRole("button", { name: "Новая задача" })).toBeDisabled();
  await expect(page.getByRole("button", { name: "Завершить: Купить кофе", exact: true })).toBeDisabled(); expect(calls).toHaveLength(0);
});
