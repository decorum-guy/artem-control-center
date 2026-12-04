import { formatFreshnessLabel, formatPanelDate } from "../../panelDate";
import { v3VisualSkinEnabled } from "../../visualShellConfig";
import { useState } from "react";
import type { DashboardSnapshot, DiagnosticsProblem, DiagnosticsReport, ServiceSnapshot } from "@artem/contracts";
import { ConnectivityRecoverySurface } from "../../ConnectivityActions";
import { ErrorBoundary } from "../../ErrorBoundary";
import { Icon } from "../../icons";
import { RuntimeControls } from "../../RuntimeControls";
import { HomeAssistantMaintenance } from "../../HomeAssistantMaintenance";
import { Sheet } from "../../Sheet";
import { OperationalStatusSummary, RouteHeader, StatusText, WorkZone } from "../../ShellPrimitives";
import { RogG703DetailControl } from "../../RogG703Controls";
import { RogPsuControls } from "../../RogPsuControls";
import { useInterfaceCopy } from "../../interfaceCopy";
import { diagnosticsOverview, fetchDiagnosticsReport, useDiagnosticsReport } from "../../diagnosticsClient";
import {
  copyDiagnosticsText,
  diagnosticsFallbackCopyText,
  diagnosticsSupportText,
  problemTechnicalEvidenceText,
  problemOwnerSummary,
  problemOwnerTitle,
  problemStateLabel,
  problemTone
} from "../../problemModel";
import {
  countHealth,
  healthLabel,
  healthTone,
  selectSystemServiceSubjects,
  visibleSystemServices
} from "../operations/routeDensity";

export function homeServerMaintenanceVisible(mode: string): boolean {
  return mode === "production";
}

function systemTimeLabel(label: string) {
  return v3VisualSkinEnabled ? formatFreshnessLabel(label) : label;
}

function SystemFactRow({
  kind,
  label,
  service
}: {
  kind: "update" | "backup";
  label: string;
  service: ServiceSnapshot | null;
}) {
  const available = Boolean(service);
  return (
    <div className={`system-fact-row${available ? ` system-fact-row--${service!.health}` : " system-fact-row--unavailable"}`} data-testid={`system-fact-${kind}`}>
      <span className="system-fact-row__icon" aria-hidden="true"><Icon name="system" /></span>
      <div>
        <h3>{label}</h3>
        <p>{systemTimeLabel(service?.presentation?.freshnessLabel ?? service?.summary ?? "Источник не подключён")}</p>
      </div>
      <StatusText
        label={service ? healthLabel(service.health) : "Источник не подключён"}
        tone={service ? healthTone(service.health) : "unavailable"}
      />
    </div>
  );
}

function SystemRuntimeSnapshot({ service }: { service: ServiceSnapshot }) {
  const summary = service.health === "healthy"
    ? "Панель работает нормально"
    : service.health === "degraded"
      ? "Панель требует внимания"
      : "Панель недоступна";
  return (
    <section
      className={`system-runtime-snapshot system-runtime-snapshot--${service.health}`}
      data-testid="system-runtime-snapshot"
      data-service-id={service.id}
      aria-label="Текущее состояние панели"
    >
      <div className="system-runtime-snapshot__copy">
        <p className="section-kicker">Текущее состояние</p>
        <h3>Панель</h3>
        <p>{summary}</p>
        <span>{systemTimeLabel(service.presentation?.freshnessLabel ?? "Свежесть не указана")}</span>
      </div>
      <StatusText label={healthLabel(service.health)} tone={healthTone(service.health)} />
    </section>
  );
}

