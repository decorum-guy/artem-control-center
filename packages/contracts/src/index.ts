export type PanelMode = "fixtures" | "read_only" | "integration_test" | "production";
export type HealthState = "healthy" | "degraded" | "offline" | "stale";
export type SourceMode = "live" | "cached" | "fixture" | "stale" | "unavailable";

export type InterfaceCopyNavigationKey =
  | "overview"
  | "weather"
  | "music"
  | "home"
  | "services"
  | "calendar"
  | "tasks"
  | "reminders"
  | "coffeeDiary"
  | "backups"
  | "apps"
  | "system"
  | "settings";
export type InterfaceCopyPageKey = InterfaceCopyNavigationKey;
export type InterfaceCopyField =
  | `navigation.${InterfaceCopyNavigationKey}`
  | "navigationGroup.planning"
  | `page.${InterfaceCopyPageKey}.title`
  | `page.${InterfaceCopyPageKey}.subtitle`;

export interface InterfaceCopyPageText {
  title: string;
  subtitle: string;
}

export interface InterfaceCopyCatalog {
  navigation: {
    overview: string;
    weather: string;
    music: string;
    home: string;
    services: string;
    calendar: string;
    tasks: string;
    reminders: string;
    coffeeDiary: string;
    backups: string;
    apps: string;
    system: string;
    settings: string;
  };
  navigationGroup: {
    planning: string;
  };
  page: {
    overview: InterfaceCopyPageText;
    weather: InterfaceCopyPageText;
    music: InterfaceCopyPageText;
    home: InterfaceCopyPageText;
    services: InterfaceCopyPageText;
    calendar: InterfaceCopyPageText;
    tasks: InterfaceCopyPageText;
    reminders: InterfaceCopyPageText;
    coffeeDiary: InterfaceCopyPageText;
    backups: InterfaceCopyPageText;
    apps: InterfaceCopyPageText;
    system: InterfaceCopyPageText;
    settings: InterfaceCopyPageText;
  };
}

export type InterfaceCopyFieldOverrides<T> = {
  [Key in keyof T]?: string | null;
};

export interface InterfaceCopyOverrides {
  navigation: InterfaceCopyFieldOverrides<InterfaceCopyCatalog["navigation"]>;
  navigationGroup: { planning?: string | null };
  page: {
    overview: Partial<InterfaceCopyPageText>;
    weather: Partial<InterfaceCopyPageText>;
    music: Partial<InterfaceCopyPageText>;
    home: Partial<InterfaceCopyPageText>;
    services: Partial<InterfaceCopyPageText>;
    calendar: Partial<InterfaceCopyPageText>;
    tasks: Partial<InterfaceCopyPageText>;
    reminders: Partial<InterfaceCopyPageText>;
    coffeeDiary: Partial<InterfaceCopyPageText>;
    backups: Partial<InterfaceCopyPageText>;
    apps: Partial<InterfaceCopyPageText>;
    system: Partial<InterfaceCopyPageText>;
    settings: Partial<InterfaceCopyPageText>;
  };
}

export interface InterfaceCopySettings {
  schemaVersion: "interface.copy-settings.v1";
  revision: number;
  /** 0 only when persisted data is unavailable and resetAll is recovery-gated. */
  recoveryRevision: number | null;
  updatedAt: string;
  defaults: InterfaceCopyCatalog;
  overrides: InterfaceCopyOverrides;
  effective: InterfaceCopyCatalog;
  available: boolean;
  warnings: ("stored_copy_settings_unavailable")[];
  writesEnabled: boolean;
}

export interface InterfaceCopyPatch {
  expectedRevision: number;
  field?: InterfaceCopyField;
  value?: string | null;
  resetAll?: boolean;
}
export type CoffeeStage =
  | "off"
  | "turning_on"
  | "warming"
  | "ready"
  | "running"
  | "running_too_long"
  | "turning_off"
  | "unavailable"
  | "stale";
export type CoffeeDeviceState =
  | "off"
  | "on"
  | "turning_on"
  | "turning_off"
  | "unavailable"
  | "stale";
