import {
  appendFileSync,
  existsSync,
  mkdirSync,
  readFileSync,
  readdirSync,
  renameSync,
  rmSync,
  statSync,
  writeFileSync
} from "node:fs";
import { spawn, spawnSync } from "node:child_process";
import { isIP } from "node:net";
import { join, resolve } from "node:path";
import { resolveRevisionScopedVenvRoot, resolveVenvPython } from "./runtime-venv.mjs";
import { pathToFileURL } from "node:url";

export function parseEnvText(text) {
  const result = {};
  for (const rawLine of text.replace(/^\uFEFF/, "").split(/\r?\n/)) {
    let line = rawLine.trim();
    if (!line || line.startsWith("#")) continue;
    if (line.startsWith("export ")) line = line.slice(7).trim();
    const separator = line.indexOf("=");
    if (separator < 1) throw new Error(`Invalid runtime.env line: ${rawLine}`);
    const key = line.slice(0, separator).trim();
    if (!/^[A-Z_][A-Z0-9_]*$/.test(key)) {
      throw new Error(`Invalid runtime.env key: ${key}`);
    }
    let value = line.slice(separator + 1).trim();
    if (
      value.length >= 2 &&
      ((value.startsWith('"') && value.endsWith('"')) ||
        (value.startsWith("'") && value.endsWith("'")))
    ) {
      value = value.slice(1, -1);
    }
    result[key] = value;
  }
  return result;
}

export class RestartBudget {
  constructor({ maximum = 5, windowMs = 10 * 60_000 } = {}) {
    this.maximum = maximum;
    this.windowMs = windowMs;
    this.events = [];
  }

  prune(now = Date.now()) {
    const cutoff = now - this.windowMs;
    this.events = this.events.filter((timestamp) => timestamp >= cutoff);
  }

  record(now = Date.now()) {
    this.prune(now);
    if (this.events.length >= this.maximum) return false;
    this.events.push(now);
    return true;
  }

  count(now = Date.now()) {
    this.prune(now);
    return this.events.length;
  }
}

export function planRestart(budget, { allowBeyondBudget = false, now = Date.now() } = {}) {
  const recorded = budget.record(now);
  const count = budget.count(now);
  return {
    accepted: recorded || allowBeyondBudget,
    recorded,
    delayMs: Math.min(1_000 * 2 ** Math.max(0, count - 1), 15_000)
  };
}

export const CAPABILITY_APPLY_MAX_RECOVERY_FAILURES = 3;

export function createCapabilityApplyLifecycle({ onSuccess, onRestart, onRollback }) {
  let activeApply = null;
  let appliedRevision = null;

  function clear() {
    appliedRevision = null;
    activeApply = null;
  }

  return {
    get activeApply() {
      return activeApply;
    },
    get appliedRevision() {
      return appliedRevision;
    },
    activate({ revision, backup }) {
      activeApply = { revision, backup, recoveryFailures: 0 };
      appliedRevision = revision;
      onRestart("capabilities applied", { allowBeyondBudget: true });
    },
    acceptHealth() {
      if (appliedRevision === null) return false;
      const revision = appliedRevision;
      onSuccess(revision);
      clear();
      return true;
    },
    handleAgentExit() {
      if (!activeApply) {
        onRestart("agent process exited unexpectedly");
        return "normal_restart";
      }

      activeApply.recoveryFailures += 1;
      if (activeApply.recoveryFailures >= CAPABILITY_APPLY_MAX_RECOVERY_FAILURES) {
        const pendingApply = activeApply;
        clear();
        onRollback("new_runtime_exited", pendingApply);
        return "rollback";
      }

      onRestart("agent process exited during capability apply", { allowBeyondBudget: true });
      return "recovery_restart";
    },
    handleHealthFailure() {
      if (!activeApply) {
        onRestart("three consecutive health failures");
        return "normal_restart";
      }

      const pendingApply = activeApply;
      clear();
      onRollback("new_runtime_health_failed", pendingApply);
      return "rollback";
    }
  };
}

export function shouldCreateManualStop(command) {
  return command?.action === "shutdown" && command.manual !== false;
}

// A diagnostic reader on Windows can briefly deny FILE_SHARE_DELETE. The
// previous heartbeat stays valid until the next health tick. Never unlink
// the last good state, shut down the agent, or defer a command on this path.
export function publishRuntimeHeartbeat(path, payload, replace = renameSync) {
  const temporary = `${path}.${process.pid}.tmp`;
  try {
    writeFileSync(temporary, `${JSON.stringify(payload, null, 2)}\n`, "utf8");
    replace(temporary, path);
    return true;
  } catch (error) {
    try { rmSync(temporary, { force: true }); } catch { /* Reused on next tick. */ }
    if (["EPERM", "EACCES", "EBUSY", "EEXIST"].includes(error?.code)) return false;
    throw error;
  }
}

function atomicWriteJson(path, payload) {
  const temporary = `${path}.${process.pid}.tmp`;
  writeFileSync(temporary, `${JSON.stringify(payload, null, 2)}\n`, "utf8");
  try {
    renameSync(temporary, path);
  } catch (error) {
    if (error?.code !== "EEXIST" && error?.code !== "EPERM") throw error;
    rmSync(path, { force: true });
    renameSync(temporary, path);
  }
}

function pruneLogs(logDir, retentionDays = 14) {
  const cutoff = Date.now() - retentionDays * 24 * 60 * 60_000;
  for (const name of readdirSync(logDir)) {
    if (!name.startsWith("runtime-") || !name.endsWith(".log")) continue;
    const path = join(logDir, name);
    try {
      if (statSync(path).mtimeMs < cutoff) rmSync(path, { force: true });
    } catch {
      // A log being rotated or removed concurrently is harmless.
    }
  }
}

function createLogger(logDir) {
  mkdirSync(logDir, { recursive: true });
  pruneLogs(logDir);
  return (level, message) => {
    const now = new Date();
    const day = now.toISOString().slice(0, 10);
    const line = `${now.toISOString()} [${level}] ${String(message).replace(/\r?\n/g, "\\n")}\n`;
    appendFileSync(join(logDir, `runtime-${day}.log`), line, "utf8");
  };
}

function attachStream(stream, prefix, log) {
  let buffer = "";
  stream.setEncoding("utf8");
  stream.on("data", (chunk) => {
    buffer += chunk;
    const lines = buffer.split(/\r?\n/);
    buffer = lines.pop() ?? "";
    for (const line of lines) {
      if (line) log("INFO", `${prefix} ${line}`);
    }
  });
  stream.on("end", () => {
    if (buffer) log("INFO", `${prefix} ${buffer}`);
  });
}

export function readProductionBuildIdentity(path) {
  const payload = JSON.parse(readFileSync(path, "utf8"));
  if (
    !payload
    || typeof payload !== "object"
    || Array.isArray(payload)
    || Object.keys(payload).sort().join(",") !== "buildId,profile,revision,schemaVersion"
    || payload.schemaVersion !== "dashboard-build.v1"
    || typeof payload.revision !== "string"
    || !/^[a-f0-9]{40}$/.test(payload.revision)
    || payload.profile !== "accepted-v2"
    || payload.buildId !== `${payload.revision}:accepted-v2`
  ) {
    throw new Error("Production dashboard build identity is invalid");
  }
  return {
    schemaVersion: payload.schemaVersion,
    revision: payload.revision,
    profile: payload.profile,
    buildId: payload.buildId
  };
}

