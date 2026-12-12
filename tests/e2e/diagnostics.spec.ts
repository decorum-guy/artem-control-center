import { expect, test } from "@playwright/test";
import type { DiagnosticsProblem } from "../../packages/contracts/src/index";
import { diagnosticsProblem, installDiagnosticsFixture } from "./diagnosticsFixture";

const v2Enabled = process.env.VITE_V2_VISUAL_SHELL === "true";

test.describe("owner diagnostics surface", () => {
  test.skip(!v2Enabled, "Run with VITE_V2_VISUAL_SHELL=true for the V2 diagnostics gate.");

  test("attention header reaches concrete problem details and stays within 1280x720", async ({ page }) => {
    await page.route("**/api/v1/access", (route) => route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        schemaVersion: 1,
        revision: 1,
        baseProfile: "read_only",
        effectiveProfile: "read_only",
        temporaryFull: false,
        temporaryFullExpiresAt: null,
        confirmationPolicy: { actionConfirmationRequired: true, mode: "profile_default" },
        pinConfigured: false,
        lockoutUntil: null,
        capabilities: {}
      })
    }));
    await page.route("**/api/v1/actions/avalar/availability", (route) => route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ schemaVersion: 1, actions: {} })
    }));
    await page.route("**/api/v1/actions/system/connectivity/availability", (route) => route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        schemaVersion: 1,
        action: {
          capability: "system.connectivity.restart",
          minimumProfile: "standard",
          effectiveProfile: "read_only",
          allowed: false,
          availability: "profile_blocked",
          activeCorrelationId: null
        }
      })
    }));
    await page.route("**/api/v1/system/update/status", (route) => {
      if (route.request().method() !== "GET") return route.fallback();
      return route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({ schemaVersion: 1, status: "idle" })
      });
    });
    const consoleErrors: string[] = [];
    const httpErrors: string[] = [];
    page.on("console", (message) => {
      if (message.type() === "error") consoleErrors.push(message.text());
    });
    page.on("response", (response) => {
      if (response.status() >= 400) httpErrors.push(`${response.status()} ${response.url()}`);
    });

    await page.goto("/overview");
    const header = page.getByTestId("product-header");
    await expect(header).toBeVisible();
    await expect(page.locator(".v2-header-system")).toContainText("1 требует внимания");
    await page.locator(".v2-header-system").click();
    await expect(page.getByTestId("route-system")).toBeVisible();
    await expect(page.getByTestId("system-problem-details")).toBeVisible();
    await expect(page.getByTestId("system-problem-details")).toContainText("Требуют внимания");
    await expect(page.getByTestId("copy-diagnostics")).toBeVisible();
    await page.getByTestId("copy-diagnostics").click();
    await expect(page.locator("[role='status']").filter({ hasText: /Диагностика|отчёт|подготовить/i }).first()).toBeVisible();

    const dimensions = await page.evaluate(() => ({
      documentWidth: document.documentElement.scrollWidth,
      viewportWidth: document.documentElement.clientWidth
    }));
    expect(dimensions.documentWidth).toBeLessThanOrEqual(dimensions.viewportWidth + 1);
    expect(consoleErrors, httpErrors.join("\n")).toEqual([]);
    expect(httpErrors).toEqual([]);
  });

  test("keeps same-refresh Planning incidents distinct and gives each a bounded label", async ({ page }) => {
    let revision: number | null = null;
    await page.route("**/api/v1/snapshot**", async (route) => {
      const response = await route.fetch();
      const snapshot = await response.json() as { revision: number };
      revision = snapshot.revision;
      await route.fulfill({ response, body: JSON.stringify(snapshot) });
    });

    const sameRefresh = "2026-09-25T21:24:59.530718+00:00";
    const incident = (
      id: string,
      code: string | null,
      title: string,
      summary: string
    ): DiagnosticsProblem => ({
      ...diagnosticsProblem(id, "Дела", "degraded", summary),
      firstObservedAt: sameRefresh,
      lastObservedAt: sameRefresh,
      freshness: null,
      technicalEvidence: {
        kind: "planning-domain",
        source: "planning-status",
        domain: null,
        provider: null,
        providerId: null,
        status: "degraded",
        errorCode: code,
        consecutiveFailures: 0,
        lastAttemptedAt: null,
        lastSuccessfulAt: null,
        observedAt: sameRefresh,
        cacheUsed: false,
        fallbackUsed: null,
        resultStatus: null,
        projectionStatus: null
      },
      subsystem: title
    });
    const problems = [
      incident("planning:planning-status:planning.backup_overdue", "planning.backup_overdue", "Дела", "Дела работает с ограничениями"),
      incident("planning:planning-status:planning.delivery_terminal_failure", "planning.delivery_terminal_failure", "Дела", "Дела работает с ограничениями"),
      incident("planning:planning-status", null, "Дела", "Дела работает с ограничениями")
    ];
    await installDiagnosticsFixture(page, () => {
      if (revision === null) throw new Error("Snapshot revision was not observed");
      return revision;
    }, problems);

    await page.goto("/system");
    const rows = page.locator(".system-problem-row");
    await expect(rows).toHaveCount(3);
    await expect(rows.locator("strong")).toHaveText(["Резервная копия", "Доставка планирования", "Планирование"]);
    await expect(rows.locator(".system-problem-row__copy span")).toHaveText([
      "Резервная копия просрочена",
      "Доставка планирования не подтверждена",
      "Планирование работает с ограничениями"
    ]);
    await expect(rows.filter({ hasText: "Наблюдалось" })).toHaveCount(0);
    await rows.first().getByRole("button", { name: "Показать сырую ошибку" }).click();
    await expect(page.getByLabel("Санитизированная техническая запись")).toHaveValue(new RegExp("lastObservedAt: 2026-09-25T21:24:59"));
  });

  test("diagnostics endpoint exposes a bounded sanitized contract", async ({ request }) => {
    const response = await request.get("/api/v1/diagnostics?scenario=ha-healthy");
    expect(response.ok()).toBeTruthy();
    const payload = await response.json();
    expect(payload.schemaVersion).toBe("diagnostics.v1");
    expect(payload.calendar).toMatchObject({
      fromDate: expect.any(String),
      toDate: expect.any(String),
      resultStatus: expect.any(String),
      itemCount: expect.any(Number)
    });
    expect(JSON.stringify(payload)).not.toMatch(/secret|PRIVATE_EVENT|PRIVATE_REMINDER|PRIVATE_TASK/i);
  });

  test("raw-error Sheet is scoped, selectable, and fits desktop and narrow screens", async ({ page }) => {
    const evidence = {
      kind: "planning-provider", source: null, domain: "calendar", provider: "icloud", providerId: "icloud-safe",
      status: "error", errorCode: "provider_timeout", consecutiveFailures: null, lastAttemptedAt: null,
      lastSuccessfulAt: null, observedAt: "2026-08-25T12:00:00Z", cacheUsed: false, fallbackUsed: false,
      resultStatus: null, projectionStatus: null
    };
    await page.route(/\/api\/v1\/diagnostics(?:\?.*)?$/, (route) => route.fulfill({
      status: 200, contentType: "application/json", body: JSON.stringify({
        schemaVersion: "diagnostics.v1", generatedAt: "2026-08-25T12:00:00Z", buildRevision: "test", mode: "fixtures",
        snapshotRevision: 1, recentTransitions: [], collectorStatus: [], planning: {}, calendar: {}, calendarReads: [], mutationGates: {},
        problems: [{ id: "planning:calendar", subsystem: "Календарь", severity: "error", state: "error", current: true,
          summary: "Календарь сообщил об ошибке", firstObservedAt: null, lastObservedAt: "2026-08-25T12:00:00Z",
          lastHealthyAt: null, freshness: null, correlationCode: "provider_error", technicalEvidence: evidence }]
      })
    }));
    await page.goto("/system");
    await page.getByRole("button", { name: "Показать сырую ошибку" }).click();
    const sheet = page.getByTestId("problem-technical-evidence-sheet");
    await expect(sheet).toContainText("Календарь");
    const field = sheet.getByLabel("Санитизированная техническая запись");
    await expect(field).toHaveValue(/errorCode: provider_timeout/);
    await expect(sheet.getByRole("button", { name: "Копировать" })).toBeVisible();
    await page.setViewportSize({ width: 1280, height: 720 });
    await expect(sheet.getByRole("button", { name: "Копировать" })).toHaveCSS("min-height", "48px");
    await page.setViewportSize({ width: 390, height: 720 });
    const dimensions = await page.evaluate(() => ({ width: document.documentElement.scrollWidth, viewport: document.documentElement.clientWidth }));
    expect(dimensions.width).toBeLessThanOrEqual(dimensions.viewport + 1);
  });
});