export type KettleStage = "on" | "off" | "unavailable";
export type ServiceCategory =
  | "home-device"
  | "home-infrastructure"
  | "work"
  | "personal-infrastructure"
  | "system"
  | "external";
export type ServiceOverviewPlacement =
  | "primary"
  | "quick-control"
  | "aggregate"
  | "incident-only"
  | "none";
export type ServiceGroup =
  | "AVALAR"
  | "Home infrastructure"
  | "Personal infrastructure"
  | "System"
  | "External services";

export interface ActionDescriptor {
  id: string;
  title: string;
  enabled: boolean;
  risk: "low" | "medium" | "high";
}

export interface CoffeeMachineState {
  entityId: "switch.kofemashina";
  authority: "home-assistant";
  state: CoffeeDeviceState;
  available: boolean;
  turnedOnAt: string | null;
  entityLastChangedAt: string | null;
  observedAt: string;
  stale: boolean;
}

export interface CoffeeTimingPolicy {
  source: "home-assistant";
  warmupDurationSeconds: number | null;
  longRunningThresholdSeconds: number | null;
  fetchedAt: string | null;
  stale: boolean;
  sourceAvailable: boolean;
  sourceRevision: string | null;
}

export interface CoffeeData {
  machine: CoffeeMachineState;
  timingPolicy: CoffeeTimingPolicy;
  delayedStart?: CoffeeDelayedStartRecord | null;
}

export type CoffeeDelayedStartStatus = "pending" | "executing" | "succeeded" | "failed" | "cancelled";

export interface CoffeeDelayedStartRecord {
  schemaVersion: "coffee.delayed-start.v1";
  scheduleId: string;
  requestId: string;
  delayMinutes: number;
  status: CoffeeDelayedStartStatus;
  dueAt: string;
  createdAt: string;
  updatedAt: string;
  failureCode: string | null;
}

export interface CoffeeDelayedStartResponse {
  schemaVersion: 1;
  schedule: CoffeeDelayedStartRecord | null;
  available: boolean;
  writesEnabled: boolean;
}

export type CoffeeDiaryPreferredDrink = "espresso" | "milk" | "universal";

export interface CoffeeDiaryPhoto {
  id: string;
  beanId: string;
  storageId: string;
  mediaType: string;
  byteSize: number;
  width: number;
  height: number;
  sha256: string;
  createdAt: string;
  deletedAt: string | null;
}

export interface CoffeeDiaryBean {
  id: string;
  version: number;
  name: string;
  grindDescription: string | null;
  preferredDrink: CoffeeDiaryPreferredDrink | null;
  roaster: string | null;
  roastDate: string | null;
  roastLevel: string | null;
  roastNotes: string | null;
  origin: string | null;
  processing: string | null;
  notes: string | null;
  favoriteExtractionId: string | null;
  photoIds: string[];
  createdAt: string;
  updatedAt: string;
  deletedAt: string | null;
}

export interface CoffeeDiaryExtraction {
  id: string;
  version: number;
  beanId: string;
  brewedAt: string;
  doseGrams: number;
  extractionSeconds: number;
  yieldGrams: number;
  notes: string | null;
  rating: number | null;
  createdAt: string;
  updatedAt: string;
  deletedAt: string | null;
}

export interface CoffeeDiaryCollection {
  schemaVersion: "coffee.diary.v1";
  revision: number;
  updatedAt: string;
  beans: CoffeeDiaryBean[];
  recentExtractions: CoffeeDiaryExtraction[];
  photos: CoffeeDiaryPhoto[];
  beanCount: number;
  extractionCount: number;
}

export interface CoffeeDiaryBeanDetail {
  bean: CoffeeDiaryBean;
  extractions: CoffeeDiaryExtraction[];
}