function currentRevision(root) {
  const result = spawnSync("git", ["rev-parse", "HEAD"], {
    cwd: root,
    encoding: "utf8",
    windowsHide: true
  });
  return result.status === 0 ? result.stdout.trim() : "unknown";
}

export function buildAgentEnvironment({
  baseEnv = {},
  fileEnv = {},
  mode,
  commandPath,
  dashboardDist,
  stateCachePath,
  calendarDisplayColorPath,
  aiSettingsPath,
  capabilityOverridesPath,
  capabilityApplyStatePath,
  buildRevision = "unknown"
}) {
  return {
    ...baseEnv,
    ...fileEnv,
    PANEL_AGENT_MODE: mode,
    PANEL_AGENT_BUILD_REVISION: buildRevision,
    PANEL_KIOSK_CONTROLS_ENABLED: "true",
    PANEL_RUNTIME_COMMAND_PATH: commandPath,
    PANEL_DASHBOARD_DIST: dashboardDist,
    PANEL_STATE_CACHE_PATH: stateCachePath,
    PANEL_CALENDAR_DISPLAY_COLOR_PATH: calendarDisplayColorPath,
    PANEL_AI_SETTINGS_PATH: aiSettingsPath,
    PANEL_CAPABILITY_OVERRIDES_PATH: capabilityOverridesPath,
    PANEL_CAPABILITY_APPLY_STATE_PATH: capabilityApplyStatePath,
    PANEL_CAPABILITY_APPLY_ENABLED: "true"
  };
}

function unreachableCoffeeUploadOriginHost(hostname) {
  const normalized = hostname.toLowerCase();
  if (["localhost", "localhost.localdomain"].includes(normalized)) return true;
  if (isIP(normalized) === 4) return normalized.startsWith("127.") || normalized === "0.0.0.0";
  if (isIP(normalized) === 6) return normalized === "::1" || normalized === "::" || normalized.startsWith("::ffff:127.");
  return false;
}