function SystemDiagnosticRow({ service }: { service: ServiceSnapshot }) {
  return (
    <div
      className={`system-diagnostic-row system-diagnostic-row--${service.health}`}
      data-testid={`system-diagnostic-${service.id}`}
      data-service-id={service.id}
      data-health={service.health}
    >
      <span className="system-diagnostic-row__icon" aria-hidden="true"><Icon name="system" /></span>
      <div className="system-diagnostic-row__copy">
        <h3>{service.title}</h3>
        <p>{service.summary}</p>
      </div>
      <div className="system-diagnostic-row__status">
        <StatusText label={healthLabel(service.health)} tone={healthTone(service.health)} />
        <span>{systemTimeLabel(service.presentation?.freshnessLabel ?? "Свежесть не указана")}</span>
      </div>
    </div>
  );
}

function ProblemRow({ problem, onEvidence }: { problem: DiagnosticsProblem; onEvidence: (problem: DiagnosticsProblem) => void }) {
  return (
    <article
      className={`system-problem-row system-problem-row--${problem.state}`}
      data-testid={`system-problem-${problem.id.replace(/[^a-z0-9]+/gi, "-")}`}
    >
      <div className="system-problem-row__copy">
        <strong>{problemOwnerTitle(problem)}</strong>
        <span>{problemOwnerSummary(problem)}</span>
      </div>
      <div className="system-problem-row__meta">
        <StatusText label={problemStateLabel(problem.state)} tone={problemTone(problem.state)} />
        {problem.freshness && <span className="system-problem-freshness">{systemTimeLabel(problem.freshness)}</span>}
      </div>
      {problem.technicalEvidence && <button type="button" className="system-problem-evidence" onClick={() => onEvidence(problem)}>Показать сырую ошибку</button>}
    </article>
  );
}

function ProblemEvidenceSheet({ problem, onClose }: { problem: DiagnosticsProblem; onClose: () => void }) {
  const [copied, setCopied] = useState(false);
  const [fallback, setFallback] = useState(false);
  const text = problemTechnicalEvidenceText(problem);
  async function copyEvidence() {
    const success = await copyDiagnosticsText(text, navigator.clipboard);
    setCopied(success);
    setFallback(!success);
  }
  return <Sheet
    testId="problem-technical-evidence-sheet"
    eyebrow="Диагностика"
    title={problem.subsystem}
    description={problem.summary}
    onClose={onClose}
    footer={<button type="button" className="system-problem-evidence" onClick={() => void copyEvidence()}>Копировать</button>}
  >
    <div className="system-problem-evidence-sheet">
      <p>Техническая запись ограничена безопасными полями диагностики.</p>
      <textarea aria-label="Санитизированная техническая запись" readOnly value={text} onFocus={(event) => event.currentTarget.select()} />
      {copied && <p role="status">Скопировано.</p>}
      {fallback && <p role="status">{diagnosticsFallbackCopyText}</p>}
    </div>
  </Sheet>;
}

