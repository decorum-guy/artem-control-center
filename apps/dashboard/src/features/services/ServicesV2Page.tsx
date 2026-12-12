import { useState } from "react";
import type { DashboardSnapshot, ServiceGroup, ServiceSnapshot } from "@artem/contracts";
import { Icon } from "../../icons";
import { ErrorBoundary } from "../../ErrorBoundary";
import { OperationalStatusSummary, RouteHeader, SectionHeader, WorkZone } from "../../ShellPrimitives";
import { CollapsibleGroup } from "../operations/CollapsibleGroup";
import { HealthRow } from "../operations/HealthRow";
import {
  countHealth,
  enabledServices,
  groupServicesWithoutIncidents,
  isHomeDevice,
  serviceGroupLabels,
  serviceGroupOrder,
  servicesByAttention
} from "../operations/routeDensity";
import { ServiceDetailsSheet } from "./ServiceDetailsSheet";
import { useInterfaceCopy } from "../../interfaceCopy";
import { serviceNeedsAttention } from "../../problemModel";

const plural = new Intl.PluralRules("ru");

function serviceCount(count: number) {
  const form = plural.select(count);
  return `${count} ${form === "one" ? "сервис" : form === "few" ? "сервиса" : "сервисов"}`;
}

function summaryDetail(counts: ReturnType<typeof countHealth>) {
  if (!counts.offline && !counts.degraded && !counts.stale) {
    return counts.healthy
      ? <span data-testid="services-all-healthy">Всего {serviceCount(counts.healthy)}</span>
      : "Подключить проект можно в настройках.";
  }
  return (
    <span className="services-counts">
      {counts.healthy > 0 && <span>В норме <strong>{counts.healthy}</strong></span>}
      {counts.degraded > 0 && <span>С ограничениями <strong>{counts.degraded}</strong></span>}
      {counts.stale > 0 && <span>Устаревшие данные <strong>{counts.stale}</strong></span>}
      {counts.offline > 0 && <span>Нет связи <strong>{counts.offline}</strong></span>}
    </span>
  );
}

export function ServicesV2Page({ snapshot }: { snapshot: DashboardSnapshot }) {
  const { copy } = useInterfaceCopy();
  const [detailsId, setDetailsId] = useState<string | null>(null);
  const [expanded, setExpanded] = useState<Set<ServiceGroup>>(() => new Set());
  const catalog = enabledServices(snapshot.services).filter((service) => !isHomeDevice(service));
  const detailsService = catalog.find(service => service.id === detailsId);
  // A disabled or removed service must not keep its actions open, even if it later returns.
  if (detailsId !== null && !detailsService) setDetailsId(null);

  const counts = countHealth(catalog);
  const attention = servicesByAttention(catalog).filter(serviceNeedsAttention);
  const healthyGroups = groupServicesWithoutIncidents(catalog);
  const allExpanded = [...healthyGroups.keys()].every(group => expanded.has(group));
  const quietOffline = catalog.length !== counts.healthy && !attention.length;
  const attentionSummary = !catalog.length
    ? "Нет подключённых сервисов"
    : attention.length ? `Требуют внимания · ${attention.length}`
    : quietOffline ? "Нет активных проблем" : "Всё в норме";

  function toggleGroup(group: ServiceGroup) {
    setExpanded(previous => {
      const next = new Set(previous);
      if (next.has(group)) next.delete(group);
      else next.add(group);
      return next;
    });
  }

  function renderRow(service: ServiceSnapshot) {
    return (
      <ErrorBoundary key={service.id} title={service.title}>
        <HealthRow service={service} onDetails={() => setDetailsId(service.id)} />
      </ErrorBoundary>
    );
  }

  return (
    <div className="services-v2-page" data-testid="route-services-v2">
      <RouteHeader
        variant="compact"
        title={copy("page.services.title")}
        description={copy("page.services.subtitle")}
        data-testid="services-v2-toolbar"
      />

      <WorkZone className="services-attention-zone" data-testid="services-attention-zone" aria-label="Состояние сервисов">
        <OperationalStatusSummary
          statusLabel={attentionSummary}
          tone={attention.length ? "warning" : !catalog.length || quietOffline ? "neutral" : "success"}
          detail={summaryDetail(counts)}
          attention={attention.length > 0}
          data-testid="services-attention-summary"
        />
        {attention.length > 0 && <div className="health-row-list">{attention.map(renderRow)}</div>}
      </WorkZone>

      {healthyGroups.size > 0 && (
        <section className="services-healthy-groups" data-testid="services-healthy-groups">
          <SectionHeader
            eyebrow="Каталог"
            title={attention.length ? "Остальные сервисы" : "Все сервисы"}
            metadata={healthyGroups.size > 1 && (
              <button
                type="button"
                className="services-toggle-all"
                onClick={() => setExpanded(allExpanded ? new Set() : new Set(healthyGroups.keys()))}
              >
                <Icon name={allExpanded ? "chevron-up" : "chevron-down"} size={18} />
                {allExpanded ? "Свернуть все" : "Раскрыть все"}
              </button>
            )}
          />
          {serviceGroupOrder.map(group => {
            const services = healthyGroups.get(group);
            if (!services?.length) return null;
            return (
              <CollapsibleGroup
                key={group}
                label={serviceGroupLabels[group]}
                detail={serviceCount(services.length)}
                open={expanded.has(group)}
                onToggle={() => toggleGroup(group)}
                testId={`healthy-group-${group.toLowerCase().replaceAll(" ", "-")}`}
              >
                <div className="health-row-list health-row-list--healthy">{services.map(renderRow)}</div>
              </CollapsibleGroup>
            );
          })}
        </section>
      )}

      {detailsService && (
        <ServiceDetailsSheet service={detailsService} onClose={() => setDetailsId(null)} />
      )}
    </div>
  );
}
