import type { CSSProperties, ReactNode } from "react";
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

function isDeviceTarget(item: OverviewProjectionItem): item is OverviewProjectionItem & { definition: OverviewWidgetDefinition } {
  return item.state === "rendered" && item.definition?.category === "Дом";
}

function deviceTargetId(item: OverviewProjectionItem): string {
  return `overview-device-${item.canonicalIndex}`;
}

// Use the same projection as the grid. Hidden devices and fallback tiles never
// become shortcuts, and moving focus to the frame cannot issue a command.
export function OverviewDeviceLinks({ projection }: { projection: OverviewProjectionResult }) {
  const devices = projection.items.filter(isDeviceTarget);
  if (!v3VisualSkinEnabled || devices.length < 2) return null;
  return (
    <nav className="overview-device-links" aria-label="Быстрый переход к устройству">
      {devices.map((item) => {
        const target = deviceTargetId(item);
        const { definition } = item;
        return (
          <button type="button" key={target} aria-controls={target}
            aria-label={`Перейти к виджету «${definition.title}»`}
            onClick={() => {
              const frame = document.getElementById(target);
              frame?.focus({ preventScroll: true });
              frame?.scrollIntoView({ block: "center", inline: "nearest" });
            }}>
            <Icon name={definition.iconKey} size={19} />
            <span>{definition.title}</span>
          </button>
        );
      })}
    </nav>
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
            {...(!editMode && v3VisualSkinEnabled && isDeviceTarget(item) && {
              id: deviceTargetId(item), tabIndex: -1, role: "group", "aria-label": item.definition.title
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