function validCoffeeUploadHostname(hostname) {
  if (isIP(hostname)) return true;
  return /^[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*\.?$/.test(hostname);
}

export function coffeeUploadIngressLaunchConfig(env = process.env) {
  const rawOrigin = String(env.PANEL_COFFEE_DIARY_UPLOAD_ORIGIN || "");
  const rawBindHost = String(env.PANEL_COFFEE_DIARY_UPLOAD_INGRESS_BIND_HOST || "");
  const rawPortText = String(env.PANEL_COFFEE_DIARY_UPLOAD_INGRESS_PORT || "");
  const origin = rawOrigin.trim();
  const bindHost = rawBindHost.trim();
  const portText = rawPortText.trim();
  if (!bindHost && !portText) return null;
  if (
    !origin
    || !bindHost
    || !portText
    || rawOrigin !== origin
    || rawBindHost !== bindHost
    || rawPortText !== portText
  ) return { error: "incomplete_configuration" };

  let parsed;
  try {
    parsed = new URL(origin);
  } catch {
    return { error: "invalid_origin" };
  }
  const hostname = parsed.hostname.replace(/^\[/, "").replace(/\]$/, "").toLowerCase();
  const port = Number(portText);
  if (
    !["http:", "https:"].includes(parsed.protocol)
    || parsed.username
    || parsed.password
    || !["", "/"].includes(parsed.pathname)
    || parsed.search
    || parsed.hash
    || !hostname
    || unreachableCoffeeUploadOriginHost(hostname)
    || !validCoffeeUploadHostname(hostname)
    || !Number.isInteger(port)
    || port < 1024
    || port > 65535
    || port === 8787
    || parsed.protocol !== "http:"
    || Number(parsed.port || 80) !== port
    || /[\s\x00-\x1f]/.test(bindHost)
    || bindHost === "127.0.0.1"
    || bindHost === "::1"
    || bindHost.toLowerCase() === "localhost"
    || (isIP(bindHost) && unreachableCoffeeUploadOriginHost(bindHost) && !["0.0.0.0", "::"].includes(bindHost))
    || (bindHost !== "0.0.0.0" && bindHost !== "::" && !validCoffeeUploadHostname(bindHost) && !isIP(bindHost))
  ) {
    return { error: "invalid_configuration" };
  }
  return { bindHost, port };
}

export function isSafeCapabilityApplyCommand(command) {
  return Boolean(
    command
    && command.schemaVersion === 1
    && command.action === "apply_capabilities"
    && Number.isInteger(command.expectedRevision)
    && command.expectedRevision >= 0
    && typeof command.requestId === "string"
    && /^[a-f0-9]{24}$/.test(command.requestId)
  );
}

export function isSafePanelUpdateCommand(command) {
  if (!command || typeof command !== "object") return false;
  const keys = Object.keys(command).sort();
  const allowed = [
    "action",
    "expectedCurrentHead",
    "expectedTargetHead",
    "requestId",
    "requestedAt",
    "schemaVersion",
    "repair"
  ].sort();
  const withoutRepair = allowed.filter((key) => key !== "repair");
  const hasRepairField = keys.length === allowed.length && keys.every((key, index) => key === allowed[index]);
  const hasNormalFields = keys.length === withoutRepair.length && keys.every((key, index) => key === withoutRepair[index]);
  if (!hasRepairField && !hasNormalFields) return false;
  return Boolean(
    command.schemaVersion === 1
    && command.action === "update_panel"
    && typeof command.expectedCurrentHead === "string"
    && /^[a-f0-9]{40}$/.test(command.expectedCurrentHead)
    && typeof command.expectedTargetHead === "string"
    && /^[a-f0-9]{40}$/.test(command.expectedTargetHead)
    && (command.expectedCurrentHead !== command.expectedTargetHead || command.repair === true)
    && typeof command.requestId === "string"
    && /^[a-f0-9]{24}$/.test(command.requestId)
    && typeof command.requestedAt === "string"
    && Number.isFinite(Date.parse(command.requestedAt))
    && (!hasRepairField || command.repair === true)
  );
}

export function spawnWindowsUpdaterLauncher({ root, command }) {
  if (!isSafePanelUpdateCommand(command)) throw new Error("invalid_update_command");
  const launcherPath = resolve(root, "scripts", "windows", "launch-update-production.ps1");
  return spawn(
    "powershell.exe",
    [
      "-NoProfile",
      "-NonInteractive",
      "-ExecutionPolicy",
      "Bypass",
      "-File",
      launcherPath,
      "-ExpectedCurrentHead",
      command.expectedCurrentHead,
      "-ExpectedTargetHead",
      command.expectedTargetHead,
      "-RequestId",
      command.requestId
    ],
    {
      cwd: root,
      windowsHide: true,
      stdio: "ignore"
    }
  );
}

export const UPDATE_HANDOFF_MAX_AGE_MS = 2 * 60_000;

export function activePanelUpdateLease(
  payload,
  { nowMs = Date.now(), ownerAlive = () => false } = {}
) {
  if (
    !payload
    || payload.schemaVersion !== 1
    || payload.status !== "updating"
    || typeof payload.requestId !== "string"
    || !/^[a-f0-9]{24}$/.test(payload.requestId)
  ) {
    return null;
  }
  const updatedAt = Date.parse(payload.updatedAt);
  if (!Number.isFinite(updatedAt)) return null;

  if (payload.ownerPid !== undefined && payload.ownerPid !== null) {
    if (!Number.isInteger(payload.ownerPid) || payload.ownerPid <= 0) return null;
    return ownerAlive(payload.ownerPid, payload.requestId) ? payload : null;
  }

  const ageMs = nowMs - updatedAt;
  if (ageMs < 0 || ageMs > UPDATE_HANDOFF_MAX_AGE_MS) return null;
  return payload;
}

export function isExactPanelUpdateLock(payload, command, { ownerless = false } = {}) {
  if (
    !payload
    || payload.schemaVersion !== 1
    || payload.status !== "updating"
    || payload.requestId !== command?.requestId
    || payload.expectedCurrentHead !== command?.expectedCurrentHead
    || payload.expectedTargetHead !== command?.expectedTargetHead
  ) {
    return false;
  }
  return !ownerless || payload.ownerPid === undefined || payload.ownerPid === null;
}

export function canPublishPanelUpdateRuntimeFailure({ command, state, lock, authoritative = false }) {
  if (authoritative) return false;
  const stateMatches = Boolean(
    state
    && state.schemaVersion === 1
    && (state.status === "checking" || state.status === "updating")
    && state.requestId === command?.requestId
    && state.currentHead === command?.expectedCurrentHead
    && state.targetHead === command?.expectedTargetHead
  );
  const lockMatches = isExactPanelUpdateLock(lock, command, { ownerless: true });
  return (stateMatches || lockMatches) && (!state || stateMatches) && (!lock || lockMatches);
}

export function classifyPanelUpdateLockOwnership(lock, command, childPid) {
  if (!isExactPanelUpdateLock(lock, command)) return "mismatch";
  if (lock.ownerPid === undefined || lock.ownerPid === null) return "ownerless";
  if (Number.isInteger(childPid) && childPid > 0 && lock.ownerPid === childPid) return "exited_child";
  return "different_owner";
}

export function canPublishPanelUpdateEarlyExit({ command, state, lock, terminal = false, durable = false, childPid }) {
  if (terminal || durable) return false;
  const stateMatches = Boolean(
    state
    && state.schemaVersion === 1
    && (state.status === "checking" || state.status === "updating")
    && state.requestId === command?.requestId
    && state.currentHead === command?.expectedCurrentHead
    && state.targetHead === command?.expectedTargetHead
  );
  const lockOwnership = classifyPanelUpdateLockOwnership(lock, command, childPid);
  const lockMatches = lockOwnership === "ownerless" || lockOwnership === "exited_child";
  return (stateMatches || lockMatches) && (!state || stateMatches) && (!lock || lockMatches);
}

export const UPDATER_BOOTSTRAP_STAGES = new Set([
  "runtime-spawn-attempted", "runtime-process-created", "script-entered", "helpers-loaded",
  "paths-initialized", "lease-accepted", "lease-claimed", "transcript-starting",
  "transcript-started", "authoritative-state-started"
]);
export const UPDATER_BOOTSTRAP_RESULTS = new Set([
  "recorded", "helper-load-failed", "path-init-failed", "capability-apply-active",
  "lease-accept-failed", "lease-claim-failed", "transcript-start-failed"
]);
export const UPDATER_BODY_PROOF_STAGES = new Set([
  "script-entered",
  "helpers-loaded",
  "paths-initialized",
  "lease-accepted",
  "lease-claimed",
  "transcript-starting",
  "transcript-started",
  "authoritative-state-started"
]);
const PANEL_UPDATE_DURABLE_PHASES = new Set([
  "started", "preparing", "installing", "stopping", "checkout", "handoff",
  "target-authoritative", "validating", "building", "artifact-ready", "restarting",
  "verifying", "rollback"
]);

export function readUpdaterBootstrapEvidence(path, requestId) {
  try {
    const value = JSON.parse(readFileSync(path, "utf8"));
    if (!value || typeof value !== "object" || Array.isArray(value)) return null;
    if (Object.keys(value).sort().join(",") !== "processId,requestId,result,schemaVersion,stage,updatedAt") return null;
    if (value.schemaVersion !== 2 || value.requestId !== requestId) return null;
    if (!UPDATER_BOOTSTRAP_STAGES.has(value.stage) || !UPDATER_BOOTSTRAP_RESULTS.has(value.result)) return null;
    if (typeof value.updatedAt !== "string" || !Number.isFinite(Date.parse(value.updatedAt))) return null;
    const processIdIsAbsentSpawnMarker = value.stage === "runtime-spawn-attempted" && value.processId === null;
    if (!processIdIsAbsentSpawnMarker && (!Number.isInteger(value.processId) || value.processId <= 0)) return null;
    return { stage: value.stage, result: value.result, processId: value.processId };
  } catch {
    return null;
  }
}

export const UPDATER_LAUNCH_ACCEPTANCE_TIMEOUT_MS = 10_000;
export const UPDATER_LAUNCH_POLL_INTERVAL_MS = 100;
export const UPDATER_EARLY_EXIT_MIN_NEGATIVE_OBSERVATIONS = 3;
export const UPDATER_EARLY_EXIT_MIN_NEGATIVE_DURATION_MS = 500;

export function readUpdaterLaunchEvidence(path, requestId) {
  try {
    const value = JSON.parse(readFileSync(path, "utf8"));
    if (!value || typeof value !== "object" || Array.isArray(value)) return null;
    if (Object.keys(value).sort().join(",") !== "processId,requestId,result,schemaVersion,stage,updatedAt") return null;
    if (
      value.schemaVersion !== 1
      || value.requestId !== requestId
      || value.stage !== "runtime-process-created"
      || !["recorded", "child-start-failed"].includes(value.result)
      || typeof value.updatedAt !== "string"
      || !Number.isFinite(Date.parse(value.updatedAt))
    ) return null;
    if (value.result === "recorded" && (!Number.isInteger(value.processId) || value.processId <= 0)) return null;
    if (value.result === "child-start-failed" && value.processId !== null) return null;
    return {
      stage: value.stage,
      result: value.result,
      processId: value.processId
    };
  } catch {
    return null;
  }
}

export function createPanelUpdateLauncherLifecycle({
  command,
  launcher,
  isRuntimeAlive,
  hasAuthoritativeEvidence,
  publishFailure,
  readBootstrapEvidence = () => null,
  readLaunchEvidence = () => null,
  isUpdaterProcessAlive = () => false,
  hasDurableEvidence = () => false,
  acceptanceTimeoutMs = UPDATER_LAUNCH_ACCEPTANCE_TIMEOUT_MS,
  pollIntervalMs = UPDATER_LAUNCH_POLL_INTERVAL_MS,
  earlyExitMinNegativeObservations = UPDATER_EARLY_EXIT_MIN_NEGATIVE_OBSERVATIONS,
  earlyExitMinNegativeDurationMs = UPDATER_EARLY_EXIT_MIN_NEGATIVE_DURATION_MS,
  now = () => Date.now(),
  setTimer = setTimeout,
  clearTimer = clearTimeout,
  log = () => {}
}) {
  let launcherSpawned = false;
  let launcherExited = false;
  let launcherExitCode = null;
  let actualUpdaterAccepted = false;
  let actualUpdaterPid = null;
  let handled = false;
  let timer = null;
  let acceptanceDeadline = null;
  let negativeProbeCount = 0;
  let firstNegativeProbeAt = null;
  let lastProbeClassification = "not_started";

  function clearObservationTimer() {
    if (timer !== null) clearTimer(timer);
    timer = null;
  }

  function scheduleObservation() {
    clearObservationTimer();
    timer = setTimer(() => {
      timer = null;
      observeLaunch();
    }, pollIntervalMs);
    timer?.unref?.();
  }

  function acceptDurableEvidence(reason) {
    if (handled) return;
    actualUpdaterAccepted = true;
    handled = true;
    clearObservationTimer();
    log(
      "INFO",
      `Panel updater accepted durable evidence requestId=${command.requestId} pid=${actualUpdaterPid ?? "unknown"} evidence=${reason}`
    );
  }

  function publishBoundedFailure(result, options = {}) {
    if (handled || !isRuntimeAlive()) return false;
    handled = true;
    clearObservationTimer();
    const published = publishFailure(result, options);
    log(
      published ? "WARN" : "INFO",
      `Panel updater launch failure requestId=${command.requestId} result=${result}`
    );
    if (result === "updater_early_exit") {
      const bootstrap = readBootstrapEvidence(actualUpdaterPid);
      const stage = !bootstrap || bootstrap.stage === "runtime-process-created"
        ? "host_or_parameter_pre_script_exit"
        : bootstrap.stage;
      const bootstrapResult = bootstrap?.result ?? "recorded";
      log(
        "INFO",
        `Panel updater bootstrap requestId=${command.requestId} bootstrapStage=${stage} bootstrapResult=${bootstrapResult}`
      );
    }
    return published;
  }

  function observeLaunch() {
    if (handled) return;
    if (!isRuntimeAlive()) {
      clearObservationTimer();
      return;
    }
    if (hasAuthoritativeEvidence()) {
      acceptDurableEvidence("authoritative-state");
      return;
    }

    const launch = readLaunchEvidence();
    if (launch?.result === "child-start-failed") {
      publishBoundedFailure("updater_spawn_failed");
      return;
    }
    if (launch?.result === "recorded") {
      if (actualUpdaterPid !== null && actualUpdaterPid !== launch.processId) {
        log(
          "WARN",
          `Panel updater ignored changed launch receipt requestId=${command.requestId} receiptPid=${launch.processId}`
        );
      } else {
        actualUpdaterPid = launch.processId;
      }

      const bootstrap = readBootstrapEvidence(actualUpdaterPid);
      if (
        bootstrap
        && bootstrap.processId === actualUpdaterPid
        && UPDATER_BODY_PROOF_STAGES.has(bootstrap.stage)
      ) {
        acceptDurableEvidence(`body:${bootstrap.stage}`);
        return;
      }
      if (hasDurableEvidence(actualUpdaterPid)) {
        acceptDurableEvidence("lease-state-or-transaction");
        return;
      }

      let probe = { classification: "absent" };
      try {
        const observed = isUpdaterProcessAlive(actualUpdaterPid, command.requestId);
        probe = typeof observed === "boolean"
          ? { classification: observed ? "alive" : "absent" }
          : observed && typeof observed === "object" && typeof observed.classification === "string"
            ? observed
            : { classification: "probe_invalid" };
      } catch (error) {
        probe = { classification: "probe_invocation_failed" };
      }
      lastProbeClassification = probe.classification;
      if (probe.classification === "alive") {
        negativeProbeCount = 0;
        firstNegativeProbeAt = null;
      } else if (probe.classification === "absent") {
        negativeProbeCount += 1;
        firstNegativeProbeAt = firstNegativeProbeAt ?? now();
        const negativeDurationMs = now() - firstNegativeProbeAt;
        log(
          "INFO",
          `Panel updater process recognition requestId=${command.requestId} pid=${actualUpdaterPid} classification=absent negativeCount=${negativeProbeCount} negativeDurationMs=${negativeDurationMs}`
        );
        if (
          negativeProbeCount >= earlyExitMinNegativeObservations
          && negativeDurationMs >= earlyExitMinNegativeDurationMs
        ) {
          publishBoundedFailure("updater_early_exit", { childPid: actualUpdaterPid });
          return;
        }
      } else {
        negativeProbeCount = 0;
        firstNegativeProbeAt = null;
        log(
          "INFO",
          `Panel updater process recognition requestId=${command.requestId} pid=${actualUpdaterPid} classification=${probe.classification}`
        );
      }
    }

    if (actualUpdaterAccepted) return;

    if (acceptanceDeadline === null) acceptanceDeadline = now() + acceptanceTimeoutMs;
    if (now() >= acceptanceDeadline) {
      const spawnFailed = launcherExited && launcherExitCode !== 0 && !launch;
      log(
        "WARN",
        `Panel updater acceptance timeout requestId=${command.requestId} receipt=${launch?.result ?? "missing"} lastProbe=${lastProbeClassification}`
      );
      publishBoundedFailure(spawnFailed ? "updater_spawn_failed" : "updater_stale", { childPid: actualUpdaterPid });
      return;
    }
    scheduleObservation();
  }

  launcher.once("spawn", () => {
    if (handled) return;
    launcherSpawned = true;
    acceptanceDeadline = now() + acceptanceTimeoutMs;
    launcher.unref?.();
    // This PID belongs only to the short-lived bootstrap.  The actual updater
    // process is accepted later from its private launch receipt and durable proof.
    log("INFO", `Panel updater launcher created requestId=${command.requestId} pid=${launcher.pid ?? "unknown"}`);
    observeLaunch();
  });

  launcher.once("error", () => {
    if (launcherSpawned || handled) {
      log("ERROR", `Panel updater launcher error requestId=${command.requestId} classification=launcher_error`);
      observeLaunch();
      return;
    }
    publishBoundedFailure("updater_spawn_failed");
  });

  launcher.once("exit", (code, signal) => {
    if (handled) return;
    if (!launcherSpawned) {
      publishBoundedFailure("updater_spawn_failed");
      return;
    }
    launcherExited = true;
    launcherExitCode = code;
    log(
      "INFO",
      `Panel updater launcher exited requestId=${command.requestId} code=${code ?? "null"} signal=${signal ?? "null"}`
    );
    observeLaunch();
  });
}

export function capabilityStoreRevision(path) {
  try {
    const payload = JSON.parse(readFileSync(path, "utf8"));
    return payload?.schemaVersion === "capability-overrides.v1" && Number.isInteger(payload.revision)
      ? payload.revision
      : null;
  } catch {
    return null;
  }
}

export function activateStagedDashboard({ active, staging, backup }) {
  if (!existsSync(join(staging, "index.html"))) throw new Error("staged_dashboard_missing_index");
  if (existsSync(backup)) rmSync(backup, { recursive: true, force: true });
  let activeMoved = false;
  try {
    if (existsSync(active)) {
      renameSync(active, backup);
      activeMoved = true;
    }
    renameSync(staging, active);
  } catch (error) {
    if (activeMoved && !existsSync(active) && existsSync(backup)) renameSync(backup, active);
    throw error;
  }
}

export function restoreDashboardBackup({ active, backup }) {
  if (!existsSync(backup)) throw new Error("dashboard_backup_missing");
  rmSync(active, { recursive: true, force: true });
  renameSync(backup, active);
}

function stopProcessTree(child, log, label = "agent") {
  if (!child?.pid || child.killed) return;
  if (process.platform === "win32") {
    const result = spawnSync(
      "taskkill.exe",
      ["/PID", String(child.pid), "/T", "/F"],
      { encoding: "utf8", windowsHide: true }
    );
    if (result.status !== 0) {
      log("WARN", `taskkill for ${label} ${child.pid} returned ${result.status}`);
    }
  } else {
    child.kill("SIGTERM");
  }
}

function closeKioskWindow(edgeProfileDir, log) {
  if (process.platform !== "win32") return;
  const escaped = edgeProfileDir.replace(/'/g, "''");
  const script = [
    `$profile = '${escaped}'`,
    "Get-CimInstance Win32_Process -Filter \"Name='msedge.exe'\"",
    "| Where-Object { $_.CommandLine -like ('*' + $profile + '*') }",
    "| ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
  ].join(" ");
  const result = spawnSync(
    "powershell.exe",
    ["-NoProfile", "-NonInteractive", "-Command", script],
    { encoding: "utf8", windowsHide: true }
  );
  if (result.status !== 0) log("WARN", "Unable to close the panel-owned Edge profile");
}

function probeUpdaterOwnerProcess(ownerPid, requestId) {
  if (process.platform !== "win32" || !Number.isInteger(ownerPid) || ownerPid <= 0) {
    return { classification: "probe_unavailable" };
  }
  if (typeof requestId !== "string" || !/^[a-f0-9]{24}$/.test(requestId)) {
    return { classification: "request_invalid" };
  }
  const script = [
    "try { $process = Get-CimInstance Win32_Process -Filter \"ProcessId = " + ownerPid + "\" -ErrorAction Stop } catch { exit 30 }",
    "if ($null -eq $process) { exit 20 }",
    "if ($process.Name -notin @('powershell.exe','pwsh.exe')) { exit 21 }",
    "if ([string]::IsNullOrWhiteSpace($process.CommandLine)) { exit 22 }",
    "if ($process.CommandLine -notlike '*update-production.ps1*') { exit 23 }",
    "if ($process.CommandLine -notlike '*-RequestId*') { exit 24 }",
    `if ($process.CommandLine -notlike '*${requestId}*') { exit 25 }`,
    "exit 0"
  ].join(" ");
  const result = spawnSync(
    "powershell.exe",
    ["-NoProfile", "-NonInteractive", "-Command", script],
    { encoding: "utf8", windowsHide: true }
  );
  const classification = new Map([
    [0, "alive"],
    [20, "absent"],
    [21, "wrong_executable"],
    [22, "command_line_unavailable"],
    [23, "wrong_script"],
    [24, "request_argument_unavailable"],
    [25, "request_mismatch"],
    [30, "cim_invocation_failed"]
  ]).get(result.status);
  return { classification: classification ?? "probe_invocation_failed" };
}

function updaterOwnerProcessAlive(ownerPid, requestId) {
  return probeUpdaterOwnerProcess(ownerPid, requestId).classification === "alive";
}

async function probeHealth(url, timeoutMs = 3_000) {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const response = await fetch(url, {
      cache: "no-store",
      signal: controller.signal
    });
    return response.ok;
  } catch {
    return false;
  } finally {
    clearTimeout(timeout);
  }
}

export async function runProductionRuntime() {
  const root = resolve(import.meta.dirname, "..");
  const isWindows = process.platform === "win32";
  const runtimeDir = process.env.LOCALAPPDATA
    ? resolve(process.env.LOCALAPPDATA, "ArtemControlCenter")
    : resolve(root, ".runtime", "production");
  const logDir = join(runtimeDir, "logs");
  const configPath = join(runtimeDir, "runtime.env");
  const commandPath = join(runtimeDir, "runtime-command.json");
  const statePath = join(runtimeDir, "runtime-state.json");
  const manualStopPath = join(runtimeDir, "manual-stop.json");
  const edgeProfileDir = join(runtimeDir, "edge-profile");
  const dashboardDist = resolve(root, "apps", "dashboard", "dist");
  const dashboardBuildMetadata = join(dashboardDist, "dashboard-build.json");
  const capabilityOverridesPath = join(runtimeDir, "capability-overrides.json");
  const capabilityApplyStatePath = join(runtimeDir, "capability-apply-state.json");
  const updateLockPath = join(runtimeDir, "update-lock.json");
  const updateStatePath = join(runtimeDir, "update-state.json");
  const updateTransactionPath = join(runtimeDir, "update-transaction.json");
  const updateBootstrapPath = join(runtimeDir, "update-bootstrap.json");
  const updateLaunchPath = join(runtimeDir, "update-launch.json");
  const updaterLauncherPath = resolve(root, "scripts", "windows", "launch-update-production.ps1");
  const revision = currentRevision(root);
  if (!/^[a-f0-9]{40}$/.test(revision)) {
    throw new Error("Unable to resolve the production checkout revision");
  }
  const venvPython = resolveVenvPython(resolveRevisionScopedVenvRoot(runtimeDir, revision), process.platform);
  const log = createLogger(logDir);

  mkdirSync(runtimeDir, { recursive: true });
  mkdirSync(edgeProfileDir, { recursive: true });

  if (existsSync(manualStopPath)) {
    log("INFO", "Manual-stop marker present; production runtime will not start");
    return 0;
  }
  if (!existsSync(venvPython)) throw new Error("Python environment missing; run npm run setup");
  if (!existsSync(join(dashboardDist, "index.html"))) {
    throw new Error("Production dashboard build missing; run npm run build:production");
  }
  const dashboardBuild = readProductionBuildIdentity(dashboardBuildMetadata);

  const fileEnv = existsSync(configPath)
    ? parseEnvText(readFileSync(configPath, "utf8"))
    : {};
  // Keep this fallback for intentionally configuration-free fixture/dev paths.
  // The Windows production updater separately requires an explicit persisted
  // runtime.env mode before it may stop an installed runtime for an update.
  const mode = fileEnv.PANEL_AGENT_MODE || process.env.PANEL_AGENT_MODE || "fixtures";
  if (!new Set(["fixtures", "read_only", "integration_test", "production"]).has(mode)) {
    throw new Error(`Unsupported PANEL_AGENT_MODE in runtime.env: ${mode}`);
  }

  const agentEnv = buildAgentEnvironment({
    baseEnv: process.env,
    fileEnv,
    mode,
    buildRevision: revision,
    commandPath,
    dashboardDist,
    stateCachePath: fileEnv.PANEL_STATE_CACHE_PATH || join(runtimeDir, "panel-state-cache.json"),
    calendarDisplayColorPath: fileEnv.PANEL_CALENDAR_DISPLAY_COLOR_PATH || join(runtimeDir, "calendar-display-colors.json"),
    aiSettingsPath: fileEnv.PANEL_AI_SETTINGS_PATH || join(runtimeDir, "ai-provider-settings.json"),
    capabilityOverridesPath,
    capabilityApplyStatePath
  });
  const coffeeUploadIngress = coffeeUploadIngressLaunchConfig(agentEnv);

  process.title = "artem-control-center-runtime";
  rmSync(commandPath, { force: true });

  const restartBudget = new RestartBudget();
  const expectedExitPids = new Set();
  let agent = null;
  let restartPending = false;
  let shuttingDown = false;
  let healthFailures = 0;
  let healthCheckRunning = false;
  let commandTimer = null;
  let healthTimer = null;
  let restartTimer = null;
  let coffeeUploadIngressProcess = null;
  let coffeeUploadIngressRestartTimer = null;
  let coffeeUploadIngressRestartAttempts = 0;
  let applyingCapabilities = false;

  function writeCapabilityApplyState(status, extra = {}) {
    atomicWriteJson(capabilityApplyStatePath, {
      schemaVersion: 1,
      status,
      updatedAt: new Date().toISOString(),
      ...extra
    });
  }

  function writeUpdateState(status, result, fields = {}) {
    atomicWriteJson(updateStatePath, {
      schemaVersion: 1,
      status,
      updatedAt: new Date().toISOString(),
      ...(result ? { result } : {}),
      ...fields
    });
  }

  function readRuntimeJson(path) {
    try {
      const payload = JSON.parse(readFileSync(path, "utf8"));
      return payload && typeof payload === "object" && !Array.isArray(payload) ? payload : null;
    } catch {
      return null;
    }
  }

  function isExactPanelUpdateState(payload, command, statuses) {
    return Boolean(
      payload
      && payload.schemaVersion === 1
      && statuses.includes(payload.status)
      && payload.requestId === command.requestId
      && payload.currentHead === command.expectedCurrentHead
      && payload.targetHead === command.expectedTargetHead
    );
  }

  function hasTerminalPanelUpdateEvidence(command) {
    const state = readRuntimeJson(updateStatePath);
    if (isExactPanelUpdateState(state, command, ["success", "failed"])) return true;
  }

  function isExactPanelUpdateTransaction(payload, command) {
    return Boolean(
      payload
      && payload.schemaVersion === 1
      && payload.status === "incomplete"
      && PANEL_UPDATE_DURABLE_PHASES.has(payload.phase)
      && payload.requestId === command.requestId
      && payload.previousHead === command.expectedCurrentHead
      && payload.targetHead === command.expectedTargetHead
    );
  }

  function hasDurablePanelUpdateEvidence(command, childPid) {
    if (hasTerminalPanelUpdateEvidence(command)) return true;
    const bootstrap = readUpdaterBootstrapEvidence(updateBootstrapPath, command.requestId);
    if (bootstrap?.processId === childPid && UPDATER_BODY_PROOF_STAGES.has(bootstrap.stage)) return true;

    const lock = readRuntimeJson(updateLockPath);
    if (isExactPanelUpdateLock(lock, command) && lock.ownerPid === childPid) return true;

    const state = readRuntimeJson(updateStatePath);
    if (
      isExactPanelUpdateState(state, command, ["checking", "updating"])
      && PANEL_UPDATE_DURABLE_PHASES.has(state.phase)
    ) return true;

    return isExactPanelUpdateTransaction(readRuntimeJson(updateTransactionPath), command);
  }

  function releaseExactOwnerlessPanelUpdateLock(command) {
    const lock = readRuntimeJson(updateLockPath);
    if (!isExactPanelUpdateLock(lock, command, { ownerless: true })) return false;
    // Re-read immediately before removal so a competing request or updater
    // ownership claim is never intentionally removed by this runtime path.
    const confirmed = readRuntimeJson(updateLockPath);
    if (!isExactPanelUpdateLock(confirmed, command, { ownerless: true })) return false;
    rmSync(updateLockPath, { force: true });
    return true;
  }

  function publishPanelUpdateRuntimeFailure(command, result, { childPid } = {}) {
    const state = readRuntimeJson(updateStatePath);
    const lock = readRuntimeJson(updateLockPath);
    const terminal = hasTerminalPanelUpdateEvidence(command);
    const durable = result === "updater_early_exit" && hasDurablePanelUpdateEvidence(command, childPid);
    const allowed = result === "updater_early_exit"
      ? canPublishPanelUpdateEarlyExit({ command, state, lock, terminal, durable, childPid })
      : canPublishPanelUpdateRuntimeFailure({ command, state, lock, authoritative: terminal });
    if (!allowed) return false;
    writeUpdateState("failed", result, {
      requestId: command.requestId,
      currentHead: command.expectedCurrentHead,
      targetHead: command.expectedTargetHead
    });
    releaseExactOwnerlessPanelUpdateLock(command);
    return true;
  }

  function activeUpdateLock() {
    try {
      const payload = JSON.parse(readFileSync(updateLockPath, "utf8"));
      return activePanelUpdateLease(payload, { ownerAlive: updaterOwnerProcessAlive });
    } catch {
      return null;
    }
  }

  function rejectUpdateHandoff(command, reason) {
    log("WARN", `Rejected panel update handoff: ${reason}`);
    writeUpdateState("failed", reason);
    const lock = activeUpdateLock();
    if (lock?.requestId === command?.requestId) rmSync(updateLockPath, { force: true });
  }

  function writeState(status, extra = {}) {
    const state = {
      schemaVersion: 1,
      status,
      supervisorPid: status === "stopped" ? null : process.pid,
      agentPid: agent?.pid ?? null,
      mode,
      revision,
      buildProfile: dashboardBuild.profile,
      observedAt: new Date().toISOString(),
      restartCountInWindow: restartBudget.count(),
      ...extra
    };
    if (status === "running") {
      if (!publishRuntimeHeartbeat(statePath, state)) {
        log("WARN", "Runtime heartbeat file busy; retaining previous observation until next health check");
      }
      return;
    }
    atomicWriteJson(statePath, state);
  }

  function spawnAgent() {
    if (shuttingDown) return;
    const child = spawn(
      venvPython,
      [
        "-m",
        "uvicorn",
        "panel_agent.production:app",
        "--app-dir",
        "apps/panel-agent/src",
        "--host",
        "127.0.0.1",
        "--port",
        "8787"
      ],
      {
        cwd: root,
        env: agentEnv,
        windowsHide: true,
        stdio: ["ignore", "pipe", "pipe"]
      }
    );
    agent = child;
    healthFailures = 0;
    attachStream(child.stdout, "[agent]", log);
    attachStream(child.stderr, "[agent:error]", log);
    log("INFO", `Panel Agent started with pid=${child.pid}, mode=${mode}, revision=${revision}`);
    writeState("starting");

    child.once("exit", (code, signal) => {
      if (agent === child) agent = null;
      const expected = expectedExitPids.delete(child.pid);
      log(
        expected ? "INFO" : "ERROR",
        `Panel Agent exited pid=${child.pid} code=${code ?? "null"} signal=${signal ?? "none"}`
      );
      if (!shuttingDown && !expected) {
        capabilityApplyLifecycle.handleAgentExit();
      }
    });
  }

  function spawnCoffeeUploadIngress() {
    if (shuttingDown || coffeeUploadIngressProcess || !coffeeUploadIngress || coffeeUploadIngress.error) return;
    const child = spawn(
      venvPython,
      [
        "-m",
        "uvicorn",
        "panel_agent.coffee_upload_ingress:configured_app",
        "--factory",
        "--app-dir",
        "apps/panel-agent/src",
        "--host",
        coffeeUploadIngress.bindHost,
        "--port",
        String(coffeeUploadIngress.port),
        "--no-access-log",
        "--log-level",
        "warning"
      ],
      {
        cwd: root,
        env: agentEnv,
        windowsHide: true,
        stdio: ["ignore", "pipe", "pipe"]
      }
    );
    coffeeUploadIngressProcess = child;
    attachStream(child.stdout, "[coffee-upload-ingress]", log);
    attachStream(child.stderr, "[coffee-upload-ingress:error]", log);
    log("INFO", `Coffee upload ingress started with pid=${child.pid}`);
    child.once("error", (error) => {
      log("ERROR", `Coffee upload ingress process error: ${error?.message || error}`);
    });
    child.once("exit", (code, signal) => {
      if (coffeeUploadIngressProcess === child) coffeeUploadIngressProcess = null;
      const expected = expectedExitPids.delete(child.pid);
      log(
        expected ? "INFO" : "ERROR",
        `Coffee upload ingress exited pid=${child.pid} code=${code ?? "null"} signal=${signal ?? "none"}`
      );
      if (!shuttingDown && !expected && coffeeUploadIngressRestartAttempts < 3) {
        coffeeUploadIngressRestartAttempts += 1;
        const delay = Math.min(5_000, 1_000 * coffeeUploadIngressRestartAttempts);
        coffeeUploadIngressRestartTimer = setTimeout(() => {
          coffeeUploadIngressRestartTimer = null;
          spawnCoffeeUploadIngress();
        }, delay);
      }
    });
  }

  function requestRestart(reason, { allowBeyondBudget = false } = {}) {
    if (shuttingDown || restartPending) return;
    const restartPlan = planRestart(restartBudget, { allowBeyondBudget });
    if (!restartPlan.accepted) {
      log("ERROR", `Restart budget exhausted after: ${reason}`);
      writeState("failed", { lastError: "restart_budget_exhausted" });
      void shutdown(1);
      return;
    }
    restartPending = true;
    log("WARN", `Restarting Panel Agent: ${reason}`);
    const previous = agent;
    if (previous?.pid) expectedExitPids.add(previous.pid);
    stopProcessTree(previous, log);
    agent = null;
    const delay = restartPlan.delayMs;
    restartTimer = setTimeout(() => {
      restartPending = false;
      spawnAgent();
    }, delay);
  }

  function rollbackCapabilityApply(reason, pendingApply) {
    if (!pendingApply) return;
    log("ERROR", `Capability apply health acceptance failed: ${reason}`);
    if (agent?.pid) expectedExitPids.add(agent.pid);
    stopProcessTree(agent, log);
    agent = null;
    try {
      restoreDashboardBackup({ active: dashboardDist, backup: pendingApply.backup });
    } catch (error) {
      log("ERROR", `Capability dashboard rollback failed: ${error?.message || error}`);
      writeCapabilityApplyState("failed", { revision: pendingApply.revision, code: "rollback_failed" });
      return;
    }
    writeCapabilityApplyState("failed", { revision: pendingApply.revision, code: "new_runtime_unhealthy" });
    requestRestart("capability rollback to known-good dashboard", { allowBeyondBudget: true });
  }

  const capabilityApplyLifecycle = createCapabilityApplyLifecycle({
    onSuccess: (revision) => writeCapabilityApplyState("success", { revision }),
    onRestart: (reason, options) => requestRestart(reason, options),
    onRollback: (reason, pendingApply) => rollbackCapabilityApply(reason, pendingApply)
  });

  async function shutdown(exitCode) {
    if (shuttingDown) return;
    shuttingDown = true;
    if (commandTimer) clearInterval(commandTimer);
    if (healthTimer) clearInterval(healthTimer);
    if (restartTimer) clearTimeout(restartTimer);
    if (coffeeUploadIngressRestartTimer) clearTimeout(coffeeUploadIngressRestartTimer);
    rmSync(commandPath, { force: true });
    closeKioskWindow(edgeProfileDir, log);
    if (coffeeUploadIngressProcess?.pid) expectedExitPids.add(coffeeUploadIngressProcess.pid);
    stopProcessTree(coffeeUploadIngressProcess, log, "coffee upload ingress");
    coffeeUploadIngressProcess = null;
    if (agent?.pid) expectedExitPids.add(agent.pid);
    stopProcessTree(agent, log);
    agent = null;
    writeState("stopped", { exitCode });
    log("INFO", `Production runtime stopped with exitCode=${exitCode}`);
    await new Promise((resolvePromise) => setTimeout(resolvePromise, 150));
    process.exit(exitCode);
  }

  function currentCheckoutIsBuildSafe() {
    const inside = spawnSync("git", ["rev-parse", "--is-inside-work-tree"], { cwd: root, encoding: "utf8", windowsHide: true });
    if (inside.status !== 0 || inside.stdout.trim() !== "true") return false;
    const changes = spawnSync("git", ["status", "--porcelain", "--untracked-files=no"], { cwd: root, encoding: "utf8", windowsHide: true });
    return changes.status === 0 && changes.stdout.trim() === "";
  }

  function applyCapabilities(command) {
    if (applyingCapabilities) return;
    applyingCapabilities = true;
    writeCapabilityApplyState("queued", { revision: command.expectedRevision });
    try {
      if (!isSafeCapabilityApplyCommand(command)) throw new Error("invalid_capability_apply_command");
      if (activeUpdateLock()) throw new Error("software_update_active");
      if (capabilityStoreRevision(capabilityOverridesPath) !== command.expectedRevision) throw new Error("capability_revision_changed");
      if (!currentCheckoutIsBuildSafe()) throw new Error("production_checkout_not_build_safe");

      const staging = join(runtimeDir, `dashboard-staging-${command.requestId}`);
      const backup = join(runtimeDir, "dashboard-last-known-good");
      rmSync(staging, { recursive: true, force: true });
      writeCapabilityApplyState("building", { revision: command.expectedRevision });
      const npmCli = process.env.npm_execpath;
      const commandName = npmCli ? process.execPath : process.platform === "win32" ? "npm.cmd" : "npm";
      const commandArgs = npmCli ? [npmCli, "run", "build:production"] : ["run", "build:production"];
      const build = spawnSync(commandName, commandArgs, {
        cwd: root,
        env: {
          ...process.env,
          PANEL_CAPABILITY_OVERRIDES_PATH: capabilityOverridesPath,
          PANEL_PRODUCTION_BUILD_OUT_DIR: staging
        },
        encoding: "utf8",
        windowsHide: true
      });
      if (build.status !== 0 || !existsSync(join(staging, "index.html")) || !existsSync(join(staging, "dashboard-capabilities.json"))) {
        rmSync(staging, { recursive: true, force: true });
        throw new Error("capability_build_failed");
      }
      if (capabilityStoreRevision(capabilityOverridesPath) !== command.expectedRevision) {
        rmSync(staging, { recursive: true, force: true });
        throw new Error("capability_revision_changed");
      }
      writeCapabilityApplyState("restarting", { revision: command.expectedRevision });
      activateStagedDashboard({ active: dashboardDist, staging, backup });
      capabilityApplyLifecycle.activate({ revision: command.expectedRevision, backup });
    } catch (error) {
      log("ERROR", `Capability apply failed: ${error?.message || error}`);
      writeCapabilityApplyState("failed", { revision: command.expectedRevision, code: "apply_failed" });
    } finally {
      applyingCapabilities = false;
    }
  }

  function launchPanelUpdate(command) {
    if (!isSafePanelUpdateCommand(command)) {
      rejectUpdateHandoff(command, "invalid_update_command");
      return;
    }
    if (!isWindows || !existsSync(updaterLauncherPath)) {
      rejectUpdateHandoff(command, "updater_unavailable");
      return;
    }
    if (applyingCapabilities || capabilityApplyLifecycle.activeApply) {
      rejectUpdateHandoff(command, "capability_apply_active");
      return;
    }
    const lock = activeUpdateLock();
    if (
      !lock
      || lock.requestId !== command.requestId
      || lock.expectedCurrentHead !== command.expectedCurrentHead
      || lock.expectedTargetHead !== command.expectedTargetHead
    ) {
      rejectUpdateHandoff(command, "update_lock_mismatch");
      return;
    }

    let launcher;
    try {
      atomicWriteJson(updateBootstrapPath, {
        schemaVersion: 2,
        requestId: command.requestId,
        stage: "runtime-spawn-attempted",
        result: "recorded",
        processId: null,
        updatedAt: new Date().toISOString()
      });
      rmSync(updateLaunchPath, { force: true });
      // This child is only the short-lived Windows bootstrap.  The actual
      // updater is created by it and is observed through the private receipt,
      // body marker, and owner lease rather than through this child's exit.
      launcher = spawnWindowsUpdaterLauncher({ root, command });
    } catch {
      const published = publishPanelUpdateRuntimeFailure(command, "updater_spawn_failed");
      log(
        published ? "ERROR" : "WARN",
        `Panel updater spawn failed requestId=${command.requestId} classification=launcher_spawn_exception`
      );
      return;
    }
    createPanelUpdateLauncherLifecycle({
      command,
      launcher,
      isRuntimeAlive: () => !shuttingDown,
      hasAuthoritativeEvidence: () => hasTerminalPanelUpdateEvidence(command),
      publishFailure: (result, options) => publishPanelUpdateRuntimeFailure(command, result, options),
      readBootstrapEvidence: () => readUpdaterBootstrapEvidence(updateBootstrapPath, command.requestId),
      readLaunchEvidence: () => readUpdaterLaunchEvidence(updateLaunchPath, command.requestId),
      isUpdaterProcessAlive: (pid, requestId) => probeUpdaterOwnerProcess(pid, requestId),
      hasDurableEvidence: (pid) => hasDurablePanelUpdateEvidence(command, pid),
      log
    });
  }

  function consumeRuntimeCommand() {
    if (shuttingDown || !existsSync(commandPath)) return;
    let command;
    try {
      command = JSON.parse(readFileSync(commandPath, "utf8"));
    } catch (error) {
      log("ERROR", `Invalid runtime command JSON: ${error}`);
      rmSync(commandPath, { force: true });
      return;
    }
    rmSync(commandPath, { force: true });
    if (command?.schemaVersion !== 1) {
      log("WARN", "Rejected runtime command with unsupported schemaVersion");
      return;
    }
    if (command.action === "hide") {
      log("INFO", "Runtime command accepted: hide kiosk");
      closeKioskWindow(edgeProfileDir, log);
      return;
    }
    if (command.action === "shutdown") {
      const manual = shouldCreateManualStop(command);
      log("INFO", `Runtime command accepted: shutdown manual=${manual}`);
      if (manual) {
        atomicWriteJson(manualStopPath, {
          schemaVersion: 1,
          reason: "manual_shutdown",
          createdAt: new Date().toISOString()
        });
      }
      void shutdown(0);
      return;
    }
    if (command.action === "apply_capabilities") {
      applyCapabilities(command);
      return;
    }
    if (command.action === "update_panel") {
      launchPanelUpdate(command);
      return;
    }
    log("WARN", `Rejected unsupported runtime action: ${String(command?.action)}`);
  }

  process.on("SIGINT", () => void shutdown(0));
  process.on("SIGTERM", () => void shutdown(0));
  process.on("uncaughtException", (error) => {
    log("ERROR", `Uncaught exception: ${error?.stack || error}`);
    void shutdown(1);
  });
  process.on("unhandledRejection", (error) => {
    log("ERROR", `Unhandled rejection: ${error?.stack || error}`);
    void shutdown(1);
  });

  log("INFO", `Production runtime starting root=${root}`);
  if (coffeeUploadIngress?.error) {
    log("WARN", `Coffee upload ingress disabled: ${coffeeUploadIngress.error}`);
  }
  spawnAgent();
  spawnCoffeeUploadIngress();
  commandTimer = setInterval(consumeRuntimeCommand, 250);
  healthTimer = setInterval(async () => {
    if (shuttingDown || restartPending || healthCheckRunning || !agent) return;
    healthCheckRunning = true;
    try {
      const healthy = await probeHealth("http://127.0.0.1:8787/health/live");
      if (healthy) {
        if (healthFailures > 0) log("INFO", "Panel Agent health recovered");
        healthFailures = 0;
        writeState("running");
        capabilityApplyLifecycle.acceptHealth();
      } else {
        healthFailures += 1;
        log("WARN", `Panel Agent health failure ${healthFailures}/3`);
        if (healthFailures >= 3) {
          capabilityApplyLifecycle.handleHealthFailure();
        }
      }
    } finally {
      healthCheckRunning = false;
    }
  }, 10_000);

  return await new Promise(() => {});
}

const invokedDirectly =
  process.argv[1] && import.meta.url === pathToFileURL(resolve(process.argv[1])).href;

if (invokedDirectly) {
  runProductionRuntime()
    .then((code) => process.exit(code))
    .catch((error) => {
      const runtimeDir = process.env.LOCALAPPDATA
        ? resolve(process.env.LOCALAPPDATA, "ArtemControlCenter")
        : resolve(import.meta.dirname, "..", ".runtime", "production");
      const log = createLogger(join(runtimeDir, "logs"));
      log("ERROR", error?.stack || error);
      process.exit(1);
    });
}
