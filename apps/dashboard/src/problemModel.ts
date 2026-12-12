import type {
  DashboardSnapshot,
  DiagnosticsProblem,
  DiagnosticsProblemState,
  DiagnosticsTechnicalEvidence,
  PlanningHealthIssue,
  ServiceSnapshot
} from "@artem/contracts";
import type { StatusTone } from "./ShellPrimitives";

export function attentionSummary(count: number): string {
  const singular = count % 10 === 1 && count % 100 !== 11;
  return `${count} ${singular ? "требует" : "требуют"} внимания`;
}

export const diagnosticsFallbackCopyText = "Буфер обмена недоступен. Выделите отчёт и скопируйте его вручную.";

const serviceLabels: Record<string, string> = {
  "home-assistant": "Home Assistant",
  "coffee-machine": "Кофемашина",
  kettle: "Чайник",
  "alice-tg-bot": "AliceTG",
  "avalar.main.website": "AVALAR Main",
  "avalar.stage.website": "AVALAR Stage",
  rog_g703gi: "ROG",
  "rog-g703-psu": "Монитор питания ASUS ROG",
  "panel-runtime": "Control Center runtime"
};

const planningIssueLabels: Record<PlanningHealthIssue["source"], string> = {
  reminders: "Напоминания",
  tasks: "Задачи",
  calendar: "Календарь",
  projects: "Задачи",
  "planning-status": "Дела"
};

const rogIncidentErrorCodes = new Set([
  "companion_health_failed", "companion_hibernate_failed", "companion_sleep_failed", "companion_response_too_large",
  "hibernate_timeout", "health_unreachable_persistent", "invalid_companion_response", "rog_g703_not_configured", "ssh_action_rejected",
  "ssh_client_unavailable", "ssh_identity_file_missing", "ssh_invalid_response", "ssh_known_hosts_file_missing",
  "ssh_output_too_large", "ssh_timeout", "ssh_transport_failed", "sleep_timeout", "wake_timeout", "wol_send_failed", "action_failed"
]);
export function serviceNeedsAttention(service: ServiceSnapshot): boolean {
  if (!service.enabled) return false;
  if (service.id !== "rog_g703gi") return service.health !== "healthy";
  const code = (service.data as Record<string, unknown>).lastError;
  return typeof code === "string" && rogIncidentErrorCodes.has(code);
}
const safePlanningIssueCodePattern = /^[a-z][a-z0-9_.-]{0,127}$/;

function diagnosticsStateForPlanningIssue(
  status: PlanningHealthIssue["status"]
): Extract<DiagnosticsProblemState, "offline" | "degraded" | "stale"> | null {
  switch (status) {
    case "unavailable": return "offline";
    case "degraded":
    case "stale": return status;
    case "retrying": return null;
  }
}

function stateForHealth(service: ServiceSnapshot): Extract<DiagnosticsProblemState, "checking" | "offline" | "degraded" | "stale"> {
  if ((service.data as Record<string, unknown>)?.initialHealthCheckPending === true) return "checking";
  return service.health === "offline" || service.health === "stale" ? service.health : "degraded";
}

function stateSummary(subsystem: string, state: DiagnosticsProblemState): string {
  switch (state) {
    case "checking": return `${subsystem} · ожидаем первую проверку`;
    case "offline": return `${subsystem} недоступен`;
    case "stale": return `${subsystem} показывает устаревшее состояние`;
    case "error": return `${subsystem} сообщил об ошибке`;
    case "recovered": return `${subsystem} восстановлен`;
    default: return `${subsystem} работает с ограничениями`;
  }
}

function problem(
  id: string,
  subsystem: string,
  state: Exclude<DiagnosticsProblemState, "recovered">,
  observedAt: string,
  freshness: string | null = null
): DiagnosticsProblem {
  return {
    id,
    subsystem,
    severity: state === "checking" ? "info" : state === "offline" || state === "error" ? "error" : "warning",
    state,
    current: true,
    summary: stateSummary(subsystem, state),
    firstObservedAt: observedAt,
    lastObservedAt: observedAt,
    lastHealthyAt: null,
    freshness,
    correlationCode: `${id.split(":")[0]}_${state}`
  };
}

function safePlanningIssueCode(value: unknown): string | null {
  return typeof value === "string" && safePlanningIssueCodePattern.test(value) ? value : null;
}

function planningProblemId(issue: PlanningHealthIssue, ownerSource: string): string {
  const prefix = "planning:planning-status:";
  const code = safePlanningIssueCode(issue.errorCode);
  if (issue.source !== "planning-status" || code === null) return `planning:${ownerSource}`;
  if (code.length <= 120 - prefix.length) return `${prefix}${code}`;
  let hash = 0x811c9dc5;
  for (const character of code) {
    hash ^= character.codePointAt(0) ?? 0;
    hash = Math.imul(hash, 0x01000193) >>> 0;
  }
  return `${prefix}hash-${hash.toString(16).padStart(8, "0")}`;
}

