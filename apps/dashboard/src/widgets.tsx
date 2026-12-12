import { v3VisualSkinEnabled } from "./visualShellConfig";
import { CoffeeFloor } from "./CoffeeFloor";
import { RingGauge, type RingReading } from "./ui/RingGauge";
import { useEffect, useLayoutEffect, useRef, useState, type CSSProperties } from "react";
import type {
  CoffeeData,
  CoffeeDelayedStartRecord,
  KettleData,
  ServiceSnapshot,
  WidgetManifest
} from "@artem/contracts";
import { useAccess } from "./AccessControls";
import { titleForServiceAction, useAvalarActions } from "./AvalarActions";
import {
  coffeeActiveGlowEligible,
  coffeeEditorPreviewPresentation,
  coffeePresentation,
  type CoffeeEditorPreviewStage
} from "./coffee";
import { resolveWidgetAsset } from "./widgetAssets";
import type { CoffeeAppearanceConfig } from "./features/overview/appearanceConfig";
import { appearanceSchemaFor, sourceOwnedCoffeeScale } from "./features/overview/appearanceConfig";
import { Icon } from "./icons";

const healthLabels = {
  healthy: "Работает",
  degraded: "Требует внимания",
  offline: "Недоступен",
  stale: "Данные устарели"
} as const;

type CoffeeTransitionPhase = "idle" | "moving" | "revealing";

export function HealthMark({
  health,
  compact = false,
  healthyLabel
}: {
  health: ServiceSnapshot["health"];
  compact?: boolean;
  healthyLabel?: string;
}) {
  const label = health === "healthy" && healthyLabel ? healthyLabel : healthLabels[health];

  return (
    <span className={`health-mark health-mark--${health} ${compact ? "health-mark--compact" : ""}`}>
      <i aria-hidden="true" />
      {label}
    </span>
  );
}

function formatDuration(seconds: number | null): string | null {
  if (seconds === null) return null;
  if (seconds < 60) return "меньше минуты";
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) return `${minutes} мин`;
  const hours = Math.floor(minutes / 60);
  const remainder = minutes % 60;
  return remainder ? `${hours} ч ${remainder} мин` : `${hours} ч`;
}

function formatDelayedRemaining(dueAt: string, now: number): string {
  const due = Date.parse(dueAt);
  if (!Number.isFinite(due)) return "время уточняется";
  const seconds = Math.ceil((due - now) / 1000);
  if (seconds <= 0) return "время наступило";
  return `${Math.max(1, Math.ceil(seconds / 60))} мин`;
}

function formatDelayedTarget(dueAt: string): string {
  const date = new Date(dueAt);
  return Number.isNaN(date.getTime())
    ? "время уточняется"
    : date.toLocaleTimeString("ru-RU", { hour: "2-digit", minute: "2-digit" });
}

function CoffeeAsset({ manifest }: { manifest: WidgetManifest }) {
  const asset = manifest.visualAsset;
  const resolved = asset ? resolveWidgetAsset(asset.sourcePath, v3VisualSkinEnabled) : null;
  const [failed, setFailed] = useState(false);

  useEffect(() => setFailed(false), [resolved]);

  if (!asset || !resolved || failed) {
    return (
      <div className="coffee-asset__fallback" data-testid="coffee-asset-fallback">
        <span>Иллюстрация кофемашины</span>
      </div>
    );
  }

  return (
    <img
      className="coffee-asset__image"
      src={resolved}
      alt={asset.alt}
      decoding="async"
      style={{ objectFit: asset.fit }}
      onError={() => setFailed(true)}
    />
  );
}

