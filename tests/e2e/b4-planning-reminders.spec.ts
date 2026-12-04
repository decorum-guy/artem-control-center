import { expect, test } from "@playwright/test";
import { unlockTouchLockIfNeeded } from "./touch-lock-test-helpers";

test("native Alice reminders move and disappear on the opened page", async ({ page }) => {
  const target = {
    id: "synthetic-alice-reminder",
    title: "Тестовое напоминание Алисы",
    dueAt: "2026-11-26T16:00:00+03:00",
    timezone: "Europe/Moscow",
    repeats: false
  };
  let items = [target];
  const methods: string[] = [];
  await page.route("**/api/v1/station/reminders", (route) => {
    methods.push(route.request().method());
    return route.fulfill({ json: { status: "fresh", observedAt: "2026-11-24T00:35:00Z", items } });
  });
  await page.clock.install({ time: new Date("2026-11-24T02:30:00Z") });
  await page.goto("/reminders");
  const alice = page.getByRole("region", { name: "Напоминания Алисы" });
  await expect(alice.getByText(target.title)).toBeVisible();
  await expect(alice.getByText("16:00", { exact: false })).toBeVisible();

  items = [{ ...target, dueAt: "2026-11-26T16:15:00+03:00" }];
  await page.clock.fastForward(11_000);
  await expect(alice.getByText("16:15", { exact: false })).toBeVisible();
  items = [];
  await page.clock.fastForward(11_000);
  await expect(alice.getByText(target.title)).toHaveCount(0);
  await expect(alice.getByText("Активных напоминаний Алисы нет.")).toBeVisible();
  expect(methods.length).toBeGreaterThanOrEqual(3);
  expect(new Set(methods)).toEqual(new Set(["GET"]));
});

test("only Alice controls are shown and reminder presets cross midnight in Moscow", async ({ page }) => {
  await page.clock.setFixedTime(new Date("2026-11-24T20:45:00Z"));
  const observedAt = "2026-11-24T20:45:00Z";
  const version = "b".repeat(64);
  const id = "a".repeat(64);
  const title = "Тестовый список";
  const changes: { method: string; dueLocal: string }[] = [];
  let items: { id: string; title: string; dueAt: string; timezone: string; repeats: boolean; version: string }[] = [];

  await page.route(/\/api\/v1\/station\/reminders(?:\/[a-f0-9]+)?$/, (route) => {
    const request = route.request();
    if (request.method() !== "GET") {
      expect(request.headers()["x-panel-intent"]).toBe("station-reminders");
      const body = request.postDataJSON();
      changes.push({ method: request.method(), dueLocal: body.dueLocal });
      if (request.method() === "POST") expect(body.title).toBe(title);
      if (request.method() === "PATCH") expect(body.expectedVersion).toBe(version);
      items = [{ id, title, dueAt: `${body.dueLocal}:00+03:00`, timezone: "Europe/Moscow", repeats: false, version }];
    }
    return route.fulfill({ json: { status: "fresh", items, observedAt, canCreate: true, canReschedule: true } });
  });
  await page.goto("/reminders");
  await unlockTouchLockIfNeeded(page);
  const section = page.getByRole("region", { name: "Напоминания Алисы" });
  await section.getByRole("button", { name: "Добавить" }).click();
  const editor = page.getByTestId("alice-reminder-editor");
  await editor.getByLabel("О чём напомнить").fill(title);
  for (const [label, expected] of [["Через час", "00:45"], ["Через 2 часа", "01:45"], ["Через 3 часа", "02:45"], ["Через 30 минут", "00:15"]]) {
    await editor.getByRole("button", { name: label, exact: true }).click();
    await expect(editor.getByLabel("Дата")).toHaveValue("2026-11-25");
    await expect(editor.getByLabel("Время (МСК)")).toHaveValue(expected);
    await expect(editor.getByRole("button", { name: label, exact: true })).toHaveAttribute("aria-pressed", "true");
  }
  expect(changes).toHaveLength(0);
  await editor.getByRole("button", { name: "Сохранить" }).click();
  await expect(section.getByText(title)).toBeVisible();
  await expect(page.getByTestId("planning-reminder-mutation-gate")).toHaveCount(0);
  await expect(page.getByTestId("planning-reminder-list")).toHaveCount(0);
  await section.getByRole("button", { name: "Изменить" }).click();
  await editor.getByLabel("Дата").fill("2026-11-27");
  await editor.getByLabel("Время (МСК)").fill("18:20");
  await editor.getByRole("button", { name: "Сохранить" }).click();
  await expect(section.getByText("18:20", { exact: false })).toBeVisible();
  expect(changes).toEqual([
    { method: "POST", dueLocal: "2026-11-25T00:15" },
    { method: "PATCH", dueLocal: "2026-11-27T18:20" }
  ]);
});