export interface CoffeeDiaryExport {
  schemaVersion: "coffee.diary.export.v1";
  sourceSchemaVersion: "coffee.diary.v1";
  revision: number;
  updatedAt: string;
  beans: CoffeeDiaryBean[];
  extractions: CoffeeDiaryExtraction[];
  photos: CoffeeDiaryPhoto[];
}

export type CoffeeDiaryUploadSessionState = "created" | "uploading" | "uploaded" | "consumed" | "cancelled" | "expired";

export interface CoffeeDiaryUploadSession {
  sessionId: string;
  state: CoffeeDiaryUploadSessionState;
  expiresAt: string;
  remainingSeconds: number;
  uploadUrl?: string;
  pendingAttachmentId: string | null;
  photoId: string | null;
}

export interface CoffeeDiaryPhotoUploadResult {
  state: "uploaded" | "consumed";
  pendingAttachmentId: string | null;
  photoId: string | null;
}

export interface KettleData {
  stage: KettleStage;
  entityId: "water_heater.kukhnia_chainik";
  authority: "home-assistant";
  available: boolean;
  currentTemperature: number | null;
  targetTemperature: number | null;
  operationMode: "on" | "off" | "white_tea" | "green_tea" | "red_tea" | "herbal_tea" | "flower_tea" | "puerh_tea" | "oolong_tea" | "black_tea" | null;
  availableTeaModes: Array<"white_tea" | "green_tea" | "red_tea" | "herbal_tea" | "flower_tea" | "puerh_tea" | "oolong_tea" | "black_tea">;
  observedAt: string;
  stale: boolean;
}

export type RogG703DeviceStatus =
  | "online"
  | "offline"
  | "waking"
  | "sleeping"
  | "hibernating"
  | "unavailable";

export interface RogG703Data {
  targetId: "rog_g703gi";
  status: RogG703DeviceStatus;
  observedAt: string;
  lastTransitionAt: string;
  lastError: string | null;
}

export interface ServicePresentation {
  category: ServiceCategory;
  group: ServiceGroup;
  overview: ServiceOverviewPlacement;
  priority: number;
  environment?: string | null;
  freshnessLabel?: string | null;
  latencyMs?: number | null;
  incidents?: number;
  role?: "home-authority" | "timing-policy" | null;
}

export interface ServiceSnapshot {
  id: string;
  title: string;
  enabled: boolean;
  dataContract: string;
  health: HealthState;
  source: SourceMode;
  summary: string;
  actions: ActionDescriptor[];
  data: CoffeeData | KettleData | Record<string, unknown>;
  presentation?: ServicePresentation;
}

export type DiagnosticsProblemState =
  | "checking"
  | "offline"
  | "degraded"
  | "stale"
  | "error"
  | "recovered";
export type DiagnosticsSeverity = "info" | "warning" | "error";

/** Fixed, sanitized support evidence. This is deliberately not an upstream payload. */
export interface DiagnosticsTechnicalEvidence {
  kind: "service" | "planning-domain" | "planning-provider" | "planning-aggregate";
  source: "reminders" | "tasks" | "calendar" | "projects" | "planning-status" | null;
  domain: "reminders" | "tasks" | "calendar" | null;
  provider: "local" | "icloud" | "hse" | null;
  providerId: string | null;
  status: string | null;
  errorCode: string | null;
  consecutiveFailures: number | null;
  lastAttemptedAt: string | null;
  lastSuccessfulAt: string | null;
  observedAt: string | null;
  cacheUsed: boolean | null;
  fallbackUsed: boolean | null;
  resultStatus: string | null;
  projectionStatus: string | null;
}

export interface DiagnosticsProblem {
  id: string;
  subsystem: string;
  severity: DiagnosticsSeverity;
  state: DiagnosticsProblemState;
  current: boolean;
  summary: string;
  firstObservedAt: string | null;
  lastObservedAt: string;
  lastHealthyAt: string | null;
  freshness: string | null;
  correlationCode: string | null;
  technicalEvidence?: DiagnosticsTechnicalEvidence | null;
}