function planningIssueEvidence(
  issue: PlanningHealthIssue,
  planning: NonNullable<DashboardSnapshot["planning"]>,
  observedAt: string,
  ownerSource: string
): DiagnosticsTechnicalEvidence {
  return {
    kind: "planning-domain",
    source: issue.source,
    domain: ownerSource === "reminders" || ownerSource === "tasks" || ownerSource === "calendar" ? ownerSource : null,
    provider: null,
    providerId: null,
    status: issue.status,
    errorCode: safePlanningIssueCode(issue.errorCode),
    consecutiveFailures: Math.max(0, Math.min(1000, issue.consecutiveFailures)),
    lastAttemptedAt: issue.lastAttemptedAt,
    lastSuccessfulAt: issue.lastSuccessfulAt,
    observedAt,
    cacheUsed: planning.sourceStatus === "stale" || planning.sourceStatus === "offline",
    fallbackUsed: null,
    resultStatus: null,
    projectionStatus: null
  };
}

export function currentProblemsForSnapshot(
  snapshot: Pick<DashboardSnapshot, "services" | "planning" | "generatedAt">
): DiagnosticsProblem[] {
  const problems = new Map<string, DiagnosticsProblem>();
  const add = (next: DiagnosticsProblem) => { problems.set(next.id, next); };
  for (const service of snapshot.services) {
    if (!serviceNeedsAttention(service)) continue;
    const subsystem = serviceLabels[service.id] ?? (service.title.trim() || service.id);
    const current = problem(`service:${service.id}`, subsystem, stateForHealth(service),
      snapshot.generatedAt, service.presentation?.freshnessLabel ?? null);
    if (service.dataContract === "music.connection.v1" || service.id === "bedroom-ble-light-strip") current.summary = service.summary;
    add(current);
  }

  const planning = snapshot.planning;
  const planningIssues = planning?.health?.issues ?? [];
  const ownerPlanningIssues = planningIssues.filter((issue) => diagnosticsStateForPlanningIssue(issue.status) !== null);
  const hasDataPlanningIssue = ownerPlanningIssues.some((issue) => issue.affectsDataFreshness !== false);
  if (planning && planning.sourceStatus !== "current" && !hasDataPlanningIssue) {
    add(problem(
      "planning:source",
      "Дела",
      planning.sourceStatus,
      snapshot.generatedAt,
      planning.lastSyncedAt
    ));
  }
  for (const issue of planningIssues) {
    const state = diagnosticsStateForPlanningIssue(issue.status);
    if (state === null) continue;
    const subsystem = planningIssueLabels[issue.source];
    const ownerSource = issue.source === "projects" ? "tasks" : issue.source;
    add(problem(
      planningProblemId(issue, ownerSource),
      subsystem,
      state,
      snapshot.generatedAt,
      issue.lastSuccessfulAt
    ));
    const id = planningProblemId(issue, ownerSource);
    const current = problems.get(id);
    if (current) {
      problems.set(id, {
        ...current,
        technicalEvidence: planningIssueEvidence(issue, planning!, snapshot.generatedAt, ownerSource)
      });
    }
  }
  const hasCalendarIssue = planningIssues.some((issue) => issue.source === "calendar" && diagnosticsStateForPlanningIssue(issue.status) !== null);
  for (const provider of planning?.providerStatuses ?? []) {
    if (provider.status !== "error" && provider.status !== "stale") continue;
    const state = provider.status;
    const subsystem = "Календарь";
    const id = /^[a-z0-9][a-z0-9._:-]{0,127}$/.test(provider.id)
      ? provider.id
      : "redacted";
    add(problem(
      hasCalendarIssue ? "planning:calendar" : `calendar-provider:${id}`,
      subsystem,
      state,
      snapshot.generatedAt,
      provider.lastSyncedAt
    ));
  }
  return [...problems.values()];
}

export function problemStateLabel(state: DiagnosticsProblemState): string {
  switch (state) {
    case "checking": return "Проверяем";
    case "offline": return "Недоступен";
    case "stale": return "Устарело";
    case "error": return "Ошибка";
    case "recovered": return "Восстановлено";
    default: return "Ограничено";
  }
}

const planningProblemCopy: Record<string, { title: string; summary: string }> = {
  "planning.backup_failed": {
    title: "Резервная копия",
    summary: "Резервное копирование не завершено"
  },
  "planning.backup_overdue": {
    title: "Резервная копия",
    summary: "Резервная копия просрочена"
  },
  "planning.delivery_terminal_failure": {
    title: "Доставка планирования",
    summary: "Доставка планирования не подтверждена"
  },
  "planning.outbox_stuck": {
    title: "Очередь планирования",
    summary: "Очередь планирования не разгружается"
  }
};

