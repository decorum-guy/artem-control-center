import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import type { StationPlayback } from "@artem/contracts";
import { useInteractionLock } from "../../InteractionLock";
import { Sheet } from "../../Sheet";
import { musicSaveEndpoint, musicSaveResultText, providerLikeResult, submitMusicSave, type MusicProjection } from "./musicSaveApi";
import { presentLike, useCurrentLikes, type ProviderLike } from "./currentLikes";
import "./musicPage.css";
import { MusicCandidates } from "./MusicCandidates";
import type { Provider } from "./musicLibraryStore";

const labels = { yandex: "Яндекс Музыка", youtube: "YouTube" };
let lastManual: string | undefined;
function CurrentLikeButton({ provider, value, failed, current, disabled, pending, expanded, onClick }: {
  provider: Provider;
  value?: ProviderLike;
  failed: boolean;
  current: boolean;
  expanded: boolean;
  disabled: boolean;
  pending: boolean;
  onClick: () => void;
}) {
  const id = useId();
  const view = presentLike(value, failed);
  const state = current ? view.state : "unknown";
  const known = state === "liked" || state === "not_liked";
  const description = current ? view.description : "Нет свежих данных о треке";
  return <button type="button" className="music-like-button" data-provider={provider} data-like-state={state}
    aria-label={provider === "yandex" ? "Лайк в Яндекс Музыке" : "Лайк в YouTube"}
    aria-describedby={id} aria-pressed={known ? state === "liked" : "mixed"}
    aria-busy={pending} title={`${labels[provider]} · ${description}. Нажатие ставит лайк.`}
    disabled={disabled} onClick={onClick}>
    <span className="music-like-button__symbol" aria-hidden="true">
      <svg viewBox="0 0 24 24" width="20" height="20" fill={state === "liked" ? "currentColor" : "none"}
        stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
        <path d="M20.8 4.6a5.5 5.5 0 0 0-7.8 0L12 5.7l-1.1-1.1a5.5 5.5 0 0 0-7.8 7.8L12 21l8.8-8.6a5.5 5.5 0 0 0 0-7.8Z" />
      </svg>
      {!known && <span className="music-like-button__unknown">{state === "checking" ? "…" : "?"}</span>}
    </span>
    <span>{provider === "yandex" ? (expanded ? "Яндекс Музыка" : "Яндекс") : "YouTube"}</span>
    <span id={id} className={expanded ? "track-like-row__state" : "music-like-button__description"}>{description}</span>
    {expanded && state !== "liked" && <span className="track-like-row__action">Поставить лайк</span>}
  </button>;
}