export interface DiagnosticsTransition {
  problemId: string;
  subsystem: string;
  fromState: DiagnosticsProblemState | null;
  toState: DiagnosticsProblemState;
  current: boolean;
  observedAt: string;
  summary: string;
}

export interface DiagnosticsCollectorStatus {
  collector: string;
  status: "ok" | "error";
  code: string | null;
}

export interface DiagnosticsCalendarQuery {
  scopeType: "ACTUAL_REQUEST_RANGE" | "PROJECTION_SCOPE";
  fromDate: string;
  toDate: string;
  requestFromUtc: string | null;
  requestToUtc: string | null;
  view: "today" | "agenda" | null;
  timezone: string;
  observedAt: string;
  lastSyncedAt: string | null;
  resultStatus: "success_nonempty" | "success_empty" | "degraded" | "error" | "unavailable";
  itemCount: number;
  sourceCount: number;
  calendarCount: number;
  sourceStatus: string | null;
  cacheUsed: boolean;
  fallbackUsed: boolean;
  projectionStatus: "current" | "cached" | "empty" | "unavailable";
  projectionScope: string | null;
  providers: DiagnosticsProviderSummary[];
}

export interface DiagnosticsProviderSummary {
  id: string;
  kind: "native" | "external";
  provider: "local" | "icloud" | "hse";
  label: string;
  status: string;
  errorCode: string | null;
  configured: boolean;
  lastSyncedAt: string | null;
  observedAt: string | null;
  calendarCount: number;
}

export interface DiagnosticsPlanningSummary {
  schemaVersion: string | null;
  sourceStatus: string | null;
  lastSyncedAt: string | null;
  staleAfter: string | null;
  remindersCount: number;
  tasksCount: number;
  calendarCount: number;
  cacheUsed: boolean;
  providers: DiagnosticsProviderSummary[];
}

export interface DiagnosticsMutationGates {
  writesEnabled: boolean;
  coffeeActionsEnabled: boolean;
  kettleActionsEnabled?: boolean;
  coffeeTimingWritesEnabled: boolean;
  coffeeNotificationWritesEnabled: boolean;
  planningReminderMutationsEnabled: boolean;
  planningTaskMutationsEnabled: boolean;
  planningCalendarMutationsEnabled: boolean;
  planningProviderCalendarMutationsEnabled?: boolean;
}

export interface DiagnosticsReport {
  schemaVersion: "diagnostics.v1";
  generatedAt: string;
  buildRevision: string;
  mode: PanelMode;
  snapshotRevision: number;
  problems: DiagnosticsProblem[];
  recentTransitions: DiagnosticsTransition[];
  collectorStatus: DiagnosticsCollectorStatus[];
  planning: DiagnosticsPlanningSummary;
  calendar: DiagnosticsCalendarQuery;
  calendarReads: DiagnosticsCalendarQuery[];
  mutationGates: DiagnosticsMutationGates;
}

export type PlanningSourceStatus = "current" | "stale" | "offline" | "degraded";
export type PlanningHealthIssueSource = "reminders" | "tasks" | "calendar" | "projects" | "planning-status";
export type PlanningHealthIssueStatus = "retrying" | "degraded" | "stale" | "unavailable";
export type PlanningDomainHealthStatus = "current" | PlanningHealthIssueStatus;

export interface PlanningHealthIssue {
  source: PlanningHealthIssueSource;
  status: PlanningHealthIssueStatus;
  consecutiveFailures: number;
  lastAttemptedAt: string | null;
  lastSuccessfulAt: string | null;
  errorCode: string | null;
  /** False means an owner/system incident that does not describe data freshness. */
  affectsDataFreshness: boolean;
}

export interface PlanningDomainHealth {
  domain: Exclude<PlanningHealthIssueSource, "planning-status">;
  status: PlanningDomainHealthStatus;
  consecutiveFailures: number;
  lastAttemptedAt: string | null;
  lastSuccessfulAt: string | null;
}

