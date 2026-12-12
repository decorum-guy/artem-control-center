import { describe, expect, it } from "vitest";
import type { DashboardSnapshot, DiagnosticsReport, PlanningHealthIssue } from "@artem/contracts";
import { emptyPlanningFixture, planningFixtures } from "./planningFixtures";
import {
  attentionSummary,
  copyDiagnosticsText,
  currentProblemsForSnapshot,
  diagnosticsFallbackCopyText,
  diagnosticsSupportText,
  problemOwnerSummary,
  problemOwnerTitle,
  problemTechnicalEvidenceText
} from "./problemModel";

it.each([
  [1, "1 требует внимания"], [2, "2 требуют внимания"], [11, "11 требуют внимания"],
  [21, "21 требует внимания"], [111, "111 требуют внимания"]
] as const)("inflects the attention count %i", (count, label) => {
  expect(attentionSummary(count)).toBe(label);
});

function snapshot(overrides: Partial<DashboardSnapshot> = {}): DashboardSnapshot {
  return {
    revision: 1,
    generatedAt: "2026-08-25T12:00:00Z",
    mode: "fixtures",
    fixtureScenario: "test",
    services: [],
    planning: planningFixtures.healthy,
    ...overrides
  };
}

function report(overrides: Partial<DiagnosticsReport> = {}): DiagnosticsReport {
  return {
    schemaVersion: "diagnostics.v1",
    generatedAt: "2026-08-25T12:00:00Z",
    buildRevision: "test-revision",
    mode: "fixtures",
    snapshotRevision: 1,
    problems: [],
    recentTransitions: [],
    collectorStatus: [{ collector: "snapshot", status: "ok", code: null }],
    planning: {
      schemaVersion: "planning.panel.v1",
      sourceStatus: "current",
      lastSyncedAt: "2026-08-25T11:59:00Z",
      staleAfter: null,
      remindersCount: 0,
      tasksCount: 0,
      calendarCount: 0,
      cacheUsed: false,
      providers: []
    },
    calendar: {
      scopeType: "PROJECTION_SCOPE",
      fromDate: "unknown",
      toDate: "unknown",
      requestFromUtc: null,
      requestToUtc: null,
      view: null,
      timezone: "Europe/Moscow",
      observedAt: "2026-08-25T12:00:00Z",
      lastSyncedAt: "2026-08-25T11:59:00Z",
      resultStatus: "success_empty",
      itemCount: 0,
      sourceCount: 0,
      calendarCount: 0,
      sourceStatus: "current",
      cacheUsed: false,
      fallbackUsed: false,
      projectionStatus: "empty",
      projectionScope: "planning_snapshot_calendar_today_upcoming",
      providers: []
    },
    calendarReads: [],
    mutationGates: {
      writesEnabled: false,
      coffeeActionsEnabled: false,
      coffeeTimingWritesEnabled: false,
      coffeeNotificationWritesEnabled: false,
      planningReminderMutationsEnabled: false,
      planningTaskMutationsEnabled: false,
      planningCalendarMutationsEnabled: false
    },
    ...overrides
  };
}

