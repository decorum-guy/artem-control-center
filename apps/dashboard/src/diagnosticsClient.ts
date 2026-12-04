import { useEffect, useMemo, useState } from "react";
import type { DashboardSnapshot, DiagnosticsProblem, DiagnosticsReport } from "@artem/contracts";
import { CALM_RECONCILIATION_MS } from "./snapshotStream";
import { currentProblemsForSnapshot } from "./problemModel";

export type DiagnosticsStatus = "checking" | "refreshing" | "ready" | "unavailable";
export type DiagnosticsState = { status: DiagnosticsStatus; report: DiagnosticsReport | null };
export type DiagnosticsIdentity = { revision: number; fixtureScenario: string | null };

const readyByIdentity = new Map<string, { report: DiagnosticsReport; observedAt: number }>();
const inFlightByIdentity = new Map<string, Promise<DiagnosticsReport>>();
const MAX_READY_IDENTITIES = 2;
// Retain the previous observation for display during a bounded report fetch.
// A copy/export always requires a report for the exact requested revision.
const REPORT_READ_MS = 6_000;
type StoredDiagnosticsState = DiagnosticsState & { identity: DiagnosticsIdentity; observedAt: number };

function identityKey(identity: DiagnosticsIdentity): string {
  return JSON.stringify([identity.revision, identity.fixtureScenario]);
}

function diagnosticsUrl(identity: DiagnosticsIdentity): string {
  return identity.fixtureScenario === null
    ? "/api/v1/diagnostics"
    : `/api/v1/diagnostics?scenario=${encodeURIComponent(identity.fixtureScenario)}`;
}

function retainReady(identity: DiagnosticsIdentity, report: DiagnosticsReport): void {
  const key = identityKey(identity);
  readyByIdentity.delete(key);
  readyByIdentity.set(key, { report, observedAt: Date.now() });
  while (readyByIdentity.size > MAX_READY_IDENTITIES) {
    const oldest = readyByIdentity.keys().next().value as string | undefined;
    if (oldest === undefined) break;
    readyByIdentity.delete(oldest);
  }
}

async function requestForIdentity(identity: DiagnosticsIdentity, retry = false): Promise<DiagnosticsReport> {
  const response = await fetch(diagnosticsUrl(identity), { cache: "no-store", signal: AbortSignal.timeout(REPORT_READ_MS) });
  if (!response.ok) throw new Error("diagnostics_unavailable");
  const report = await response.json() as DiagnosticsReport;
  if (report.snapshotRevision === identity.revision) return report;
  if (!retry) return requestForIdentity(identity, true);
  throw new Error("diagnostics_revision_lag");
}

/** One in-flight request per complete snapshot identity, shared by every surface. */
export function fetchDiagnosticsReport(identity: DiagnosticsIdentity): Promise<DiagnosticsReport> {
  const key = identityKey(identity);
  const ready = readyByIdentity.get(key);
  if (ready) return Promise.resolve(ready.report);
  const existing = inFlightByIdentity.get(key);
  if (existing) return existing;
  const request = requestForIdentity(identity)
    .then((report) => {
      retainReady(identity, report);
      return report;
    })
    .finally(() => { inFlightByIdentity.delete(key); });
  inFlightByIdentity.set(key, request);
  return request;
}

export function resetDiagnosticsClientForTests(): void {
  readyByIdentity.clear();
  inFlightByIdentity.clear();
}

export function readyDiagnosticsCacheSizeForTests(): number {
  return readyByIdentity.size;
}

export function diagnosticsProblems(
  state: DiagnosticsState,
  snapshot: Pick<DashboardSnapshot, "services" | "planning" | "generatedAt">
): DiagnosticsProblem[] | null {
  if (state.status === "ready") return state.report?.problems ?? null;
  const observed = currentProblemsForSnapshot(snapshot);
  if (state.status === "refreshing" && state.report) {
    const combined = new Map(state.report.problems.map(problem => [problem.id, problem]));
    for (const problem of observed) {
      // Keep actionable evidence if the projection is still checking the same service.
      if (problem.state !== "checking" || !combined.has(problem.id)) combined.set(problem.id, problem);
    }
    return [...combined.values()];
  }
  // A new report may add evidence. Already observed problems belong to this
  // snapshot and should remain visible while its report is being prepared.
  return state.status === "unavailable" || observed.length ? observed : null;
}

export function diagnosticsOverview(state: DiagnosticsState, snapshot: Parameters<typeof diagnosticsProblems>[1]) {
  const problems = diagnosticsProblems(state, snapshot);
  const attention = problems?.filter(problem => problem.state !== "checking") ?? [];
  const checking = !attention.length && (state.status === "checking" || Boolean(problems?.length));
  return { problems, attention, checking };
}

export function useDiagnosticsReport(identity: DiagnosticsIdentity): DiagnosticsState {
  const key = identityKey(identity);
  const stableIdentity = useMemo(
    () => ({ revision: identity.revision, fixtureScenario: identity.fixtureScenario }),
    [identity.revision, identity.fixtureScenario]
  );
  const [state, setState] = useState<StoredDiagnosticsState>(() => {
    const cached = readyByIdentity.get(key);
    return { identity, observedAt: cached?.observedAt ?? 0, status: cached ? "ready" : "checking", report: cached?.report ?? null };
  });
  useEffect(() => {
    let live = true;
    const cached = readyByIdentity.get(key);
    if (cached) {
      setState({ identity: stableIdentity, status: "ready", ...cached });
      return () => { live = false; };
    }
    void fetchDiagnosticsReport(stableIdentity).then(
      (report) => { if (live) setState({ identity: stableIdentity, observedAt: Date.now(), status: "ready", report }); },
      () => { if (live) setState({ identity: stableIdentity, observedAt: Date.now(), status: "unavailable", report: null }); }
    );
    return () => { live = false; };
  }, [key, stableIdentity]);
  if (identityKey(state.identity) === key) return state;
  if (state.status === "ready" && state.identity.fixtureScenario === identity.fixtureScenario
    && state.identity.revision < identity.revision && Date.now() - state.observedAt <= CALM_RECONCILIATION_MS + REPORT_READ_MS) {
    return { status: "refreshing", report: state.report };
  }
  return { status: "checking", report: null };
}