/** Server-owned refresh evidence. `sourceStatus` remains the aggregate owner state. */
export interface PlanningHealthEvidence {
  lastAttemptedAt: string | null;
  lastSuccessfulAt: string | null;
  consecutiveFailures: number;
  issues: PlanningHealthIssue[];
  domains: PlanningDomainHealth[];
}
export type PlanningSource =
  | "alice"
  | "telegram"
  | "panel-agent"
  | "operator"
  | "ticktick"
  | "calendar-provider"
  | "system";
export type PlanningReminderStatus = "pending" | "due" | "completed" | "cancelled";
export type PlanningDeliveryState = "not_due" | "queued" | "retrying" | "delivered" | "failed";
export type PlanningTaskPriority = "none" | "low" | "normal" | "high";
export type PlanningTaskStatus = "open" | "completed" | "archived";
export type PlanningCapability = "read" | "create" | "update" | "complete" | "cancel" | "delete";

export interface PlanningCapabilitySet {
  read: boolean;
  create: boolean;
  update: boolean;
  complete: boolean;
  cancel: boolean;
  delete: boolean;
}

/** Frontend-safe calendar identity. Provider transport and credentials never cross this boundary. */
export interface PlanningCalendarIdentity {
  providerId: string;
  providerLabel: string;
  calendarId: string;
  calendarLabel: string;
}

export type PlanningEventSyncState =
  | "local_only"
  | "pending"
  | "synced"
  | "stale"
  | "conflict"
  | "error";

export interface PlanningReminder {
  id: string;
  version: number;
  source: PlanningSource;
  sourceLabel: string;
  title: string;
  /** Optional canonical reminder details; omitted by older read projections. */
  notes?: string | null;
  dueAtUtc: string;
  timezone: string;
  status: PlanningReminderStatus;
  deliveryState: PlanningDeliveryState;
  createdAt: string;
  updatedAt: string;
}

export interface PlanningTask {
  id: string;
  version: number;
  source: PlanningSource;
  sourceLabel: string;
  title: string;
  notes: string | null;
  priority: PlanningTaskPriority;
  status: PlanningTaskStatus;
  dueDate: string | null;
  dueTime: string | null;
  timezone: string | null;
  projectId: string | null;
  sourceRef: string | null;
  completedAt: string | null;
  archivedAt: string | null;
  deletedAt: string | null;
  createdAt: string;
  updatedAt: string;
}

export interface PlanningCalendarEvent {
  id: string;
  version: number;
  source: PlanningSource;
  sourceLabel: string;
  calendarIdentity?: PlanningCalendarIdentity | null;
  title: string;
  notes: string | null;
  location: string | null;
  allDay: boolean;
  timezone: string;
  syncState: PlanningEventSyncState;
  localOnlyMutable: boolean;
  canEdit?: boolean;
  canDelete?: boolean;
  providerWriteState?: PlanningProviderWriteState | null;
  startAtUtc: string | null;
  endAtUtc: string | null;
  startDate: string | null;
  endDateExclusive: string | null;
  deletedAt: string | null;
  createdAt: string;
  updatedAt: string;
}

export interface PlanningProject {
  id: string;
  version: number;
  source: PlanningSource;
  sourceLabel: string;
  name: string;
  createdAt: string;
  updatedAt: string;
}

export interface PlanningConflict {
  id: string;
  eventIds: string[];
  source: "system";
  sourceLabel: "Panel Agent";
  startAtUtc: string | null;
  endAtUtc: string | null;
}

export interface PlanningTaskCapabilities {
  create: boolean;
  edit: boolean;
  complete: boolean;
  archive: boolean;
}

export interface PlanningCalendarCapabilities {
  create: boolean;
  edit: boolean;
  delete: boolean;
}

export type PlanningProviderWriteState = "writable" | "candidate" | "read_only" | "unavailable";

export interface PlanningProviderCapabilities {
  providerKind: "icloud";
  readIntegrationEnabled: boolean;
  configured: boolean;
  writesEnabled: boolean;
  canCreateCalendar: boolean;
}