function planningOwnerCopy(problem: DiagnosticsProblem): { title: string; summary: string } | null {
  const errorCode = problem.technicalEvidence?.errorCode;
  if (errorCode && planningProblemCopy[errorCode]) return planningProblemCopy[errorCode];
  if (problem.id === "planning:planning-status") {
    return { title: "Планирование", summary: "Планирование работает с ограничениями" };
  }
  return null;
}

/** Bounded owner-facing copy for known operational Planning incidents. */
export function problemOwnerTitle(problem: DiagnosticsProblem): string {
  return planningOwnerCopy(problem)?.title ?? problem.subsystem;
}

/** Keeps distinct safe Planning incidents readable without exposing raw payloads. */
export function problemOwnerSummary(problem: DiagnosticsProblem): string {
  return planningOwnerCopy(problem)?.summary ?? problem.summary;
}

export function problemTone(state: DiagnosticsProblemState): StatusTone {
  if (state === "checking") return "neutral";
  switch (state) {
    case "offline": return "offline";
    case "stale": return "stale";
    case "error": return "danger";
    case "recovered": return "success";
    default: return "warning";
  }
}

export function diagnosticsSupportText(report: import("@artem/contracts").DiagnosticsReport): string {
  const calendarScope = report.calendar.scopeType === "ACTUAL_REQUEST_RANGE"
    ? `${report.calendar.fromDate}..${report.calendar.toDate} | request=${report.calendar.requestFromUtc ?? "unknown"}..${report.calendar.requestToUtc ?? "unknown"}`
    : `projection=${report.calendar.projectionScope ?? "unknown"}`;
  const lines = [
    "Artem Control Center diagnostics.v1",
    `generatedAt: ${report.generatedAt}`,
    `buildRevision: ${report.buildRevision}`,
    `mode: ${report.mode}`,
    `snapshotRevision: ${report.snapshotRevision}`,
    `currentProblems: ${report.problems.length}`,
    ...report.problems.map((item) => `problem: ${item.subsystem} | ${item.state} | ${item.summary}`),
    `planning: ${report.planning.sourceStatus ?? "unavailable"} | schema=${report.planning.schemaVersion ?? "unavailable"} | reminders=${report.planning.remindersCount} | tasks=${report.planning.tasksCount} | calendar=${report.planning.calendarCount}`,
    `calendarQuery: ${calendarScope} | scope=${report.calendar.scopeType} | view=${report.calendar.view ?? "unknown"} | timezone=${report.calendar.timezone} | observedAt=${report.calendar.observedAt} | lastSyncedAt=${report.calendar.lastSyncedAt ?? "unknown"} | ${report.calendar.resultStatus} | items=${report.calendar.itemCount} | sources=${report.calendar.sourceCount} | calendars=${report.calendar.calendarCount} | sourceStatus=${report.calendar.sourceStatus ?? "unknown"} | cache=${report.calendar.cacheUsed} | fallback=${report.calendar.fallbackUsed}`,
    ...report.calendarReads.map((item) => `calendarRead: ${item.scopeType} | ${item.fromDate}..${item.toDate} | ${item.view ?? "unknown"} | ${item.resultStatus} | items=${item.itemCount} | observedAt=${item.observedAt}`),
    `mutationGates: writes=${report.mutationGates.writesEnabled} | coffee=${report.mutationGates.coffeeActionsEnabled} | planningReminders=${report.mutationGates.planningReminderMutationsEnabled} | planningTasks=${report.mutationGates.planningTaskMutationsEnabled} | planningCalendar=${report.mutationGates.planningCalendarMutationsEnabled}`,
    `recentTransitions: ${report.recentTransitions.length}`,
    ...report.recentTransitions.map((item) => `transition: ${item.subsystem} | ${item.fromState ?? "none"}->${item.toState} | current=${item.current}`),
    ...report.collectorStatus.map((item) => `collector: ${item.collector} | ${item.status}${item.code ? ` | ${item.code}` : ""}`)
  ];
  return lines.join("\n");
}

/** Stable, selectable text for one already-sanitized diagnostics problem. */
export function problemTechnicalEvidenceText(problem: DiagnosticsProblem): string {
  const evidence = problem.technicalEvidence;
  if (!evidence) return "";
  const record = {
    problemId: problem.id,
    lastObservedAt: problem.lastObservedAt,
    correlationCode: problem.correlationCode,
    ...evidence
  };
  return Object.entries(record).map(([key, value]) => `${key}: ${value ?? "null"}`).join("\n");
}

export async function copyDiagnosticsText(
  text: string,
  clipboard: Pick<Clipboard, "writeText"> | null | undefined
): Promise<boolean> {
  if (!clipboard) return false;
  try {
    await clipboard.writeText(text);
    return true;
  } catch {
    return false;
  }
}
