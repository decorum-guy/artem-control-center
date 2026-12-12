import { useEffect, useLayoutEffect, useRef, useState, type CSSProperties, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { Icon } from "../../icons";
import { v3VisualSkinEnabled } from "../../visualShellConfig";
import { ErrorBoundary } from "../../ErrorBoundary";
import { OverviewUnavailableWidget, TrustedOverviewWidget } from "./overviewRenderers";
import type { OverviewRuntimeContext } from "./overviewRuntime";
import type { OverviewProjectionResult, OverviewProjectionItem } from "./layoutValidation";
import { EditableWidgetFrame } from "./EditableWidgetFrame";
import { usePortraitViewport } from "../../viewportLayout";
import { resolveOverviewWidgetSize, type OverviewWidgetDefinition } from "./overviewRegistry";

function gridItemStyle(item: OverviewProjectionItem): CSSProperties {
  return {
    gridColumn: `${item.placement.x + 1} / span ${item.placement.w}`,
    gridRow: `${item.placement.y + 1} / span ${item.placement.h}`
  };
}

function renderProjectionItem(
  item: OverviewProjectionItem,
  runtime: OverviewRuntimeContext
): ReactNode {
  if (item.state === "fallback") {
    return <OverviewUnavailableWidget reason={item.fallbackReason ?? "unknown"} />;
  }
  return (
    <ErrorBoundary title={item.definition?.title ?? "Виджет"}>
      <TrustedOverviewWidget item={item} runtime={runtime} />
    </ErrorBoundary>
  );
}

type WidgetTarget = OverviewProjectionItem & { definition: OverviewWidgetDefinition };

function isWidgetTarget(item: OverviewProjectionItem): item is WidgetTarget {
  return item.state === "rendered" && item.definition !== null;
}

function widgetTargetId(item: OverviewProjectionItem): string {
  return `overview-widget-${item.canonicalIndex}`;
}

function scrollBehavior(): ScrollBehavior {
  return document.documentElement.dataset.motion === "full" && !window.matchMedia("(prefers-reduced-motion: reduce)").matches
    ? "smooth" : "instant";
}

// Only the projected frames are destinations. The links never invoke a widget action.
export function OverviewWidgetLinks({ projection, width }: { projection: OverviewProjectionResult; width: number }) {
  const targets = projection.items.filter(isWidgetTarget)
    .sort((a, b) => a.placement.y - b.placement.y || a.placement.x - b.placement.x);
  if (!v3VisualSkinEnabled || !targets.length) return null;
  return <WidgetLinks targets={targets} width={width} />;
}

function WidgetLinks({ targets, width }: { targets: WidgetTarget[]; width: number }) {
  const anchor = useRef<HTMLDivElement>(null);
  const lastTarget = useRef<string | null>(null);
  const restoreFocus = useRef(false);
  const [dock, setDock] = useState<HTMLElement | null>(null);
  const portrait = usePortraitViewport();
  // Moving a multi-row toolbar would change the scroll offset mid-jump.
  // Leave room for the return button and, in portrait, the section menu.
  const toolbarWidth = targets.length * 72;
  const dockWidth = targets.length * 61 + (portrait ? 136 : 68);
  const docked = dock !== null && width >= Math.max(640, toolbarWidth, dockWidth);

  useEffect(() => {
    const route = anchor.current?.closest<HTMLElement>(".v2-route-content");
    if (!route) return;
    let visible = false;
    const update = () => {
      const scrolled = route.scrollTop > 48;
      if (scrolled === visible) return;
      visible = scrolled;
      setDock(scrolled ? route.parentElement : null);
    };
    update();
    route.addEventListener("scroll", update, { passive: true });
    return () => route.removeEventListener("scroll", update);
  }, []);

  useLayoutEffect(() => {
    if (dock || !restoreFocus.current) return;
    restoreFocus.current = false;
    const link = anchor.current?.querySelector<HTMLButtonElement>(`[aria-controls="${lastTarget.current}"]`)
      ?? anchor.current?.querySelector("button");
    link?.focus({ preventScroll: true });
  }, [dock]);

  function jump(id: string) {
    const frame = document.getElementById(id);
    if (!frame) return;
    restoreFocus.current = false;
    lastTarget.current = id;
    frame.focus({ preventScroll: true });
    frame.scrollIntoView({ block: "start", inline: "nearest", behavior: scrollBehavior() });
  }

  function returnToTop() {
    restoreFocus.current = true;
    anchor.current?.closest(".v2-route-content")?.scrollTo({ top: 0, behavior: scrollBehavior() });
  }

  const links = (
    <nav className="overview-widget-links" aria-label="Быстрый переход к виджету">
      {targets.map(item => {
        const id = widgetTargetId(item);
        const { title, shortTitle, iconKey } = item.definition;
        const label = shortTitle && !title.toLowerCase().includes(shortTitle.toLowerCase())
          ? `${shortTitle} · ${title}` : title;
        return (
          <button type="button" key={item.item.instanceId} aria-controls={id} title={title}
            aria-label={`Перейти к виджету «${label}»`} onClick={() => jump(id)}>
            <Icon name={iconKey} size={20} />
            <span>{shortTitle ?? title}</span>
          </button>
        );
      })}
    </nav>
  );

  return (
    <>
      <div className="overview-widget-anchor" ref={anchor} style={{ "--widget-count": targets.length } as CSSProperties}>
        {!docked && links}
      </div>
      {dock && createPortal(
        <div className="overview-widget-dock">
          {docked && links}
          <button type="button" className="overview-back-to-top" aria-label="Вернуться наверх" title="Наверх"
            onClick={returnToTop}>
            {!docked && <span>Наверх</span>}
            <Icon name="arrow-to-top" size={26} />
          </button>
        </div>, dock
      )}
    </>
  );
}

export function DashboardGrid({
  projection,
  className,
  runtime,
  editMode = false,
  selectedInstanceId,
  chromeHiddenInstanceId,
  editingDisabled = false,
  onSelect,
  onMove,
  onResize,
  onRemove,
  onOpenAppearance,
  onAnnounce
}: {
  projection: OverviewProjectionResult;
  className?: string;
  runtime: OverviewRuntimeContext;
  editMode?: boolean;
  selectedInstanceId?: string | null;
  chromeHiddenInstanceId?: string | null;
  editingDisabled?: boolean;
  onSelect?: (instanceId: string) => void;
  onMove?: (instanceId: string, dx: number, dy: number) => void;
  onResize?: (instanceId: string, sizeVariant: string) => void;
  onRemove?: (instanceId: string) => void;
  onOpenAppearance?: (instanceId: string) => void;
  onAnnounce?: (message: string) => void;
}): ReactNode {
  const portrait = usePortraitViewport();
  const profileStyle = {
    "--overview-grid-columns": String(projection.profile.columns),
    "--overview-grid-row-height": typeof projection.profile.rowHeight === "number"
      ? `${projection.profile.rowHeight}px`
      : "auto",
    "--overview-grid-gap": `${projection.profile.gap}px`
  } as CSSProperties;

  return (
    <section
      className={["overview-v2-grid-shell", className].filter(Boolean).join(" ")}
      data-testid="overview-grid"
      data-grid-profile={projection.profile.id}
      data-grid-columns={projection.profile.columns}
      data-grid-issue-count={projection.issues.length}
    >
      <div className="overview-v2-grid" style={profileStyle}>
        {projection.items.map((item, index) => (
          <div
            className="overview-v2-grid-item"
            {...(!editMode && v3VisualSkinEnabled && isWidgetTarget(item) && {
              id: widgetTargetId(item), tabIndex: -1, role: "group", "aria-label": item.definition.title
            })}
            key={projection.items.some((other, otherIndex) => otherIndex !== index && other.item.instanceId === item.item.instanceId) ? `${item.item.instanceId}-${index}` : item.item.instanceId}
            data-testid="overview-grid-item"
            data-instance-id={item.item.instanceId}
            data-widget-type={item.item.widgetType}
            data-grid-state={item.state}
            data-size-variant={item.sizeVariant ?? ""}
            data-grid-x={item.placement.x}
            data-grid-y={item.placement.y}
            data-grid-w={item.placement.w}
            data-grid-h={item.placement.h}
            style={{ ...gridItemStyle(item), ...(portrait ? { minHeight: `${Math.max(100, (item.definition ? resolveOverviewWidgetSize(item.definition, item.item.sizeVariant)?.h ?? 2 : 2) * 60 + 24)}px` } : {}) }}
          >
            {editMode && onSelect && onMove && onResize && onRemove && onOpenAppearance && onAnnounce ? (
              <EditableWidgetFrame
                item={item.item}
                selected={selectedInstanceId === item.item.instanceId}
                hideEditorChrome={chromeHiddenInstanceId === item.item.instanceId}
                disabled={editingDisabled}
                flowMode={portrait}
                onSelect={() => onSelect(item.item.instanceId)}
                onMove={(dx, dy) => onMove(item.item.instanceId, dx, dy)}
                onResize={(sizeVariant) => onResize(item.item.instanceId, sizeVariant)}
                onRemove={() => onRemove(item.item.instanceId)}
                onOpenAppearance={() => onOpenAppearance(item.item.instanceId)}
                onAnnounce={onAnnounce}
              >
                {renderProjectionItem(item, runtime)}
              </EditableWidgetFrame>
            ) : renderProjectionItem(item, runtime)}
          </div>
        ))}
      </div>
    </section>
  );
}