export interface PlanningCalendarDestination {
  id: string;
  label: string;
  color: string | null;
  providerKind: "icloud";
  writeState: PlanningProviderWriteState;
  canCreateEvent: boolean;
  canDeleteCalendar: boolean;
}

export interface PlanningCapabilities {
  create: boolean;
  edit: boolean;
  complete: boolean;
  cancel: boolean;
  delete: boolean;
  voice: boolean;
  providerSync: boolean;
  tasks: PlanningTaskCapabilities;
  calendar: PlanningCalendarCapabilities;
}

export type PlanningProviderFreshnessStatus = "current" | "stale" | "error" | "not_configured" | "disabled";

export interface PlanningCalendarSourceCalendar {
  id: string;
  label: string;
  color: string | null;
  enabled: boolean;
  status: PlanningProviderFreshnessStatus;
  /** Latest sanitized provider-attempt category; absent only in older snapshots. */
  errorCode?: string | null;
  lastSyncedAt: string | null;
  observedAt: string | null;
}

/** Browser-safe provider source projection; upstream account and transport identities are dropped. */
export interface PlanningProviderStatus {
  id: string;
  kind: "native" | "external";
  provider: "local" | "icloud" | "hse";
  label: string;
  status: PlanningProviderFreshnessStatus;
  /** Latest sanitized provider-attempt category; absent only in older snapshots. */
  errorCode?: string | null;
  configured: boolean;
  lastSyncedAt: string | null;
  observedAt: string | null;
  calendars: PlanningCalendarSourceCalendar[];
}

export type PlanningCalendarSource = PlanningProviderStatus;

/** Panel-owned display preferences. These never alter provider metadata. */
export interface CalendarDisplayColorOverride {
  providerId: string;
  calendarId: string;
  color: string;
}

export type CalendarEventMarkerStyle = "dots" | "bars";

export interface CalendarDisplayPreferences {
  schemaVersion: "calendar.display-preferences.v1";
  revision: number;
  updatedAt: string;
  overrides: CalendarDisplayColorOverride[];
  eventMarkerStyle: CalendarEventMarkerStyle;
  available: boolean;
  warnings: "stored_preferences_unavailable"[];
  writesEnabled: boolean;
}

/** Source-owned presentation visibility; this is intentionally not a device-management API. */
export type OwnerFacingDeviceKey = "kettle";
export type OverviewLightStripId = "living-room-light-strip" | "bedroom-ble-light-strip";

export interface DeviceVisibilityState {
  key: OwnerFacingDeviceKey;
  label: string;
  defaultVisible: boolean;
  visible: boolean;
}

export interface DeviceVisibilitySettings {
  schemaVersion: "device.visibility.v1";
  revision: number;
  updatedAt: string;
  devices: DeviceVisibilityState[];
  overviewLightStripId: OverviewLightStripId | null;
  available: boolean;
  warnings: "stored_device_visibility_unavailable"[];
  writesEnabled: boolean;
}

/** Browser-safe closed project registry inventory and mutation bodies. */
export interface ProjectRegistryMonitor {
  adapter: "http" | "avalar";
  urlEnv: string;
  intervalSeconds: number;
  staleAfterSeconds: number;
}

export interface ProjectRegistryDetails {
  adapter: "avalar-ssh";
}

export interface ProjectRegistryBackupCapabilities {
  profiles: string[];
}

export interface ProjectRegistryProjectCapabilities {
  backups: ProjectRegistryBackupCapabilities;
}

export interface ProjectRegistryService {
  id: string;
  monitor: ProjectRegistryMonitor;
  details?: ProjectRegistryDetails;
  actions: string[];
  backupProfile?: string;
  presentation: { widget: "core.generic-service" };
}

export interface ProjectRegistryEnvironment {
  id: string;
  services: ProjectRegistryService[];
}

export interface ProjectRegistryProject {
  id: string;
  name: string;
  enabled: boolean;
  category: "external" | "work";
  capabilities?: ProjectRegistryProjectCapabilities;
  environments: ProjectRegistryEnvironment[];
}

