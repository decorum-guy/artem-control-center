import { useCallback, useEffect, useRef, useState } from "react";

export type CurrentLikeState = "liked" | "not_liked" | "unknown" | "checking"
  | "unavailable" | "auth_required" | "no_match" | "ambiguous";

export interface ProviderLike {
  state: CurrentLikeState;
  checkedAt: string | null;
}

export interface CurrentLikes {
  trackId: string | null;
  generation: string;
  yandex: ProviderLike;
  youtube: ProviderLike;
}

const states = new Set<CurrentLikeState>([
  "liked", "not_liked", "unknown", "checking", "unavailable", "auth_required", "no_match", "ambiguous"
]);

function isProviderLike(value: unknown): value is ProviderLike {
  if (typeof value !== "object" || value === null) return false;
  const item = value as Partial<ProviderLike>;
  return states.has(item.state as CurrentLikeState)
    && (item.checkedAt === null || (typeof item.checkedAt === "string" && Number.isFinite(Date.parse(item.checkedAt))));
}

export function readCurrentLikes(value: unknown): CurrentLikes {
  if (typeof value !== "object" || value === null) throw new Error("Invalid likes state");
  const data = value as Partial<CurrentLikes>;
  if (!(data.trackId === null || (typeof data.trackId === "string" && /^[0-9]{1,20}$/.test(data.trackId)))
    || typeof data.generation !== "string" || !data.generation
    || !isProviderLike(data.yandex) || !isProviderLike(data.youtube)) throw new Error("Invalid likes state");
  return data as CurrentLikes;
}

export const likeStateLabels: Record<CurrentLikeState, string> = {
  liked: "Лайк подтверждён",
  not_liked: "Лайка нет",
  unknown: "Лайк ещё не проверен",
  checking: "Проверяем лайк…",
  unavailable: "Не удалось проверить лайк",
  auth_required: "Нужно подключить аккаунт",
  no_match: "Подходящая запись не найдена",
  ambiguous: "Нужно выбрать запись"
};

/** The agent owns provider reads, account generations and its shared TTL cache. */
export function useCurrentLikes(trackId: string | null, operationKey: string) {
  const [data, setData] = useState<CurrentLikes | null>(null);
  const [failed, setFailed] = useState(false);
  const [refreshRevision, setRefreshRevision] = useState(0);
  const requests = useRef(0);
  const refresh = useCallback(() => setRefreshRevision(value => value + 1), []);

  useEffect(() => {
    const sequence = ++requests.current;
    const controller = new AbortController();
    let timer: number | undefined;
    let timeout: number | undefined;
    let reading = false;

    async function poll() {
      if (controller.signal.aborted || !trackId) return;
      if (document.hidden || reading) {
        timer = window.setTimeout(poll, 3000);
        return;
      }
      reading = true;
      const request = new AbortController();
      const abort = () => request.abort();
      controller.signal.addEventListener("abort", abort, { once: true });
      timeout = window.setTimeout(abort, 8000);
      let delay = 3000;
      try {
        const response = await fetch("/api/v1/music/current-likes", { cache: "no-store", signal: request.signal });
        if (!response.ok) throw new Error("Likes read failed");
        const next = readCurrentLikes(await response.json());
        if (request.signal.aborted) throw new Error("Likes read timed out");
        if (controller.signal.aborted || sequence !== requests.current) return;
        // A newer account/track generation replaces the complete pair atomically.
        // A response for a different track must also hide the old pair immediately.
        setData(next);
        setFailed(false);
        if (next.yandex.state === "checking" || next.youtube.state === "checking") delay = 1000;
      } catch {
        if (!controller.signal.aborted && sequence === requests.current) setFailed(true);
      } finally {
        window.clearTimeout(timeout);
        controller.signal.removeEventListener("abort", abort);
        reading = false;
        if (!controller.signal.aborted) timer = window.setTimeout(poll, delay);
      }
    }

    const onVisible = () => { if (!document.hidden) refresh(); };
    document.addEventListener("visibilitychange", onVisible);
    void poll();
    return () => {
      requests.current++;
      controller.abort();
      window.clearTimeout(timer);
      window.clearTimeout(timeout);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, [trackId, operationKey, refreshRevision, refresh]);

  const matching = trackId && data?.trackId === trackId ? data : null;
  return { data: matching, failed: matching !== null && failed, unavailable: failed, refresh };
}
