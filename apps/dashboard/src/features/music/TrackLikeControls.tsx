import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import type { StationPlayback } from "@artem/contracts";
import { useInteractionLock } from "../../InteractionLock";
import { Sheet } from "../../Sheet";
import { musicSaveEndpoint, musicSaveResultText, providerLikeResult, submitMusicSave, type MusicProjection } from "./musicSaveApi";
import { likeStateLabels, useCurrentLikes, type ProviderLike } from "./currentLikes";
import "./musicPage.css";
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
  const state = !current || failed ? "unknown" : value?.state ?? "checking";
  const known = state === "liked" || state === "not_liked";
  const description = !current ? "Нет свежих данных о треке"
    : failed ? value?.state === "liked" ? "Ранее лайк подтверждён; сейчас не удалось проверить" : "Не удалось обновить состояние лайка"
    : likeStateLabels[state];
  return <button type="button" className="music-like-button" data-provider={provider} data-like-state={state}
    aria-label={provider === "yandex" ? "Лайк в Яндекс Музыке" : "Лайк в YouTube"}
    aria-describedby={id} aria-pressed={known ? state === "liked" : "mixed"}
    aria-busy={pending || state === "checking"} title={`${labels[provider]} · ${description}. Нажатие ставит лайк.`}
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
    {expanded && value?.checkedAt && <time className="track-like-row__state" dateTime={value.checkedAt}>
      Проверено в {new Date(value.checkedAt).toLocaleTimeString("ru", { hour: "2-digit", minute: "2-digit" })}
    </time>}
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
  const [choiceOpen, setChoiceOpen] = useState(false);
  const actionGate = useRef(false);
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
  const likeSummary = playback?.status === "paused" && !canWriteTrack ? "Ждём подтверждения текущей песни от Станции." : !trackId ? liveLikeSummary(playback?.status ?? "")
    : (["yandex", "youtube"] as const).map(provider => {
      const state = likes.data?.[provider]?.state ?? (likes.unavailable ? "unavailable" : "checking");
      const description = likes.failed ? "нет свежей проверки" : likeStateLabels[state];
      return `${provider === "yandex" ? "Яндекс" : "YouTube"}: ${description.toLocaleLowerCase("ru")}`;
    }).join(" · ");
  const resultText = result ? `${result.trackId && result.trackId !== trackId && result.title ? `${result.title} · ` : ""}${musicSaveResultText(result)}` : "";

  useEffect(() => {
    // A new voice or manual operation replaces older transport feedback.
    setMessage("");
  }, [operationKey]);

  useEffect(() => {
    const controller = new AbortController();
    let timer: number | undefined;
    async function poll() {
      try {
        const response = await fetch(musicSaveEndpoint, { cache: "no-store", signal: controller.signal });
        if (response.ok && !actionGate.current) {
          const data = await response.json() as MusicProjection | null;
          if (!controller.signal.aborted && !actionGate.current) setMusicSave(data ?? undefined);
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
  async function like(provider: Provider, choiceId?: string) {
    if (actionGate.current || (!choiceId && (!trackId || !canWriteTrack)) || !guardMutation()) return;
    actionGate.current = true;
    setActionPending(true);
    setMessage("");
    try {
      if (provider === "youtube") {
        const projection = choiceId && result ? await submitMusicSave("choose", {
          operationId: result.id, stage: result.status, choiceId
        }) : await submitMusicSave("start", { trackId });
        lastManual = projection.operation?.id;
        setMusicSave(projection);
        if (!projection.operation?.status.startsWith("choose_")) setChoiceOpen(false);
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
      setMessage(code === "track_changed" ? "Трек сменился или его состояние устарело."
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
          operation?.status === "working" || Boolean(operation?.status.startsWith("choose_"))}
        onClick={() => void like("youtube")} />
    </div>
    <div className={dialog ? "track-like-feedback" : "music-mini__feedback"}>
      <p role="status" aria-live="polite" title={message || transportMessage || resultText || likeSummary}>
        {message || transportMessage || resultText || likeSummary}
      </p>
      {choosing && <button type="button" className="music-load" onClick={() => setChoiceOpen(true)}>Выбрать запись</button>}
    </div>
    {choiceOpen && choosing && result && <Sheet title={result.status === "choose_source" ? "Какая песня играла?" : "Выберите запись"}
      description={result.title ?? undefined} onClose={() => setChoiceOpen(false)} testId="music-save-choice">
      <ul className="music-save-options">
        {result.options.map(option => <li key={option.id}>
          <button type="button" className="music-load" disabled={locked || actionPending || !musicSave?.canChoose}
            onClick={() => void like("youtube", option.id)}>
            {[option.title, option.artist, option.album, option.duration ? duration(option.duration) : null].filter(Boolean).join(" · ")}
          </button>
        </li>)}
      </ul>
    </Sheet>}
  </>;
}

function liveLikeSummary(status: string) {
  return status === "playing" || status === "paused"
    ? "Лайки доступны при свежих данных о треке."
    : "Лайки Яндекса и YouTube появятся, когда Станция сообщит текущий трек.";
}

function duration(value: number | null) {
  return value ? `${Math.floor(value / 60)}:${String(value % 60).padStart(2, "0")}` : "";
}