export interface ProjectRegistrySettings {
  schemaVersion: "project.registry.v1";
  revision: number;
  available: boolean;
  errorCode:
    | "config_read_error"
    | "config_not_a_file"
    | "config_too_large"
    | "malformed_yaml"
    | "invalid_schema"
    | "example_config_not_runtime"
    | "config_unavailable"
    | null;
  projects: ProjectRegistryProject[];
  writesEnabled: boolean;
  manageCapability: "settings.projects.manage";
  manageMinimumProfile: "full";
}

export interface ProjectRegistryProjectInput {
  id: string;
  name: string;
  enabled?: boolean;
  category: "external" | "work";
  capabilities?: ProjectRegistryProjectCapabilities;
  environments: Array<{
    id: string;
    services: Array<{
      id: string;
      capabilities: {
        monitor: {
          adapter: "http" | "avalar";
          url_env: string;
          interval_seconds?: number;
          stale_after_seconds?: number;
        };
        details?: { adapter: "avalar-ssh" };
        actions?: string[];
        backupProfile?: string;
      };
      presentation?: { widget?: "core.generic-service" };
    }>;
  }>;
}

export interface ProjectRegistryMutationRequest {
  expectedRevision: number;
  project: ProjectRegistryProjectInput;
}

export interface ProjectRegistryDeleteRequest {
  expectedRevision: number;
}

export interface PlanningSnapshot {
  schemaVersion: "planning.panel.v1";
  generatedAt: string;
  sourceStatus: PlanningSourceStatus;
  /** Additive server-owned refresh evidence; omitted only by older cached snapshots. */
  health?: PlanningHealthEvidence;
  /** Server/deployment writer gate, distinct from profile permissions. */
  reminderMutationsEnabled?: boolean;
  /** Server/deployment task writer gate, distinct from profile permissions. */
  taskMutationsEnabled?: boolean;
  /** Server/deployment calendar writer gate, distinct from profile permissions. */
  calendarMutationsEnabled?: boolean;
  /** Independent provider write gate; omitted only by older snapshots. */
  providerCalendarMutationsEnabled?: boolean;
  providerCapabilities?: PlanningProviderCapabilities | null;
  lastSyncedAt: string | null;
  staleAfter: string | null;
  reminders: {
    upcoming: PlanningReminder[];
    overdue: PlanningReminder[];
    deliveryFailures: PlanningReminder[];
  };
  tasks: {
    today: PlanningTask[];
    overdue: PlanningTask[];
    upcoming: PlanningTask[];
    /** Present in current projections; omitted only by older cached snapshots. */
    undated?: PlanningTask[];
    projects: PlanningProject[];
  };
  calendar: {
    today: PlanningCalendarEvent[];
    upcoming: PlanningCalendarEvent[];
    conflicts: PlanningConflict[];
  };
  capabilities: PlanningCapabilities;
  providerStatuses: PlanningProviderStatus[];
}

export interface StationPlayback {
  status: "playing" | "paused" | "idle" | "stale" | "auth_required";
  title: string | null;
  artist: string | null;
  coverPath: string | null;
  observedAt: string | null;
  trackId?: string | null;
  volume?: number | null;
}

export interface StationRetention {
  activeSince: string | null;
  samples: {
    startedAt: string;
    endedAt: string;
    seconds: number;
    outcome: "cleared" | "new_media" | "resumed" | "signal_lost";
  }[];
}

export interface StationReminderList {
  status: "not_configured" | "loading" | "fresh" | "partial" | "stale" | "auth_required";
  observedAt: string | null;
  canCreate?: boolean;
  voiceTargetConfigured?: boolean;
  canReschedule?: boolean;
  canEdit?: boolean;
  canDelete?: boolean;
  items: {
    id: string;
    title: string;
    dueAt: string | null;
    timezone: string;
    repeats: boolean;
    version?: string | null;
    scheduleMode?: "once" | "daily" | "weekly" | "unknown";
    seriesStartAt?: string | null;
    delivery?: "station" | "phone" | "both" | "unknown";
  }[];
}