export function TrackLikeControls({ playback, trackId, yandexAllowed, children, transportMessage, dialog = false }: {
  playback?: StationPlayback | null;
  trackId: string | null;
  yandexAllowed: boolean;
  children?: ReactNode;
  transportMessage?: string;
  dialog?: boolean;
}) {
  const { locked, guardMutation } = useInteractionLock();
  const [musicSave, setMusicSave] = useState<MusicProjection>();
  const [actionPending, setActionPending] = useState(false);
  const [message, setMessage] = useState("");
  const [comparison, setComparison] = useState<MusicProjection["operation"]>(null);
  const openWhenReady = useRef<string | null>(null);
  const actionGate = useRef(false);
  const writeEpoch = useRef(0);
  const operation = musicSave?.operation;
  const result = operation && (operation.id === lastManual
    || (operation.origin === "voice" && ((trackId !== null && operation.trackId === trackId)
      || operation.status === "choose_source"))) ? operation : null;
  const operationKey = operation ? `${operation.id}:${operation.status}:${operation.providerResults?.yandex ?? ""}:${operation.providerResults?.youtube ?? ""}` : "";
  const likes = useCurrentLikes(trackId, operationKey);
  // A paused frame can name the current recording. Never infer it from a stored match.
  const canWriteTrack = Boolean(trackId && (playback?.status === "playing" ||
    (playback?.status === "paused" && !likes.unavailable && likes.data?.trackId === trackId)));
  const choosing = result?.status === "choose_source" || result?.status === "choose_version";
  const likeSummary = playback?.status === "paused" && !canWriteTrack ? "Ждём подтверждения текущей песни от Станции."
    : !trackId ? liveLikeSummary(playback?.status ?? "") : "";
  useEffect(() => {
    if (operation && openWhenReady.current === operation.id && operation.status !== "working") {
      openWhenReady.current = null;
      setComparison(operation.status.startsWith("choose_") ? operation : null);
    }
  }, [operation]);
  const resultText = result ? `${result.trackId && result.trackId !== trackId && result.title ? `${result.title} · ` : ""}${musicSaveResultText(result)}` : "";

  useEffect(() => {
    // A new voice or manual operation replaces older transport feedback.
    setMessage("");
  }, [operationKey]);

  useEffect(() => {
    const controller = new AbortController();
    let timer: number | undefined;
    async function poll() {
      const captured = writeEpoch.current;
      try {
        const response = await fetch(musicSaveEndpoint, { cache: "no-store", signal: controller.signal });
        if (response.ok && !actionGate.current) {
          const data = await response.json() as MusicProjection | null;
          if (!controller.signal.aborted && !actionGate.current && captured === writeEpoch.current) setMusicSave(data ?? undefined);
        }
      } catch {
        // Keep the latest operation during transient polling errors.
      } finally {
        if (!controller.signal.aborted) timer = window.setTimeout(poll, 3000);
      }
    }
    void poll();
    return () => { controller.abort(); window.clearTimeout(timer); };
  }, []);
  async function like(provider: Provider, choiceId?: string, linkAction?: "link/options" | "link/reset") {
    if (actionGate.current || (!choiceId && (!trackId || !canWriteTrack)) || !guardMutation()) return;
    if (!choiceId && playback?.status === "paused" && likes.readUnavailable) {
      setMessage("Не удалось проверить текущую песню. Повторите после восстановления связи.");
      likes.refresh();
      return;
    }
    actionGate.current = true;
    writeEpoch.current++;
    setActionPending(true);
    setMessage("");
    try {
      if (provider === "youtube") {
        const projection = choiceId && comparison ? await submitMusicSave("choose", {
          operationId: comparison.id, stage: comparison.status, choiceId
        }) : linkAction ? await submitMusicSave(linkAction, {
          trackId, revision: likes.data?.linkRevision, generation: likes.data?.generation
        }) : await submitMusicSave("start", { trackId });
        const next = projection.operation;
        lastManual = next?.id;
        setMusicSave(projection);
        if (linkAction === "link/reset") setMessage("Выбор сброшен.");
        else if (choiceId || linkAction) {
          setComparison(next?.status.startsWith("choose_") ? next : null);
          openWhenReady.current = next?.status === "working" ? next.id : null;
        }
      } else {
        const response = await fetch("/api/v1/music/yandex/like-current", {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-Panel-Intent": "music-library" },
          body: JSON.stringify({ trackId })
        });
        const data = await response.json();
        if (!response.ok) throw new Error(data.detail);
        const detail = providerLikeResult("yandex", data.status);
        setMessage(`${playback?.title ?? "Трек"} · ${detail}`);
      }
    } catch (error) {
      const code = error instanceof Error ? error.message : "";
      setMessage(code === "link_changed" ? "Выбор уже изменился. Откройте список заново."
        : code === "link_unavailable" ? "Не удалось сохранить выбор."
        : code === "track_changed" ? "Трек сменился или его состояние устарело."
        : code === "music_busy" || code === "busy" ? "Дождитесь результата предыдущего действия."
        : code === "auth_required" || code === "not_configured" ? providerLikeResult(provider, "auth_required")
        : code === "source_unavailable" ? providerLikeResult(provider, "unavailable")
        : code === "music_write_blocked" || code === "forbidden" ? providerLikeResult(provider, "blocked")
        : code === "music_choice_expired" ? "Выбор записи устарел. Поставьте лайк заново."
        : providerLikeResult(provider, "unconfirmed"));
    } finally {
      actionGate.current = false;
      setActionPending(false);
      likes.refresh();
    }
  }
  return <>
    <div className={dialog ? "track-like-targets" : "music-mini__controls"} aria-label={dialog ? "Лайки текущей песни" : "Управление воспроизведением"}>
      {children}
      <CurrentLikeButton provider="yandex" value={likes.data?.yandex} failed={likes.failed || likes.unavailable}
        current={Boolean(trackId)} expanded={dialog} pending={actionPending}
        disabled={locked || actionPending || !canWriteTrack || !yandexAllowed}
        onClick={() => void like("yandex")} />
      <CurrentLikeButton provider="youtube" value={likes.data?.youtube} failed={likes.failed || likes.unavailable}
        current={Boolean(trackId)} expanded={dialog} pending={actionPending || operation?.status === "working"}
        disabled={locked || actionPending || !canWriteTrack || !musicSave?.canStart ||
          operation?.status === "working"}
        onClick={() => void like("youtube")} />
    </div>
    {!choosing && !likes.data?.link && likes.data?.linkRevision === 0 && likes.data.youtube.state === "ambiguous" &&
      <button className="music-load" disabled={locked || actionPending || !musicSave?.canStart || !canWriteTrack}
        onClick={() => void like("youtube", undefined, "link/options")}>Выбрать трек</button>}
    {likes.data?.link && <div className="music-link-actions">
      <span>YouTube · {likes.data.link.title} · {likes.data.link.artist}</span>
      <button className="music-load" disabled={locked || actionPending || !musicSave?.canStart || !canWriteTrack}
        onClick={() => void like("youtube", undefined, "link/options")}>Изменить выбор</button>
      <button className="music-load" disabled={locked || actionPending || !musicSave?.canStart || !canWriteTrack}
        onClick={() => void like("youtube", undefined, "link/reset")}>Сбросить выбор</button>
    </div>}
    <div className={dialog ? "track-like-feedback" : "music-mini__feedback"}>
      <p role="status" aria-live="polite" title={message || transportMessage || resultText || likeSummary}>
        {message || transportMessage || resultText || likeSummary}
      </p>
      {choosing && <button type="button" className="music-load" onClick={() => setComparison(result)}>Выбрать запись</button>}
    </div>
    {comparison && <Sheet title={comparison.status === "choose_source" ? "Какая песня играла?" : "Выберите запись"}
      description={comparison.title ?? undefined} onClose={() => setComparison(null)} testId="music-save-choice">
      {comparison.status === "choose_version" && comparison.options.length === 1 && <p>Подтвердите эту запись.</p>}
      <MusicCandidates key={comparison.id + comparison.status} operation={comparison}
        disabled={locked || actionPending || (operation?.id === comparison.id && !musicSave?.canChoose)}
        choose={id => void like("youtube", id)} />
      {message && <p role="alert">{message}</p>}
    </Sheet>}
  </>;
}

function liveLikeSummary(status: string) {
  return status === "playing" || status === "paused"
    ? "Лайки доступны при свежих данных о треке."
    : "Лайки Яндекса и YouTube появятся, когда Станция сообщит текущий трек.";
}
