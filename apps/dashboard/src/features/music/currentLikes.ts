import { useEffect, useRef, useSyncExternalStore } from "react";

export type CurrentLikeState = "liked" | "not_liked" | "unknown" | "checking"
  | "unavailable" | "auth_required" | "no_match" | "ambiguous" | "linked_unavailable";

export interface ProviderLike {
  state: CurrentLikeState;
  checkedAt: string | null;
  persistentFailure?: boolean;
  lastKnown?: "liked" | "not_liked";
}

export interface CurrentLikes {
  trackId: string | null;
  generation: string;
  link?: { id: string; title: string; artist: string; origin: "manual" } | null;
  linkRevision?: number | null;
  yandex: ProviderLike;
  youtube: ProviderLike;
}

const states = new Set<CurrentLikeState>([
  "liked", "not_liked", "unknown", "checking", "unavailable", "auth_required", "no_match", "ambiguous", "linked_unavailable"
]);

function isProviderLike(value: unknown): value is ProviderLike {
  if (typeof value !== "object" || value === null) return false;
  const item = value as Partial<ProviderLike>;
  return states.has(item.state as CurrentLikeState)
    && (item.lastKnown === undefined || ((item.state === "checking" || item.state === "unavailable")
      && Boolean(item.checkedAt) && (item.lastKnown === "liked" || item.lastKnown === "not_liked")))
    && (item.checkedAt === null || (typeof item.checkedAt === "string" && Number.isFinite(Date.parse(item.checkedAt))));
}

export function readCurrentLikes(value: unknown): CurrentLikes {
  if (typeof value !== "object" || value === null) throw new Error("Invalid likes state");
  const data = value as Partial<CurrentLikes>;
  if (!(data.trackId === null || (typeof data.trackId === "string" && /^[0-9]{1,20}$/.test(data.trackId)))
    || typeof data.generation !== "string" || !data.generation
    || (data.linkRevision != null && (!Number.isSafeInteger(data.linkRevision) || data.linkRevision < 0))
    || (data.link != null && (typeof data.link !== "object" || data.link.origin !== "manual"
      || !/^[A-Za-z0-9_-]{11}$/.test(data.link.id) || typeof data.link.title !== "string" || typeof data.link.artist !== "string"))
    || !isProviderLike(data.yandex) || !isProviderLike(data.youtube)) throw new Error("Invalid likes state");
  return data as CurrentLikes;
}

export const likeStateLabels: Record<CurrentLikeState, string> = {
  liked: "Лайк поставлен",
  not_liked: "Лайка нет",
  unknown: "Лайк ещё не проверен",
  checking: "Лайк ещё не проверен",
  unavailable: "Не удалось проверить лайк",
  auth_required: "Нужно подключить аккаунт",
  no_match: "Подходящая запись не найдена",
  linked_unavailable: "Выбранная запись недоступна",
  ambiguous: "Нужно выбрать запись"
};


export function presentLike(value: ProviderLike | undefined, failed: boolean) {
  const status = failed ? "unavailable" : value?.state ?? "checking";
  const known = value?.lastKnown ?? value?.state;
  const stale = (status === "checking" || status === "unavailable") && (known === "liked" || known === "not_liked");
  const state = stale ? known : status;
  const description = failed || value?.persistentFailure
    ? (stale ? likeStateLabels[state] + " · Проверка недоступна" : likeStateLabels.unavailable)
    : likeStateLabels[state];
  return { state, status, description };
}

type Snapshot = { data: CurrentLikes | null; failed: boolean; readUnavailable: boolean };
const empty: Snapshot = { data: null, failed: false, readUnavailable: false };
let snapshot = empty;
const listeners = new Set<() => void>();
let owners = 0;
let activeTrack: string | null = null;
let controller: AbortController | null = null;
let timer: number | undefined;
let epoch = 0;
let firstTransportFailure = 0;

function publish(next: Snapshot) {
  snapshot = next;
  listeners.forEach(fn => fn());
}
function subscribe(fn: () => void) {
  listeners.add(fn);
  return () => { listeners.delete(fn); };
}
function stop() {
  epoch++;
  window.clearTimeout(timer);
  controller?.abort();
  controller = null;
}
async function poll() {
  if (!activeTrack || document.hidden || !owners || controller) return;
  const revision = epoch;
  const request = controller = new AbortController();
  const timeout = window.setTimeout(() => request.abort(), 8000);
  let delay = 3000;
  try {
    const response = await fetch("/api/v1/music/current-likes", { cache: "no-store", signal: request.signal });
    if (!response.ok) throw new Error("Likes unavailable");
    const next = readCurrentLikes(await response.json());
    if (revision !== epoch) return;
    if (request.signal.aborted) throw new Error("Likes read timed out");
    firstTransportFailure = 0;
    publish({ data: next.trackId === activeTrack ? next : null, failed: false, readUnavailable: false });
    if (next.yandex.state === "checking" || next.youtube.state === "checking") delay = 1000;
  } catch {
    if (revision === epoch) {
      firstTransportFailure ||= Date.now();
      publish({ data: snapshot.data, readUnavailable: true, failed: !snapshot.data || Date.now() - firstTransportFailure >= 20000 });
    }
  } finally {
    window.clearTimeout(timeout);
    if (revision === epoch) {
      controller = null;
      timer = window.setTimeout(poll, delay);
    }
  }
}
function refresh() {
  stop();
  void poll();
}
function visibility() {
  if (document.hidden) stop();
  else refresh();
}
function retain(trackId: string | null) {
  if (++owners === 1) document.addEventListener("visibilitychange", visibility);
  if (trackId && activeTrack !== trackId) {
    stop();
    activeTrack = trackId;
    firstTransportFailure = 0;
    publish(empty);
    void poll();
  }
  return () => {
    if (--owners === 0) {
      stop();
      activeTrack = null;
      publish(empty);
      document.removeEventListener("visibilitychange", visibility);
    }
  };
}
export function useCurrentLikes(trackId: string | null, operationKey = "") {
  const view = useSyncExternalStore(subscribe, () => snapshot, () => empty);
  useEffect(() => trackId ? retain(trackId) : undefined, [trackId]);
  const lastOperation = useRef(operationKey);
  useEffect(() => {
    if (lastOperation.current !== operationKey && trackId === activeTrack) refresh();
    lastOperation.current = operationKey;
  }, [operationKey, trackId]);
  const matching = trackId && view.data?.trackId === trackId ? view.data : null;
  return { data: matching, failed: matching !== null && view.failed, unavailable: view.failed, readUnavailable: view.readUnavailable, refresh };
}

// The shell keeps warming the same store as routes and dialogs mount/unmount.
export function useStationLikes(trackId: string | null) {
  useEffect(() => trackId ? retain(trackId) : undefined, [trackId]);
}