export interface DashboardSnapshot {
  revision: number;
  generatedAt: string;
  mode: PanelMode;
  fixtureScenario: string | null;
  jarvisEnabled?: boolean;
  services: ServiceSnapshot[];
  planning?: PlanningSnapshot | null;
  stationPlayback?: StationPlayback | null;
  stationRetention?: StationRetention | null;
}

export interface CoffeeTimingSettings {
  schemaVersion: 1;
  source: "home-assistant";
  transport: "alice-tg-bot";
  revision: string;
  observedAt: string;
  warmupMinutes: number;
  longRunningMinutes: number;
  sourceMode: SourceMode;
  writesEnabled: boolean;
}

export interface CoffeeNotificationEventSettings {
  enabled: boolean;
  channels: {
    telegram: boolean;
    iphone: boolean;
  };
}

export interface CoffeeNotificationSettings {
  schemaVersion: 1;
  source: "alice-tg-bot";
  revision: string;
  updatedAt: string | null;
  warmup: CoffeeNotificationEventSettings;
  longRunning: CoffeeNotificationEventSettings;
  sourceMode: SourceMode;
  writesEnabled: boolean;
}

export interface CoffeeActionResponse {
  schemaVersion: 1;
  authority: "home-assistant";
  action: "turn_on" | "turn_off";
  requestId: string;
  confirmedState: "on" | "off";
  alreadyInState: boolean;
  observedAt: string | null;
}

export interface WidgetManifest {
  id: string;
  kind: "specialized" | "generic";
  supportedDataContracts: string[];
  settingsSchema: Record<string, unknown>;
  defaultSection: "overview" | "home" | "services" | "new-items";
  defaultPriority: number;
  visualAsset?: {
    type: "image";
    sourcePath: string;
    fit: "contain" | "cover";
    alt: string;
  };
}

export interface MaterializedWidget {
  id: string;
  serviceId: string;
  manifestId: string;
  section: "overview" | "home" | "new-items" | "services";
  preserved: boolean;
}

/**
 * Code-owned Overview V2 layout vocabulary. These types intentionally do not
 * contain persistence, data-binding, endpoint, or action configuration.
 */
export type OverviewWidgetType =
  | "home.coffee-machine"
  | "home.climate"
  | "home.kettle"
  | "home.light-strip"
  | "home.bedroom-light-strip"
  | "home.station-mini-2"
  | "home.television"
  | "system.rog-g703-operational"
  | "planning.summary"
  | "system.health-summary"
  | "weather.alert"
  | "planning.calendar-agenda"
  | "planning.task-list";

export type OverviewWidgetSizeVariant = "compact" | "standard" | "large" | "detail";

export interface OverviewWidgetSize {
  w: number;
  h: number;
}

export interface OverviewWidgetPlacement {
  x: number;
  y: number;
  w: number;
  h: number;
}

export type OverviewWidgetVisibility = "visible" | "hidden";
export type OverviewConfigValue = boolean | number | string;

export interface OverviewUnplacedWidget {
  instanceId: string;
  widgetType: string;
  reason: string;
}

/**
 * A deliberately bounded, in-memory layout item. `widgetType` and
 * `sizeVariant` remain strings at this boundary so malformed/unknown input
 * can be classified safely before it reaches trusted renderers.
 */
export interface OverviewLayoutItem {
  instanceId: string;
  widgetType: string;
  sizeVariant: string;
  placement: OverviewWidgetPlacement;
  visibility?: OverviewWidgetVisibility;
  config?: Record<string, OverviewConfigValue>;
}

export interface OverviewLayoutDocument {
  schemaVersion: "overview.layout.v2";
  profileId: "samsung-control";
  presetId: "overview.default";
  presetVersion: 7;
  revision: number;
  viewportClass: "landscape-12";
  updatedAt: string;
  items: OverviewLayoutItem[];
  warnings?: string[];
  unplaced?: OverviewUnplacedWidget[];
  writesEnabled?: boolean;
}