export function CoffeeWidget({
  service,
  generatedAt,
  manifest,
  variant = "featured",
  onAction,
  actionPending = false,
  delayedStart = null,
  delayedStartPending = false,
  onDelayedStart,
  interactive = true,
  appearanceConfig,
  overviewSizeVariant,
  showDelayedStart = Boolean(onDelayedStart),
  editorPreviewStage
}: {
  service: ServiceSnapshot;
  generatedAt: string;
  manifest: WidgetManifest;
  variant?: "featured" | "home" | "home-v2" | "gallery" | "overview";
  onAction?: (service: ServiceSnapshot, actionId: string) => void;
  actionPending?: boolean;
  delayedStart?: CoffeeDelayedStartRecord | null;
  delayedStartPending?: boolean;
  onDelayedStart?: () => void;
  interactive?: boolean;
  appearanceConfig?: CoffeeAppearanceConfig;
  overviewSizeVariant?: "compact" | "standard" | "large";
  showDelayedStart?: boolean;
  editorPreviewStage?: CoffeeEditorPreviewStage;
}) {
  const { status: accessStatus } = useAccess();
  const data = service.data as unknown as CoffeeData;
  const [presentationTime, setPresentationTime] = useState(() => Date.parse(generatedAt));
  const [coffeeTransition, setCoffeeTransition] = useState<CoffeeTransitionPhase>("idle");
  const [reducedMotion, setReducedMotion] = useState(() =>
    typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches
  );
  const clockAnchor = useRef({
    snapshotTime: Date.parse(generatedAt),
    wallTime: Date.now()
  });
  const previousMachineState = useRef(data.machine.state);
  const latestMachineState = useRef(data.machine.state);
  const latestMachineAvailable = useRef(data.machine.available);
  const latestMachineStale = useRef(data.machine.stale);
  const coffeeTransitionTimer = useRef<number | null>(null);
  const clockEnabled =
    data.machine.state === "on" &&
    data.machine.available &&
    !data.machine.stale &&
    !data.timingPolicy.stale &&
    data.timingPolicy.warmupDurationSeconds !== null &&
    data.timingPolicy.longRunningThresholdSeconds !== null;
  const activeDelayedStart = delayedStart?.status === "pending" || delayedStart?.status === "executing"
    ? delayedStart
    : null;
  const presentationClockEnabled = clockEnabled || Boolean(activeDelayedStart);
  latestMachineState.current = data.machine.state;
  latestMachineAvailable.current = data.machine.available;
  latestMachineStale.current = data.machine.stale;

  useEffect(() => {
    const mediaQuery = window.matchMedia("(prefers-reduced-motion: reduce)");
    const update = () => setReducedMotion(mediaQuery.matches);
    update();
    mediaQuery.addEventListener("change", update);
    return () => mediaQuery.removeEventListener("change", update);
  }, []);

  useEffect(() => () => {
    if (coffeeTransitionTimer.current !== null) window.clearTimeout(coffeeTransitionTimer.current);
  }, []);

  useLayoutEffect(() => {
    const currentState = data.machine.state;
    const previousState = previousMachineState.current;
    previousMachineState.current = currentState;

    const clearTransition = () => {
      if (coffeeTransitionTimer.current !== null) {
        window.clearTimeout(coffeeTransitionTimer.current);
        coffeeTransitionTimer.current = null;
      }
      setCoffeeTransition("idle");
    };
    const confirmedTurningOn = currentState === "turning_on" || currentState === "on";
    const confirmedAvailable = data.machine.available && !data.machine.stale;
    const transitionEnabled = variant === "overview" || variant === "home-v2";

    if (!transitionEnabled || reducedMotion) {
      clearTransition();
      return;
    }
    if (previousState === "off" && confirmedTurningOn && confirmedAvailable) {
      if (coffeeTransitionTimer.current !== null) window.clearTimeout(coffeeTransitionTimer.current);
      setCoffeeTransition("moving");
      coffeeTransitionTimer.current = window.setTimeout(() => {
        coffeeTransitionTimer.current = null;
        const latestState = latestMachineState.current;
        if ((latestState === "turning_on" || latestState === "on") && latestMachineAvailable.current && !latestMachineStale.current) {
          setCoffeeTransition("revealing");
        } else {
          setCoffeeTransition("idle");
        }
      }, 360);
      return;
    }
    if (!confirmedTurningOn || !confirmedAvailable) clearTransition();
  }, [data.machine.available, data.machine.stale, data.machine.state, reducedMotion, variant]);
  useEffect(() => {
    const next = Date.parse(generatedAt);
    const snapshotTime = Number.isFinite(next) ? next : Date.now();
    clockAnchor.current = { snapshotTime, wallTime: Date.now() };
    setPresentationTime(snapshotTime);
  }, [generatedAt, data.machine.turnedOnAt]);

  useEffect(() => {
    if (!presentationClockEnabled) return;
    const timer = window.setInterval(
      () => {
        const anchor = clockAnchor.current;
        setPresentationTime(
          anchor.snapshotTime + Math.max(0, Date.now() - anchor.wallTime)
        );
      },
      1_000
    );
    return () => window.clearInterval(timer);
  }, [presentationClockEnabled]);

  const view = coffeePresentation(
    data,
    new Date(presentationTime).toISOString()
  );
  const editorPreview = editorPreviewStage
    ? coffeeEditorPreviewPresentation(editorPreviewStage)
    : null;
  const presentationStage = editorPreview?.stage ?? view.stage;
  const presentationLabel = editorPreview?.label ?? view.label;
  const presentationProgress = editorPreview ? null : view.progress;
  let coffeeReading: RingReading = { kind: "idle" };
  if (presentationStage === "stale" || presentationStage === "unavailable" || presentationStage === "running_too_long") {
    coffeeReading = { kind: presentationStage };
  } else if (presentationProgress !== null && (presentationStage === "warming" || presentationStage === "ready")) {
    coffeeReading = { kind: "progress", fraction: presentationProgress };
  }
  const duration = formatDuration(view.runningSeconds);
  const remaining = formatDuration(view.remainingSeconds);
  const warming = presentationStage === "warming" && presentationProgress !== null;
  const progressVisible = variant === "overview" || variant === "home-v2"
    ? warming && presentationProgress !== null && coffeeTransition !== "moving"
    : warming;
  const progressMounted = variant === "home-v2"
    || variant === "overview" && (presentationProgress !== null || coffeeTransition !== "idle")
    || progressVisible;
  const activeAction = service.actions.find((action) =>
    presentationStage === "off" ? action.id.endsWith("turn_on") : action.id.endsWith("turn_off")
  );
  let stateDetail = service.summary;
  if (warming && remaining) stateDetail = `Осталось примерно ${remaining}`;
  if (presentationStage === "ready" && duration && !editorPreview) stateDetail = `Работает ${duration}`;
  if (presentationStage === "running" && duration) stateDetail = `Работает ${duration}`;
  if (presentationStage === "running_too_long" && duration) stateDetail = `Включена уже ${duration}`;
  if (editorPreview) {
    stateDetail = editorPreview.detail;
  } else if (activeDelayedStart?.status === "executing") {
    stateDetail = `Запуск выполняется · в ${formatDelayedTarget(activeDelayedStart.dueAt)}`;
  } else if (activeDelayedStart && presentationStage === "off") {
    const remaining = formatDelayedRemaining(activeDelayedStart.dueAt, presentationTime);
    stateDetail = remaining === "время наступило"
      ? "Время запуска наступило · проверяем состояние"
      : `Включится через ${remaining} · в ${formatDelayedTarget(activeDelayedStart.dueAt)}`;
  } else if (activeDelayedStart) {
    stateDetail = `Запуск запланирован · в ${formatDelayedTarget(activeDelayedStart.dueAt)}`;
  } else if (presentationStage === "off" && data.machine.entityLastChangedAt) {
    stateDetail = v3VisualSkinEnabled ? "" : `Последнее изменение ${new Date(data.machine.entityLastChangedAt).toLocaleTimeString("ru-RU", {
      hour: "2-digit",
      minute: "2-digit"
    })}`;
  }
  const showsPolicyNote = !editorPreview && (data.timingPolicy.stale || !data.timingPolicy.sourceAvailable || view.stage === "unavailable"
    || (view.progress === null && (view.stage === "running" || view.stage === "running_too_long")));
  const overviewCopyDensity = presentationStage === "warming" || stateDetail.length + (showsPolicyNote ? view.timingMessage.length : 0) > 64
    ? "dense"
    : "spacious";
  const appearance: CoffeeAppearanceConfig = appearanceConfig ?? {
    imageScalePct: 100,
    imageXStep: 0,
    imageYStep: 0,
    stateOffXOffsetPx: -18,
    stateWarmingXOffsetPx: 10,
    stateReadyXOffsetPx: -8,
    composition: "auto",
    showStateMarker: true,
    showAuthority: true,
    showImage: true,
    buttonLayout: "balanced",
    activityIndicatorStyle: "bar"
  };
  const requestedDensity = appearance.composition === "compact"
    ? "dense"
    : appearance.composition === "spacious"
      ? "spacious"
      : overviewCopyDensity;
  const imageScale = sourceOwnedCoffeeScale(appearance.imageScalePct, 120);
  const coffeeImage = appearance.showImage
    ? <CoffeeAsset manifest={manifest} />
    : null;
  const coffeeActivity = view.stage === "warming" && variant !== "overview" && appearance.showImage
    ? (
        <span className="coffee-activity" aria-hidden="true">
          <i />
          <i />
          <i />
        </span>
      )
    : null;
  const phaseKey = presentationStage === "warming" || presentationStage === "turning_on" ? "stateWarmingXOffsetPx"
    : presentationStage === "ready" ? "stateReadyXOffsetPx" : "stateOffXOffsetPx";
  const phaseTrim = appearance[phaseKey] - Number(appearanceSchemaFor("home.coffee-machine").defaults[phaseKey]);
  const cabinArtwork = v3VisualSkinEnabled && appearance.showImage && (
    <div className="cc-coffee-position" style={{
      "--cc-coffee-x": (appearance.imageXStep * 12 + phaseTrim) + "px",
      "--cc-coffee-y": (appearance.imageYStep * 4) + "px",
      "--cc-coffee-image-scale": imageScale / 100
    } as CSSProperties}>
      <div className="cc-coffee-zoom">
        <div className="cc-coffee-motion" data-phase={presentationStage}>{coffeeImage}</div>
      </div>
    </div>
  );
  const coffeeVisual = appearance.showImage
    ? variant === "overview"
      ? (
          <div className="coffee-asset__motion">
            <div
              className="coffee-asset__visual"
              style={{ "--cc-coffee-image-scale": imageScale / 100 } as CSSProperties}
            >
              {coffeeImage}
            </div>
          </div>
        )
      : (
          <div
            className="coffee-asset__visual"
            style={{ "--cc-coffee-image-scale": imageScale / 100 } as CSSProperties}
          >
            {coffeeImage}
          </div>
        )
    : null;
  const delayedStartLabel = delayedStartPending
    ? "Сохраняем отложенный запуск"
    : activeDelayedStart?.status === "executing"
      ? "Проверить отложенный запуск"
      : activeDelayedStart
        ? "Изменить отложенный запуск"
        : "Отложить включение";
  const shouldRenderDelayedStart = showDelayedStart && (
    Boolean(activeDelayedStart) || presentationStage === "off" && Boolean(activeAction?.enabled)
  );

  return (
    <article
      className={`coffee-panel coffee-panel--${variant} coffee-panel--${presentationStage} coffee-panel--density-${requestedDensity} coffee-panel--image-x-${appearance.imageXStep + 3} coffee-panel--image-y-${appearance.imageYStep + 2}${editorPreview || coffeeTransition === "idle" ? "" : ` coffee-panel--transition-${coffeeTransition}`} ${!editorPreview && view.warning ? "surface--warning" : ""}`}
      data-testid="widget-coffee-machine"
      data-stage={view.stage}
      data-canonical-state={data.machine.state}
      data-coffee-active={coffeeActiveGlowEligible(data.machine)}
      data-editor-preview-stage={editorPreview?.stage}
      data-editor-noninteractive={variant === "overview" && !interactive ? "true" : undefined}
      data-coffee-indicator={variant === "overview" ? appearance.activityIndicatorStyle : undefined}
      data-transition={coffeeTransition}
      data-progress-tone={view.progressTone ?? "unknown"}
      data-progress-visible={progressVisible}
      data-overview-copy-density={variant === "overview" ? requestedDensity : undefined}
      data-overview-composition={variant === "overview" ? appearance.composition : undefined}
      data-overview-size-variant={variant === "overview" ? overviewSizeVariant ?? "standard" : undefined}
      data-overview-interactive={variant === "overview" && accessStatus !== null && accessStatus.effectiveProfile !== "read_only" ? "true" : "false"}
      data-image-scale={imageScale}
      data-image-x={appearance.imageXStep}
      data-image-y={appearance.imageYStep}
      style={{
        "--cc-coffee-progress-color": view.progressColor ?? "var(--cc-accent-strong)",
        "--cc-coffee-state-off-x": `${appearance.stateOffXOffsetPx}px`,
        "--cc-coffee-state-warming-x": `${appearance.stateWarmingXOffsetPx}px`,
        "--cc-coffee-state-ready-x": `${appearance.stateReadyXOffsetPx}px`
      } as CSSProperties}
    >
      {v3VisualSkinEnabled && variant === "overview" && appearance.showImage && <CoffeeFloor />}
      <div className="coffee-panel__status" data-testid="coffee-online-status">
        <HealthMark health={service.health} compact healthyLabel="Онлайн" />
      </div>
      <div className="coffee-panel__copy">
        <div className="coffee-panel__heading">
          <div>
            {variant !== "home-v2" && variant !== "overview" && <p className="section-kicker">Дом</p>}
            <h2>{service.title}</h2>
          </div>
        </div>

        <div className={`coffee-panel__state ${presentationStage === "ready" ? "coffee-panel__state--ready" : ""}`} aria-live="polite">
          <strong>{presentationLabel}</strong>
          {stateDetail && <span>{stateDetail}</span>}
        </div>

        {progressMounted && (
          <div
            className="coffee-progress"
            data-testid="coffee-progress"
            data-progress-visible={progressVisible}
            aria-hidden={!progressVisible}
            aria-label={progressVisible ? `Разогрев ${view.progressText}` : undefined}
          >
          <div className="coffee-progress__track">
            {presentationProgress !== null && <span style={{ width: `${presentationProgress * 100}%`, backgroundColor: "var(--cc-coffee-progress-color)" }} />}
          </div>
            <output>{editorPreview ? "Предпросмотр" : view.progressText}</output>
          </div>
        )}

        {showsPolicyNote && (
          <p className={`coffee-policy-note ${data.timingPolicy.stale ? "coffee-policy-note--stale" : ""}`}>
            {view.timingMessage}
          </p>
        )}

        {(activeAction || shouldRenderDelayedStart) && (
          <div
            className={`coffee-action-row coffee-action-row--${appearance.buttonLayout}`}
            data-button-layout={appearance.buttonLayout}
          >
            {activeAction && (
              <button
                className="primary-action"
                type="button"
                data-coffee-action={presentationStage === "off" ? "off-primary" : "on-quiet"}
                data-editor-locked={!interactive && activeAction.enabled && Boolean(onAction) && !actionPending ? "true" : undefined}
                aria-label={!interactive ? `${activeAction.title}. Недоступно в режиме редактирования.` : undefined}
                disabled={!interactive || !activeAction.enabled || !onAction || actionPending}
                onClick={() => { if (interactive) onAction?.(service, activeAction.id); }}
              >
                {actionPending ? "Подтверждаем…" : activeAction.title}
              </button>
            )}
            {shouldRenderDelayedStart && (
              <button
                type="button"
                className="coffee-delayed-start-action"
                data-testid="coffee-delayed-start-action"
                aria-label={!interactive ? `${delayedStartLabel}. Недоступно в режиме редактирования.` : delayedStartLabel}
                title={delayedStartLabel}
                data-editor-locked={!interactive && Boolean(onDelayedStart) && !delayedStartPending ? "true" : undefined}
                disabled={!interactive || delayedStartPending || !onDelayedStart}
                onClick={() => { if (interactive) onDelayedStart?.(); }}
              >
                <Icon name="timer" size={22} />
              </button>
            )}
          </div>
        )}
        {activeAction && !activeAction.enabled && (
          <span className="action-hint">Управление сейчас недоступно.</span>
        )}
        {variant === "overview" && appearance.showAuthority && (
          <p className="coffee-authority">Источник: Home Assistant</p>
        )}
      </div>

      <div className="coffee-asset" data-fit={manifest.visualAsset?.fit ?? "contain"} data-image-visible={appearance.showImage}>
        {v3VisualSkinEnabled && appearance.showImage && (
          <span className="cc-coffee-dial">
            <RingGauge reading={coffeeReading} tone={presentationStage === "ready" ? "success" : "heat"}
              size={148} label={coffeeReading.kind === "progress" ? `${presentationLabel} · ${view.progressText}` : presentationLabel} />
          </span>
        )}
        {v3VisualSkinEnabled ? cabinArtwork : coffeeVisual}
        {coffeeActivity}
      </div>
    </article>
  );
}