for (const [state, response, label] of [
  ["404", { status: 404 }, "Источник Алисы не настроен"],
  ["legacy null", { json: null }, "Источник Алисы не настроен"],
  ["auth", { json: { status: "auth_required", items: [], observedAt: null } }, "Нужно восстановить вход в Яндекс"],
  ["failed", { status: 503 }, "Не удалось связаться с панелью"]
] as const) {
  test(`keeps Alice on /reminders after ${state}`, async ({ page }) => {
    const planningReads: string[] = [];
    page.on("request", (request) => {
      if (new URL(request.url()).pathname.startsWith("/api/v1/planning/reminders")) planningReads.push(request.url());
    });
    await page.route("**/api/v1/station/reminders", (route) => route.fulfill(response));
    await page.goto("/reminders");
    const native = page.getByRole("region", { name: "Напоминания Алисы" });
    await expect(native).toContainText(label);
    await expect(native.getByRole("button", { name: "Добавить" })).toHaveCount(0);
    await expect(page.getByTestId("planning-reminder-list")).toHaveCount(0);
    expect(planningReads).toEqual([]);
  });
}

test("states that the next occurrence is unknown for a recurring reminder", async ({ page }) => {
  await page.route("**/api/v1/station/reminders", (route) => route.fulfill({ json: {
    status: "fresh", observedAt: "2026-11-24T00:35:00Z", items: [
      { id: "a", title: "Повторяющееся напоминание", dueAt: null, timezone: "Europe/Moscow", repeats: true }
    ]
  } }));
  await page.goto("/reminders");
  const row = page.getByRole("region", { name: "Напоминания Алисы" }).getByRole("listitem");
  await expect(row).toContainText("Ближайшее время неизвестно");
  await expect(row.locator("time")).toHaveCount(0);
});

for (const viewport of [{ width: 1280, height: 720 }, { width: 720, height: 1280 }]) {
  test(`keeps reminders anchored across repeated failures at ${viewport.width}×${viewport.height}`, async ({ page }) => {
    const observedAt = "2026-11-24T02:30:00Z";
    const sample = {
      id: "geometry-fixture", title: "Тестовая строка", version: "a".repeat(64),
      dueAt: "2026-11-25T03:00:00Z", timezone: "Europe/Moscow", repeats: false
    };
    let items: typeof sample[] = [];
    let outcome: "fresh" | "stale" | "partial" | "http" = "fresh";
    let reads = 0;
    await page.route("**/api/v1/station/reminders", (route) => {
      reads++;
      return outcome === "http" ? route.fulfill({ status: 503 }) : route.fulfill({
        json: { status: outcome, observedAt, items, canCreate: outcome === "fresh", canReschedule: outcome === "fresh" }
      });
    });
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.setViewportSize(viewport);
    await page.clock.install({ time: new Date("2026-11-24T02:30:00Z") });
    await page.goto("/reminders");
    await unlockTouchLockIfNeeded(page);
    const section = page.getByTestId("alice-reminders");
    const empty = page.getByTestId("alice-reminders-empty");
    const status = section.locator("[role=status]");
    const add = section.getByRole("button", { name: "Добавить" });
    await expect(empty).toHaveText("Активных напоминаний Алисы нет.");
    const position = async (target: typeof empty) => target.evaluate((el) => el.getBoundingClientRect().top);
    await expect(section).not.toContainText("Проверено");
    const initialEmpty = await position(empty);
    await add.focus();

    outcome = "http";
    await page.clock.fastForward(10_100);
    await expect(section).toHaveAttribute("data-status", "transport_error");
    await expect(add).toBeFocused();
    await expect(add).toBeDisabled();
    await expect(status).toBeEmpty();
    await expect(empty).toHaveText("Активных напоминаний Алисы нет.");
    await page.clock.fastForward(3_600);
    await expect(status).toBeEmpty();
    await page.clock.fastForward(10_100);
    await expect.poll(() => reads).toBeGreaterThanOrEqual(3);
    await page.clock.fastForward(3_600);
    await expect(status).toHaveText("Не удалось обновить список");
    await expect(empty).toHaveText("В последнем списке напоминаний не было.");
    expect(await position(empty)).toBe(initialEmpty);

    await page.clock.fastForward(10_100);
    await expect(status).toHaveText("Не удалось обновить список");
    expect(await position(empty)).toBe(initialEmpty);
    outcome = "fresh";
    await page.clock.fastForward(10_100);
    await expect(empty).toHaveText("Активных напоминаний Алисы нет.");
    await page.clock.fastForward(1_900);
    await expect(status).toBeEmpty();
    expect(await position(empty)).toBe(initialEmpty);

    items = [sample];
    await page.clock.fastForward(10_100);
    const row = section.locator("li");
    await expect(row).toContainText(sample.title);
    await row.getByRole("button", { name: "Изменить" }).click();
    const editor = page.getByTestId("alice-reminder-editor");
    const field = editor.getByLabel("Время (МСК)");
    await field.fill("18:42");
    await field.focus();
    const initialRow = await position(row);
    for (const [degraded, warning] of [
      ["stale", "Нет свежих данных"],
      ["partial", "Яндекс вернул неполный список"]
    ] as const) {
      outcome = degraded;
      await page.clock.fastForward(10_100);
      await expect(section).toHaveAttribute("data-status", degraded);
      await page.clock.fastForward(3_600);
      await expect(status).toHaveText(warning);
      await expect(field).toBeFocused();
      await expect(field).toHaveValue("18:42");
      await expect(editor.getByRole("button", { name: "Сохранить" })).toBeDisabled();
      expect(await position(row)).toBe(initialRow);

      outcome = "http";
      await page.clock.fastForward(10_100);
      await expect(section).toHaveAttribute("data-status", "transport_error");
      await page.clock.fastForward(1_900);
      await expect(status).toHaveText(warning);
      await expect(editor.getByRole("button", { name: "Сохранить" })).toBeDisabled();

      outcome = degraded;
      await page.clock.fastForward(10_100);
      await expect(section).toHaveAttribute("data-status", degraded);
      await expect(status).toHaveText(warning);

      outcome = "fresh";
      await page.clock.fastForward(10_100);
      await expect(section).toHaveAttribute("data-status", "fresh");
      await page.clock.fastForward(1_900);
      await expect(status).toBeEmpty();
      await expect(field).toBeFocused();
      await expect(field).toHaveValue("18:42");
      expect(await position(row)).toBe(initialRow);
    }
  });
}