export function SystemV2Page({ snapshot }: { snapshot: DashboardSnapshot }) {
  const { copy } = useInterfaceCopy();
  const [detailsOpen, setDetailsOpen] = useState(false);
  const [copyState, setCopyState] = useState<"idle" | "copied" | "fallback" | "failed">("idle");
  const [fallbackText, setFallbackText] = useState("");
  const [selectedProblem, setSelectedProblem] = useState<DiagnosticsProblem | null>(null);
  const diagnosticsIdentity = { revision: snapshot.revision, fixtureScenario: snapshot.fixtureScenario };
  const sharedDiagnostics = useDiagnosticsReport(diagnosticsIdentity);
  const subjects = selectSystemServiceSubjects(snapshot.services);
  const { rog, rogPsu, runtime, update, backup, diagnostics } = subjects;
  const relevant = visibleSystemServices(subjects);
  const { problems, attention, checking } = diagnosticsOverview(sharedDiagnostics, snapshot);
  const counts = countHealth(relevant);
  const reportMissing = sharedDiagnostics.status === "unavailable" && !attention.length;
  const aggregateLabel = checking
    ? "Проверяем состояние"
    : reportMissing || !relevant.length
    ? "Состояние недоступно"
    : attention.length
      ? `Требуют внимания · ${attention.length}`
      : "В норме";
  const aggregateTone = checking
    ? "neutral"
    : reportMissing || !relevant.length
    ? "unavailable"
    : attention.length
      ? problemTone(attention[0].state)
      : "success";

  async function ensureReport(): Promise<DiagnosticsReport | null> {
    if (sharedDiagnostics.status === "ready") return sharedDiagnostics.report;
    try {
      return await fetchDiagnosticsReport(diagnosticsIdentity);
    } catch {
      return null;
    }
  }

  async function copyReport(): Promise<void> {
    const next = await ensureReport();
    if (!next) {
      setCopyState("failed");
      return;
    }
    const text = diagnosticsSupportText(next);
    const copied = await copyDiagnosticsText(text, navigator.clipboard);
    setCopyState(copied ? "copied" : "fallback");
    setFallbackText(text);
  }

  return (
    <div className="system-v2-page" data-testid="route-system" data-route-variant="v2">
      <RouteHeader
        variant="compact"
        title={copy("page.system.title")}
        description={copy("page.system.subtitle")}
        actions={<button type="button" onClick={() => setDetailsOpen(true)}>О системе</button>}
        data-testid="system-v2-toolbar"
      />

      <OperationalStatusSummary
        eyebrow="Диагностика и хосты"
        statusLabel={aggregateLabel}
        tone={aggregateTone}
        detail={relevant.length
          ? `${attention.length} текущих проблем · ${counts.healthy} системных сервисов в норме`
          : attention.length
            ? `${attention.length} текущих проблем`
            : "Нет подтверждённых системных сервисов"}
        attention={attention.length > 0}
        data-testid="system-aggregate-strip"
      />

      <section
        className={`system-problem-surface${attention.length ? " system-problem-surface--attention" : ""}`}
        data-testid="system-problem-details"
        aria-label="Текущие проблемы"
      >
        <header className="system-problem-surface__header">
          <div>
            <p className="section-kicker">Проблемы и диагностика</p>
            <h2>{checking ? "Проверяем диагностику" : attention.length ? `Требуют внимания · ${attention.length}` : reportMissing ? "Диагностика недоступна" : "Все системы в норме"}</h2>
          </div>
          <button type="button" onClick={() => void copyReport()} data-testid="copy-diagnostics">
            Скопировать диагностику
          </button>
        </header>
        {checking && !problems?.length ? <p className="system-problem-empty" role="status">Проверяем диагностику…</p> : problems?.length ? (
          <div className="system-problem-list">
            {problems.map((item) => <ProblemRow key={item.id} problem={item} onEvidence={setSelectedProblem} />)}
          </div>
        ) : (
          <p className="system-problem-empty">{reportMissing ? "Не удалось получить отчёт панели." : "Текущих проблем не обнаружено."}</p>
        )}
        {copyState === "copied" && <p className="system-problem-feedback" role="status">Диагностика скопирована.</p>}
        {copyState === "fallback" && (
          <div className="system-problem-fallback" data-testid="diagnostics-fallback">
            <p role="status">{diagnosticsFallbackCopyText}</p>
            <textarea aria-label="Текст диагностики" readOnly value={fallbackText} onFocus={(event) => event.currentTarget.select()} />
          </div>
        )}
        {copyState === "failed" && <p className="system-problem-feedback" role="status">Не удалось подготовить диагностику.</p>}
        {sharedDiagnostics.status === "unavailable" && <p className="system-problem-feedback">Диагностика пока недоступна; показана последняя ограниченная сводка.</p>}
      </section>

        {sharedDiagnostics.report?.recentTransitions.some((item) => !item.current) && (
          <details className="system-problem-history" data-testid="system-problem-history">
            <summary>История восстановленных подключений</summary>
            {sharedDiagnostics.report.recentTransitions.filter((item) => !item.current).slice(-4).reverse().map((item, index) => (
              <div className="system-problem-history__row" key={`${item.problemId}-${item.observedAt}-${index}`}>
                <span>{item.subsystem}</span>
                <StatusText label="Восстановлено" tone="success" />
                <time dateTime={item.observedAt}>{v3VisualSkinEnabled ? formatPanelDate(item.observedAt) : item.observedAt}</time>
              </div>
            ))}
          </details>
        )}

      {selectedProblem?.technicalEvidence && <ProblemEvidenceSheet problem={selectedProblem} onClose={() => setSelectedProblem(null)} />}

      <section className="system-v2-zone-grid" data-testid="system-primary-zones" aria-label="Основные системные зоны">
        <div className="system-v2-zone-column">
          {rog || rogPsu ? (
            <ErrorBoundary title={rog?.title ?? rogPsu?.title ?? "Питание ASUS ROG"}>
              <WorkZone className="system-primary-zone system-primary-zone--rog">
                {rog && <RogG703DetailControl service={rog} />}
                {rogPsu && <RogPsuControls service={rogPsu} />}
              </WorkZone>
            </ErrorBoundary>
          ) : (
            <WorkZone className="system-primary-zone system-primary-zone--missing" data-testid="system-rog-unavailable">
              <Icon name="system" />
              <strong>ASUS ROG G703GI</strong>
              <StatusText label="Недоступен" tone="unavailable" />
              <span>Интеграция не передала подтверждённое состояние.</span>
            </WorkZone>
          )}
        </div>
        <div className="system-v2-zone-column">
          {homeServerMaintenanceVisible(snapshot.mode) && (
            <ErrorBoundary title="Домашний сервер">
              <WorkZone className="system-primary-zone system-primary-zone--home-assistant">
                <HomeAssistantMaintenance />
              </WorkZone>
            </ErrorBoundary>
          )}

          <ErrorBoundary title="Системные действия">
            <WorkZone className="system-primary-zone system-primary-zone--runtime">
              <div className="system-runtime-workzone">
                {runtime && <SystemRuntimeSnapshot service={runtime} />}
                <RuntimeControls variant="system-v2" />
              </div>
            </WorkZone>
          </ErrorBoundary>
        </div>
      </section>

      <section className="system-v2-lower-rows" data-testid="system-lower-rows" aria-label="Системные источники">
        <ConnectivityRecoverySurface services={snapshot.services} showWhenHealthy />
        <SystemFactRow kind="update" label="Обновления" service={update} />
        <SystemFactRow kind="backup" label="Резервные копии" service={backup} />
        {diagnostics.map((service) => <SystemDiagnosticRow key={service.id} service={service} />)}
      </section>

      {detailsOpen && (
        <Sheet
          title="Система"
          eyebrow="Диагностика"
          description="Показывается текущее состояние системы и подключённых служб."
          onClose={() => setDetailsOpen(false)}
          testId="system-details-sheet"
        >
          <dl className="system-details-sheet__facts">
            <div><dt>Системные сервисы</dt><dd>{relevant.length || "не получены"}</dd></div>
            <div><dt>Здоровые</dt><dd>{counts.healthy}</dd></div>
            <div><dt>Требуют внимания</dt><dd>{checking ? "проверяем" : attention.length}</dd></div>
            <div><dt>ROG</dt><dd>{rog ? healthLabel(rog.health) : "интеграция недоступна"}</dd></div>
            <div><dt>Питание ROG</dt><dd>{rogPsu ? healthLabel(rogPsu.health) : "источник не подключён"}</dd></div>
            <div><dt>Диагностика</dt><dd>{diagnostics.length || "нет"}</dd></div>
            <div><dt>Обновления</dt><dd>{update ? healthLabel(update.health) : "источник не подключён"}</dd></div>
            <div><dt>Backup</dt><dd>{backup ? healthLabel(backup.health) : "источник не подключён"}</dd></div>
            <div><dt>Проблемы</dt><dd>{checking ? "проверяем" : attention.length}</dd></div>
          </dl>
        </Sheet>
      )}
    </div>
  );
}
