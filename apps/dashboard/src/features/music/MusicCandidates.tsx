import { useEffect, useRef, useState } from "react";
import type { MusicProjection } from "./musicSaveApi";
import { loadPreviewAPI, type PreviewPlayer } from "./youtubePlayer";
import "./candidates.css";

function duration(value: number) {
  return Math.floor(value / 60) + ":" + String(Math.floor(value % 60)).padStart(2, "0");
}
type Operation = NonNullable<MusicProjection["operation"]>;
type Option = Operation["options"][number];

function Preview({ option, active, activate }: { option: Option; active: boolean; activate(): void }) {
  const [expanded, setExpanded] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [message, setMessage] = useState("");
  const [seconds, setSeconds] = useState(0);
  const [length, setLength] = useState(option.duration ?? 0);
  const holder = useRef<HTMLDivElement>(null);
  const player = useRef<PreviewPlayer | null>(null);
  const position = useRef(0);
  const dragging = useRef(false);
  const desired = useRef(false);
  const ready = useRef(false);
  const deferredSeek = useRef(false);

  useEffect(() => {
    if (!active || !expanded) return;
    const host = holder.current;
    if (!host) return;
    let alive = true;
    let instance: PreviewPlayer | null = null;
    let failed = false;
    let interval: number | undefined;

    const error = () => {
      if (!alive || failed) return;
      failed = true;
      desired.current = false;
      setPlaying(false);
      setMessage("Не удалось воспроизвести запись.");
      window.clearInterval(interval);
      window.clearTimeout(startup);
      ready.current = false;
      player.current = null;
      instance?.destroy();
      instance = null;
      host.replaceChildren();
    };
    function sample() {
      if (!alive || !instance || !ready.current) return;
      const total = instance.getDuration();
      if (Number.isFinite(total) && total > 0) setLength(total);
      const now = instance.getCurrentTime();
      if (!dragging.current && !deferredSeek.current && Number.isFinite(now) && now >= 0) {
        position.current = now;
        setSeconds(now);
      }
    }
    const startup = window.setTimeout(error, 15000);
    void loadPreviewAPI().then(api => {
      if (!alive || failed || document.hidden || !desired.current) return;
      const frame = document.createElement("iframe");
      frame.tabIndex = 0;
      frame.title = "YouTube · " + option.title;
      frame.referrerPolicy = "strict-origin";
      frame.allow = "autoplay; encrypted-media; fullscreen";
      frame.src = "https://www.youtube.com/embed/" + option.id + "?" +
        new URLSearchParams({ enablejsapi: "1", origin: location.origin, playsinline: "1" });
      host.replaceChildren(frame);
      instance = new api.Player(frame, { events: {
        onReady() {
          if (!alive || !instance || player.current !== instance || document.hidden) return;
          window.clearTimeout(startup);
          ready.current = true;
          if (desired.current) {
            deferredSeek.current = false;
            instance.loadVideoById({ videoId: option.id, startSeconds: position.current });
          }
          interval = window.setInterval(sample, 500);
        },
        onStateChange({ data }) {
          if (!alive || !ready.current) return;
          if (data === 1 || data === 2 || data === 0) {
            desired.current = data === 1;
            setPlaying(data === 1);
            setMessage("");
            sample();
          }
        },
        onAutoplayBlocked() {
          if (!alive) return;
          desired.current = false;
          setPlaying(false);
          setMessage("Нажмите «Послушать» для запуска.");
        },
        onError: error
      } });
      player.current = instance;
    }).catch(error);
    function stop() {
      if (!alive) return;
      alive = false;
      window.clearTimeout(startup);
      window.clearInterval(interval);
      if (ready.current && instance && !dragging.current && !deferredSeek.current) {
        const now = instance.getCurrentTime();
        if (Number.isFinite(now)) position.current = now;
      }
      ready.current = false;
      dragging.current = false;
      player.current = null;
      instance?.destroy();
      host?.replaceChildren();
      setPlaying(false);
      setSeconds(position.current);
    }
    const hide = () => { if (document.hidden) stop(); };
    document.addEventListener("visibilitychange", hide);
    window.addEventListener("pagehide", stop);
    return () => {
      document.removeEventListener("visibilitychange", hide);
      window.removeEventListener("pagehide", stop);
      stop();
    };
  }, [active, expanded, attempt, option.id, option.title]);

  function toggle() {
    if (active && player.current && ready.current) {
      if (playing) {
        desired.current = false;
        player.current.pauseVideo();
      } else {
        desired.current = true;
        if (deferredSeek.current) {
          deferredSeek.current = false;
          player.current.loadVideoById({ videoId: option.id, startSeconds: position.current });
        } else player.current.playVideo();
      }
      return;
    }
    desired.current = true;
    setExpanded(true);
    setMessage("");
    activate();
    setAttempt(n => n + 1);
  }
  function seek(value: number) {
    position.current = value;
    setSeconds(value);
    if (ready.current && player.current) {
      const state = player.current.getPlayerState();
      if (state === 1 || state === 2 || (state === 3 && desired.current)) player.current.seekTo(value, true);
      else deferredSeek.current = true;
    }
  }
  return <>
    <button className="music-load" type="button" onClick={toggle} aria-pressed={playing}>
      {playing ? "Пауза" : "Послушать"}
    </button>
    {expanded && <div className="candidate-preview">
      <div className="candidate-preview__video" ref={holder} />
      <div className="candidate-preview__time">{duration(seconds)} / {length > 0 ? duration(length) : "—"}</div>
      <input aria-label={"Позиция · " + option.title} type="range" min={0} max={length || 1}
        disabled={!length} step={1} value={Math.min(seconds, length || 1)}
        onPointerDown={event => { dragging.current = true; event.currentTarget.setPointerCapture(event.pointerId); }}
        onChange={event => { const value = Number(event.target.value); if (dragging.current) setSeconds(value); else seek(value); }}
        onPointerUp={event => { if (dragging.current) seek(Number(event.currentTarget.value)); dragging.current = false; }}
        onPointerCancel={() => { dragging.current = false; setSeconds(position.current); }} />
      <span className="candidate-preview__notice" role="status">{message}</span>
    </div>}
  </>;
}

