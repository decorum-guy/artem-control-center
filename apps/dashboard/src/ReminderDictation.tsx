import { useEffect, useRef, useState } from "react";

const ENDPOINT = "/api/v1/station/reminder-dictation";
const SAMPLE_RATE = 16_000;
const MAX_RECORDING_MS = 29_000;

async function wavFromRecording(blob: Blob): Promise<Blob> {
  const context = new AudioContext();
  try {
    const source = await context.decodeAudioData(await blob.arrayBuffer());
    const frames = Math.min(30 * SAMPLE_RATE, Math.ceil(source.duration * SAMPLE_RATE));
    const offline = new OfflineAudioContext(1, frames, SAMPLE_RATE);
    const node = offline.createBufferSource();
    node.buffer = source;
    node.connect(offline.destination);
    node.start();
    const samples = (await offline.startRendering()).getChannelData(0);
    const buffer = new ArrayBuffer(44 + 2 * samples.length);
    const data = new DataView(buffer);
    const chars = (offset: number, value: string) => {
      for (let i = 0; i < value.length; i += 1) data.setUint8(offset + i, value.charCodeAt(i));
    };
    chars(0, "RIFF");
    data.setUint32(4, buffer.byteLength - 8, true);
    chars(8, "WAVEfmt ");
    data.setUint32(16, 16, true);
    data.setUint16(20, 1, true);
    data.setUint16(22, 1, true);
    data.setUint32(24, SAMPLE_RATE, true);
    data.setUint32(28, SAMPLE_RATE * 2, true);
    data.setUint16(32, 2, true);
    data.setUint16(34, 16, true);
    chars(36, "data");
    data.setUint32(40, samples.length * 2, true);
    for (let index = 0; index < samples.length; index += 1) {
      data.setInt16(44 + index * 2, Math.max(-32768, Math.min(32767, samples[index] * 32768)), true);
    }
    return new Blob([buffer], { type: "audio/wav" });
  } finally {
    await context.close();
  }
}

export function ReminderDictation({ mode, disabled, onText }: {
  mode: "create" | "edit";
  disabled: boolean;
  onText: (text: string) => void;
}) {
  const [available, setAvailable] = useState(false);
  const [phase, setPhase] = useState<"idle" | "waiting" | "recording" | "processing">("idle");
  const [error, setError] = useState("");
  const session = useRef<AbortController | null>(null);
  const recorder = useRef<MediaRecorder | null>(null);
  const timer = useRef<number | undefined>(undefined);

  useEffect(() => {
    const controller = new AbortController();
    void fetch(ENDPOINT, { cache: "no-store", signal: controller.signal })
      .then((response) => response.ok ? response.json() : null)
      .then((status) => setAvailable(status?.available === true))
      .catch(() => {});
    return () => {
      controller.abort();
      session.current?.abort();
      window.clearTimeout(timer.current);
    };
  }, []);

  async function toggle() {
    if (recorder.current?.state === "recording") {
      recorder.current.stop();
      return;
    }
    if (disabled || session.current !== null) return;
    const current = new AbortController();
    session.current = current;
    setPhase("waiting");
    setError("");
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const release = () => stream.getTracks().forEach((track) => track.stop());
      if (current.signal.aborted) {
        release();
        return;
      }
      current.signal.addEventListener("abort", release, { once: true });
      const clip = new MediaRecorder(stream);
      recorder.current = clip;
      const chunks: Blob[] = [];
      const recording = new Promise<Blob>((resolve, reject) => {
        clip.ondataavailable = ({ data }) => { if (data.size) chunks.push(data); };
        clip.onerror = reject;
        clip.onstop = () => resolve(new Blob(chunks, { type: clip.mimeType }));
        current.signal.addEventListener("abort", reject, { once: true });
      });
      clip.start();
      timer.current = window.setTimeout(() => { if (clip.state === "recording") clip.stop(); }, MAX_RECORDING_MS);
      setPhase("recording");
      const result = await recording.finally(release);
      window.clearTimeout(timer.current);
      setPhase("processing");
      const response = await fetch(ENDPOINT, {
        method: "POST",
        headers: { "X-Panel-Intent": "reminder-dictation", "X-Reminder-Mode": mode },
        body: await wavFromRecording(result),
        signal: AbortSignal.any([current.signal, AbortSignal.timeout(55_000)])
      });
      if (!response.ok) throw new Error("Расшифровка недоступна. Можно ввести текст вручную.");
      const payload: { text?: string } = await response.json();
      if (current.signal.aborted) return;
      if (typeof payload.text === "string" && payload.text.trim()) onText(payload.text.trim());
      else setError("Речь не распознана. Можно записать ещё раз.");
    } catch (reason) {
      if (!current.signal.aborted) {
        setError(reason instanceof DOMException && /NotAllowed|NotFound|NotReadable/.test(reason.name)
          ? "Нет доступа к микрофону Samsung." : "Не удалось расшифровать запись. Можно ввести текст вручную.");
      }
    } finally {
      recorder.current = null;
      session.current = null;
      current.abort();
      window.clearTimeout(timer.current);
      setPhase("idle");
    }
  }

  if (!available || !navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") return null;

  return <div className="reminder-dictation">
    <button type="button" className="planning-secondary-button" aria-pressed={phase === "recording"}
      disabled={(disabled && phase !== "recording") || phase === "waiting" || phase === "processing"}
      onClick={() => void toggle()}>
      {{ idle: "Диктовать", waiting: "Включаем микрофон…", recording: "Остановить запись", processing: "Распознаём…" }[phase]}
    </button>
    {error && <p role="alert">{error}</p>}
  </div>;
}
