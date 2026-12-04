import { useEffect, useRef, useState } from "react";
import { useInteractionLock } from "../../InteractionLock";
import { MusicCandidates } from "../music/MusicCandidates";
import { YouTubeConnectionSettings } from "./YouTubeConnectionSettings";

import { musicSaveEndpoint as endpoint, musicSaveResultText, type MusicProjection } from "../music/musicSaveApi";

const connectionLabels: Record<string, string> = {
  not_configured: "Подключение не настроено",
  auth_required: "Требуется OAuth YouTube Data API",
  wrong_channel: "OAuth настроен на другой канал",
  proxy_unavailable: "Прокси Happ недоступен",
  unchecked: "Нет свежей проверки OAuth",
  unavailable: "YouTube Music сейчас недоступна",
  connected: "Профиль подключён"
};

export function MusicSaveSettings() {
  const [state, setState] = useState<MusicProjection>();
  const [pinned, setPinned] = useState<MusicProjection["operation"]>(null);
  const [open, setOpen] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const { guardMutation } = useInteractionLock();
  const details = useRef<HTMLDetailsElement>(null);
  const operationId = state?.operation?.id;

  useEffect(() => {
    if (operationId && details.current) details.current.open = true;
  }, [operationId]);

  useEffect(() => {
    const controller = new AbortController();
    let timer: number | undefined;
    async function update() {
      try {
        const response = await fetch(endpoint, { signal: controller.signal, cache: "no-store" });
        if (response.status === 404) return;
        if (response.ok) {
          const projection = await response.json() as MusicProjection | null;
          if (projection === null || controller.signal.aborted) return;
          setState(projection);
        }
      } catch {
        // The last known operation remains visible.
      }
      if (!controller.signal.aborted) timer = window.setTimeout(update, 4_000);
    }
    void update();
    return () => {
      controller.abort();
      window.clearTimeout(timer);
    };
  }, []);

  async function act(path: "verify" | "choose", option?: string) {
    if (pending || !guardMutation()) return;
    setPending(true);
    setError("");
    try {
      const response = await fetch(`${endpoint}/${path}`, {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-Panel-Intent": "music-save" },
        body: option ? JSON.stringify({
          operationId: result?.id, stage: result?.status, choiceId: option
        }) : undefined
      });
      if (!response.ok) throw new Error("Music request was declined");
      setPinned(null);
      setState(await response.json() as MusicProjection);
    } catch {
      setError("Действие недоступно или время выбора истекло.");
    } finally {
      setPending(false);
    }
  }

  if (!state) return <YouTubeConnectionSettings />;
  const result = pinned ?? state.operation;
  return <details className="station-retention-settings" data-testid="music-save-settings" ref={details} onToggle={e => { setOpen(e.currentTarget.open); if (!e.currentTarget.open) setPinned(null); }}>
    <summary>YouTube Music</summary>
    <YouTubeConnectionSettings />
    <p>{connectionLabels[state.connection]}{state.channel && ` · ${state.channel}`}</p>
    <p>Сохранение в «{state.destination}» по фразе «Алиса, панель, сохрани трек».</p>
    {state.connection !== "connected" &&
      <button className="planning-secondary-button" type="button" disabled={pending} onClick={() => void act("verify")}>
        Проверить подключение
      </button>}
    {result && <>
      <p role="status">{result.title && `${result.title} · `}{musicSaveResultText(result)}</p>
      {open && result.options.length > 0 && <MusicCandidates key={result.id + result.status} operation={result}
        onPreview={() => setPinned(result)} disabled={pending || (state.operation?.id === result.id && !state.canChoose)} choose={id => void act("choose", id)} />}
      {state.busyEvents > 0 && <p>Пока панель сохраняла песню или ждала выбора, были пропущены повторные команды.</p>}
    </>}
    {error && <p role="alert">{error}</p>}
  </details>;
}