export function MusicCandidates({ operation, disabled, choose, onPreview }: {
  operation: Operation; disabled: boolean; choose(id: string): void; onPreview?(): void;
}) {
  const [active, setActive] = useState<string | null>(null);
  useEffect(() => {
    const stop = () => setActive(null);
    const hide = () => { if (document.hidden) stop(); };
    document.addEventListener("visibilitychange", hide);
    window.addEventListener("pagehide", stop);
    document.addEventListener("panel-preview-switch", stop);
    return () => {
      document.removeEventListener("visibilitychange", hide);
      window.removeEventListener("pagehide", stop);
      document.removeEventListener("panel-preview-switch", stop);
    };
  }, []);
  const versions = operation.status === "choose_version";
  return <ul className="candidate-options">
    {operation.options.map(option => <li key={option.id}>
      <strong>{option.title}</strong>
      <span>{[option.artist, option.album, option.duration ? duration(option.duration) : null].filter(Boolean).join(" · ")}</span>
      <div className="candidate-actions">
        <button type="button" className="music-load" disabled={disabled}
          aria-label={versions ? ["Выбрать эту запись", option.title, option.artist, option.duration && duration(option.duration)].filter(Boolean).join(" · ") : option.title}
          onClick={() => choose(option.id)}>{versions ? "Выбрать эту запись" : option.title}</button>
        {versions && /^[A-Za-z0-9_-]{11}$/.test(option.id) &&
          <Preview option={option} active={active === option.id} activate={() => {
            onPreview?.();
            document.dispatchEvent(new Event("panel-preview-switch"));
            setActive(option.id);
          }} />}
      </div>
    </li>)}
  </ul>;
}