test("V3 reminder fields use themed touch controls inside the sheet", async ({ page }) => {
  test.skip(process.env.VITE_V3_VISUAL_SKIN !== "true", "Requires V3");
  await page.setViewportSize({ width: 720, height: 1280 });
  await page.route("**/api/v1/station/reminders", (route) => route.fulfill({ json: {
    status: "fresh", observedAt: "2026-11-25T12:00:00Z", canCreate: true, voiceTargetConfigured: true, items: []
  } }));
  for (const theme of ["day", "night"]) {
    await page.goto(`/reminders?theme=${theme}`);
    await page.getByTestId("alice-reminders").getByRole("button", { name: "Добавить" }).click();
    const editor = page.getByTestId("alice-reminder-editor");
    const fields = editor.locator("input");
    await expect(fields).toHaveCount(3);
    for (const field of await fields.all()) {
      await expect(field).toHaveCSS("border-radius", "10px");
      await expect(field).toHaveCSS("color-scheme", theme === "day" ? "light" : "dark");
      expect((await field.boundingBox())!.height).toBeGreaterThanOrEqual(48);
      await expect(field).not.toHaveCSS("background-color", "rgb(255, 255, 255)");
    }
    await editor.getByRole("button", { name: /^Повтор ·/ }).click();
    await page.getByRole("option", { name: "Каждую неделю" }).click();
    await expect(editor.getByRole("button", { name: /^Повтор ·/ })).toHaveText(/Каждую неделю/);
  }
});

test("expires single reminders locally and deletes another from the list after confirmation", async ({ page }) => {
  const now = new Date("2026-11-30T13:54:59Z");
  await page.clock.install({ time: now });
  const version = "b".repeat(64);
  const nextId = "c".repeat(64);
  const soon = { id: "a".repeat(64), title: "Близкое напоминание", dueAt: "2026-11-30T13:55:02Z",
    timezone: "Europe/Moscow", repeats: false, version };
  let items = [soon, { ...soon, id: nextId, title: "Напоминание для удаления", dueAt: "2026-11-30T15:00:00Z" },
    { ...soon, id: "e".repeat(64), title: "Повторяющаяся серия", repeats: true }];
  let deletions = 0;
  await page.route(/\/api\/v1\/station\/reminders(?:\/[a-f0-9]+)?$/, (route) => {
    if (route.request().method() === "DELETE") {
      expect(route.request().url()).toContain(nextId);
      expect(route.request().postDataJSON().expectedVersion).toBe(version);
      deletions += 1;
      items = items.filter((item) => item.id !== nextId);
    }
    return route.fulfill({ json: { status: "fresh", observedAt: now.toISOString(),
      items, canDelete: true, canEdit: true } });
  });
  await page.goto("/reminders");
  await unlockTouchLockIfNeeded(page);
  const list = page.getByTestId("alice-reminders");
  await expect(list.getByText(soon.title)).toBeVisible();
  await page.clock.fastForward(4000);
  await expect(list.getByText(soon.title)).toHaveCount(0);
  await expect(list.getByText("Повторяющаяся серия")).toBeVisible();
  const row = list.getByRole("listitem").filter({ hasText: "Напоминание для удаления" });
  await row.getByRole("button", { name: "Удалить", exact: true }).click();
  await expect(page.getByTestId("alice-reminder-editor")).toHaveCount(0);
  const confirmation = page.getByTestId("alice-reminder-delete");
  await expect(confirmation).toBeVisible();
  expect(deletions).toBe(0);
  await confirmation.getByRole("button", { name: "Подтвердить удаление" }).click();
  await expect(row).toHaveCount(0);
  expect(deletions).toBe(1);
});