export function HomeDeviceWidget({
  service,
  prominent = false
}: {
  service: ServiceSnapshot;
  prominent?: boolean;
}) {
  const data = service.data as unknown as KettleData;
  const state =
    data.stage === "on" ? "Включён" : data.stage === "off" ? "Выключен" : "Недоступен";

  return (
    <article
      className={`device-control ${prominent ? "device-control--prominent" : ""}`}
      data-testid={`widget-${service.id}`}
    >
      <div>
        <p className="section-kicker">Домашнее устройство</p>
        <h3>{service.title}</h3>
      </div>
      <div className="device-control__state">
        <strong>{state}</strong>
        <HealthMark health={service.health} compact />
      </div>
    </article>
  );
}

export function ServiceRow({ service }: { service: ServiceSnapshot }) {
  const incidents = service.presentation?.incidents ?? (service.health === "healthy" ? 0 : 1);
  const sourceLabels = {
    live: "актуальные данные",
    cached: "последние доступные данные",
    fixture: "тестовый режим",
    stale: "данные могут быть устаревшими",
    unavailable: "нет данных"
  } as const;
  const avalar = useAvalarActions();
  const { explainAvailability } = useAccess();
  const avalarActions = avalar.actionsFor(service);

  return (
    <article className={`service-row ${service.presentation?.group === "AVALAR" && service.presentation.environment !== "stage" ? "service-row--production" : ""}`} data-testid={`widget-${service.id}`}>
      <div className="service-row__identity">
        <HealthMark health={service.health} compact />
        <div>
          <h3>{service.title}</h3>
          <p>{service.summary}</p>
        </div>
      </div>
      <dl className="service-row__facts">
        <div>
          <dt>Среда</dt>
          <dd>{service.presentation?.environment ?? "—"}</dd>
        </div>
        <div>
          <dt>Свежесть</dt>
          <dd>{service.presentation?.freshnessLabel ?? "нет данных"}</dd>
        </div>
        <div>
          <dt>Источник</dt>
          <dd>{sourceLabels[service.source]}</dd>
        </div>
        <div>
          <dt>Отклик</dt>
          <dd>
            {typeof service.presentation?.latencyMs === "number"
              ? `${service.presentation.latencyMs} ms`
              : "—"}
          </dd>
        </div>
        <div>
          <dt>Проблемы</dt>
          <dd>{incidents}</dd>
        </div>
      </dl>
      <div className="service-row__actions">
        {avalarActions.map((actionId) => {
          const decision = avalar.availabilityFor(actionId);
          const canPress = Boolean(
            decision &&
            !avalar.pendingAction &&
            ["allowed", "elevation_required"].includes(decision.availability)
          );
          const locked = decision?.availability === "elevation_required";
          return (
            <button
              key={actionId}
              type="button"
              className={`service-action service-action--${decision?.availability ?? "unavailable"}`}
              disabled={!canPress}
              title={decision ? explainAvailability(decision.availability) : "Действие недоступно"}
              onClick={() => void avalar.run(service, actionId)}
            >
              {locked ? "🔒 " : ""}{titleForServiceAction(service, actionId)}
            </button>
          );
        })}
        {!avalarActions.length && service.actions
          .filter((action) => action.enabled)
          .map((action) => (
            <button key={action.id} type="button" disabled title="Action executor is unavailable">
              {action.title}
            </button>
          ))}
        <button type="button" className="text-action">Подробнее</button>
      </div>
    </article>
  );
}

export function GenericServiceWidget({ service }: { service: ServiceSnapshot }) {
  return (
    <article className="dev-widget" data-testid={`widget-${service.id}`}>
      <header className="dev-widget__header">
        <div>
          <p className="section-kicker">{service.dataContract}</p>
          <h2>{service.title}</h2>
        </div>
        <HealthMark health={service.health} />
      </header>
      <p>{service.summary}</p>
      <footer className="dev-widget__footer">
        <span>{service.actions.length ? `${service.actions.length} actions` : "monitor-only"}</span>
        <span>generic fallback</span>
      </footer>
    </article>
  );
}