describe("owner diagnostics problem model", () => {
  it("does not turn ordinary offline ROG state into a problem", () => {
    const rog = {
      id: "rog_g703gi", title: "ROG", enabled: true, dataContract: "device.v1",
      health: "offline" as const, source: "unavailable" as const, summary: "sleeping", actions: [], data: {}
    };
    expect(currentProblemsForSnapshot(snapshot({ services: [rog] }))).toEqual([]);
    expect(currentProblemsForSnapshot(snapshot({ services: [{ ...rog, data: { lastError: "health_unreachable" } }] }))).toEqual([]);
    expect(currentProblemsForSnapshot(snapshot({ services: [{ ...rog, data: { lastError: "health_unreachable_persistent" } }] }))[0])
      .toMatchObject({ id: "service:rog_g703gi", state: "offline" });
    expect(currentProblemsForSnapshot(snapshot({ services: [{ ...rog, data: { lastError: "wake_timeout" } }] }))[0])
      .toMatchObject({ id: "service:rog_g703gi", state: "offline" });
  });

  it("keeps sleeping/hibernating ROG quiet and blocks invented lastError strings", () => {
    const base = { id: "rog_g703gi", title: "ROG", enabled: true, dataContract: "device.v1", health: "degraded" as const, source: "live" as const, summary: "ignored", actions: [] };
    for (const data of [{ status: "sleeping", lastError: null }, { status: "hibernating", lastError: null }, { lastError: "PRIVATE_COMMAND_CANARY" }]) {
      expect(currentProblemsForSnapshot(snapshot({ services: [{ ...base, data }] }))).toEqual([]);
    }
    for (const lastError of ["wake_timeout", "wol_send_failed", "ssh_timeout"]) {
      expect(currentProblemsForSnapshot(snapshot({ services: [{ ...base, data: { lastError } }] }))).toHaveLength(1);
    }
  });

  it("retains healthy ROG action failures as degraded incidents", () => {
    const base = { id: "rog_g703gi", title: "ROG", enabled: true, dataContract: "device.v1", health: "healthy" as const, source: "live" as const, summary: "online", actions: [] };
    for (const lastError of ["sleep_timeout", "hibernate_timeout", "action_failed"]) {
      expect(currentProblemsForSnapshot(snapshot({ services: [{ ...base, data: { lastError } }] }))).toMatchObject([{ subsystem: "ROG", state: "degraded" }]);
    }
    expect(currentProblemsForSnapshot(snapshot({ services: [{ ...base, data: { lastError: null } }] }))).toEqual([]);
    expect(currentProblemsForSnapshot(snapshot({ services: [{ ...base, data: { lastError: "PRIVATE_EXCEPTION_CANARY" } }] }))).toEqual([]);
  });

  it("does not expose internal Planning labels in the fallback", () => {
    const planning = {
      ...planningFixtures.healthy,
      health: {
        lastAttemptedAt: null,
        lastSuccessfulAt: null,
        consecutiveFailures: 1,
        domains: [],
        issues: [{ source: "projects" as const, status: "degraded" as const, consecutiveFailures: 1, lastAttemptedAt: null, lastSuccessfulAt: null, errorCode: null, affectsDataFreshness: true }]
      }
    };
    const problems = currentProblemsForSnapshot(snapshot({ planning }));
    expect(problems).toHaveLength(1);
    expect(problems[0].subsystem).toBe("Задачи");
  });

  it("deduplicates Calendar, retains independent Tasks, and keeps operational Дела attribution", () => {
    const planning = {
      ...planningFixtures.healthy,
      sourceStatus: "degraded" as const,
      health: {
        lastAttemptedAt: null, lastSuccessfulAt: null, consecutiveFailures: 1, domains: [],
        issues: [
          { source: "calendar" as const, status: "stale" as const, consecutiveFailures: 1, lastAttemptedAt: null, lastSuccessfulAt: null, errorCode: null, affectsDataFreshness: true },
          { source: "tasks" as const, status: "degraded" as const, consecutiveFailures: 1, lastAttemptedAt: null, lastSuccessfulAt: null, errorCode: null, affectsDataFreshness: true },
          { source: "planning-status" as const, status: "degraded" as const, consecutiveFailures: 1, lastAttemptedAt: null, lastSuccessfulAt: null, errorCode: "planning.backup_overdue", affectsDataFreshness: false }
        ]
      },
      providerStatuses: [{ ...planningFixtures.healthy.providerStatuses[0], provider: "icloud" as const, status: "error" as const }]
    };
    const problems = currentProblemsForSnapshot(snapshot({ planning }));
    expect(problems.map((item) => item.id)).toEqual(["planning:calendar", "planning:tasks", "planning:planning-status:planning.backup_overdue"]);
    expect(new Set(problems.map((item) => item.id)).size).toBe(problems.length);
    expect(problems[2].technicalEvidence).toMatchObject({
      source: "planning-status",
      errorCode: "planning.backup_overdue"
    });
    const broad = currentProblemsForSnapshot(snapshot({ planning: { ...planningFixtures.healthy, sourceStatus: "stale" as const } }));
    expect(broad).toMatchObject([{ subsystem: "Дела" }]);
  });

  it("keeps simultaneous operational Planning incidents distinct and browser-safe", () => {
    const planning = {
      ...planningFixtures.healthy,
      health: {
        lastAttemptedAt: null,
        lastSuccessfulAt: null,
        consecutiveFailures: 0,
        issues: [
          { source: "planning-status" as const, status: "degraded" as const, consecutiveFailures: 0, lastAttemptedAt: null, lastSuccessfulAt: null, errorCode: "planning.backup_overdue", affectsDataFreshness: false },
          { source: "planning-status" as const, status: "degraded" as const, consecutiveFailures: 0, lastAttemptedAt: null, lastSuccessfulAt: null, errorCode: "planning.outbox_stuck", affectsDataFreshness: false }
        ],
        domains: []
      }
    };
    const problems = currentProblemsForSnapshot(snapshot({ planning }));
    expect(problems.map((item) => item.id)).toEqual([
      "planning:planning-status:planning.backup_overdue",
      "planning:planning-status:planning.outbox_stuck"
    ]);
    expect(problems.map((item) => item.technicalEvidence?.errorCode)).toEqual([
      "planning.backup_overdue",
      "planning.outbox_stuck"
    ]);

    const unsafeIssue = {
      source: "planning-status" as const,
      status: "degraded" as const,
      consecutiveFailures: 0,
      lastAttemptedAt: null,
      lastSuccessfulAt: null,
      errorCode: "https://private.example/secret",
      affectsDataFreshness: false
    } as unknown as PlanningHealthIssue;
    const unsafePlanning = {
      ...planningFixtures.healthy,
      health: {
        lastAttemptedAt: null,
        lastSuccessfulAt: null,
        consecutiveFailures: 0,
        issues: [unsafeIssue],
        domains: []
      }
    };
    const unsafeProblem = currentProblemsForSnapshot(snapshot({ planning: unsafePlanning }))[0];
    expect(unsafeProblem.id).toBe("planning:planning-status");
    expect(unsafeProblem.technicalEvidence?.errorCode).toBeNull();
  });

  it("gives the physical Planning incident IDs distinct bounded owner copy", () => {
    const planning = {
      ...planningFixtures.healthy,
      health: {
        lastAttemptedAt: null,
        lastSuccessfulAt: null,
        consecutiveFailures: 0,
        issues: [
          { source: "planning-status" as const, status: "degraded" as const, consecutiveFailures: 0, lastAttemptedAt: null, lastSuccessfulAt: null, errorCode: "planning.backup_overdue", affectsDataFreshness: false },
          { source: "planning-status" as const, status: "degraded" as const, consecutiveFailures: 0, lastAttemptedAt: null, lastSuccessfulAt: null, errorCode: "planning.delivery_terminal_failure", affectsDataFreshness: false },
          { source: "planning-status" as const, status: "degraded" as const, consecutiveFailures: 0, lastAttemptedAt: null, lastSuccessfulAt: null, errorCode: null, affectsDataFreshness: false }
        ],
        domains: []
      }
    };
    const problems = currentProblemsForSnapshot(snapshot({ planning }));
    expect(problems).toHaveLength(3);
    expect(new Set(problems.map((problem) => problem.id)).size).toBe(3);
    expect(problems.map(problemOwnerTitle)).toEqual(["Резервная копия", "Доставка планирования", "Планирование"]);
    expect(problems.map(problemOwnerSummary)).toEqual([
      "Резервная копия просрочена",
      "Доставка планирования не подтверждена",
      "Планирование работает с ограничениями"
    ]);
  });

  it("formats only the fixed sanitized technical record for copying", () => {
    const text = problemTechnicalEvidenceText({
      id: "planning:calendar", subsystem: "Календарь", severity: "error", state: "error", current: true,
      summary: "Календарь сообщил об ошибке", firstObservedAt: null, lastObservedAt: "2026-08-25T12:00:00Z",
      lastHealthyAt: null, freshness: null, correlationCode: "provider_error",
      technicalEvidence: { kind: "planning-provider", source: null, domain: "calendar", provider: "icloud", providerId: "icloud-safe", status: "error", errorCode: "provider_timeout", consecutiveFailures: null, lastAttemptedAt: null, lastSuccessfulAt: null, observedAt: null, cacheUsed: false, fallbackUsed: false, resultStatus: null, projectionStatus: null }
    });
    expect(text).toContain("errorCode: provider_timeout");
    expect(text).not.toContain("PRIVATE_CALENDAR_TITLE_CANARY");
  });
  it("keeps a healthy snapshot at zero current problems", () => {
    expect(currentProblemsForSnapshot(snapshot())).toEqual([]);
  });

  it("maps an unhealthy service to a concrete problem and counts it once", () => {
    const service = {
      id: "home-assistant",
      title: "Home Assistant",
      enabled: true,
      dataContract: "service.health.v1",
      health: "offline" as const,
      source: "unavailable" as const,
      summary: "ignored raw summary",
      actions: [],
      data: {}
    };
    const problems = currentProblemsForSnapshot(snapshot({ services: [service] }));
    expect(problems).toHaveLength(1);
    expect(problems[0]).toMatchObject({ id: "service:home-assistant", subsystem: "Home Assistant", state: "offline" });
  });

  it("represents stale Planning and provider errors without requiring currentness", () => {
    const stale = { ...planningFixtures.healthy, sourceStatus: "stale" as const };
    expect(currentProblemsForSnapshot(snapshot({ planning: stale }))).toContainEqual(expect.objectContaining({ id: "planning:source", state: "stale" }));

    const providerError = {
      ...planningFixtures.healthy,
      providerStatuses: planningFixtures.healthy.providerStatuses.map((provider) => ({ ...provider, status: "error" as const }))
    };
    expect(currentProblemsForSnapshot(snapshot({ planning: providerError }))).toContainEqual(expect.objectContaining({ state: "error" }));
  });

  it("uses the server-provided domain identity instead of generic Planning attribution", () => {
    const planning = {
      ...planningFixtures.healthy,
      sourceStatus: "degraded" as const,
      health: {
        lastAttemptedAt: "2026-08-25T12:00:00Z",
        lastSuccessfulAt: "2026-08-25T11:59:00Z",
        consecutiveFailures: 2,
        issues: [{
          source: "tasks" as const,
          status: "degraded" as const,
          consecutiveFailures: 2,
          lastAttemptedAt: "2026-08-25T12:00:00Z",
          lastSuccessfulAt: "2026-08-25T11:59:00Z",
          errorCode: null,
          affectsDataFreshness: true
        }],
        domains: []
      }
    };
    const problems = currentProblemsForSnapshot(snapshot({ planning }));
    expect(problems).toContainEqual(expect.objectContaining({ id: "planning:tasks", subsystem: "Задачи", state: "degraded" }));
    expect(problems).not.toContainEqual(expect.objectContaining({ id: "planning:source" }));
  });

  it("keeps support text deterministic and excludes private fields from the formatter", () => {
    const first = diagnosticsSupportText(report({
      problems: [{
        id: "service:home-assistant",
        subsystem: "Home Assistant",
        severity: "error",
        state: "offline",
        current: true,
        summary: "Home Assistant недоступен",
        firstObservedAt: "2026-08-25T12:00:00Z",
        lastObservedAt: "2026-08-25T12:00:00Z",
        lastHealthyAt: null,
        freshness: null,
        correlationCode: "service_health_offline"
      }]
    }));
    expect(first).toBe(diagnosticsSupportText(report({
      problems: [{
        id: "service:home-assistant",
        subsystem: "Home Assistant",
        severity: "error",
        state: "offline",
        current: true,
        summary: "Home Assistant недоступен",
        firstObservedAt: "2026-08-25T12:00:00Z",
        lastObservedAt: "2026-08-25T12:00:00Z",
        lastHealthyAt: null,
        freshness: null,
        correlationCode: "service_health_offline"
      }]
    })));
    expect(first).not.toContain("PRIVATE_EVENT_TITLE_CANARY");
    expect(first).not.toContain("super-secret-ha-token-canary");
  });

  it("supports clipboard success and a deterministic denied-clipboard fallback", async () => {
    const clipboard = { writeText: async () => undefined };
    expect(await copyDiagnosticsText("safe-report", clipboard)).toBe(true);
    expect(await copyDiagnosticsText("safe-report", { writeText: async () => { throw new Error("denied"); } })).toBe(false);
    expect(await copyDiagnosticsText("safe-report", null)).toBe(false);
  });

  it("describes the fallback action without promising a download", () => {
    expect(diagnosticsFallbackCopyText).toContain("Выделите отчёт");
    expect(diagnosticsFallbackCopyText).toContain("скопируйте его вручную");
    expect(diagnosticsFallbackCopyText).not.toContain("скачать");
  });

  it("does not treat an empty Planning projection as an error", () => {
    const current = { ...emptyPlanningFixture, sourceStatus: "current" as const, calendar: { ...emptyPlanningFixture.calendar, today: [], upcoming: [] } };
    expect(currentProblemsForSnapshot(snapshot({ planning: current }))).toEqual([]);
  });
});
