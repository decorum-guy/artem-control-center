interface MusicOption {
  id: string;
  title: string;
  artist?: string;
  album?: string;
  duration?: number;
}

export interface MusicProjection {
  connection: string;
  channel: string | null;
  destination: string;
  canChoose: boolean;
  canStart?: boolean;
  busyEvents: number;
  operation: {
    id: string;
    status: string;
    title: string | null;
    trackId?: string | null;
    origin?: "voice" | "manual";
    destinations?: Array<"yandex" | "youtube">;
    providerResults?: Partial<Record<"yandex" | "youtube", string>>;
    options: MusicOption[];
  } | null;
}

export const resultLabels: Record<string, string> = {
  link_saved: "Выбор сохранён.",
  link_changed: "Выбор уже изменился. Откройте список заново.",
  link_unavailable: "Не удалось сохранить или прочитать выбор.",
  working: "Проверяем песню…",
  choose_source: "Какая песня играла, когда ты произнёс команду?",
  choose_version: "Какую запись сохранить?",
  no_match: "В YouTube не найдена подходящая запись.",
  no_track: "На Мини 2 нет подтверждённого играющего трека.",
  already_in_music: "Уже есть в понравившейся музыке.",
  in_music: "Песня появилась в понравившейся музыке.",
  youtube_like: "Лайк подтверждён в YouTube. Появление в понравившейся музыке пока не подтверждено.",
  unconfirmed: "Результат записи не подтверждён.",
  auth_required: "Подключи нужный канал Google.",
  unavailable: "Не удалось связаться с Music.",
  blocked: "Сохранение недоступно в текущем профиле.",
  liked_all: "Лайк подтверждён в Яндексе и YouTube.",
  partial: "Лайк подтверждён не во всех сервисах.",
  liked_yandex: "В Яндексе лайк подтверждён.",
  already_liked_yandex: "В Яндексе лайк уже был поставлен.",
  failed: "Результат лайка не подтверждён."
};

export function providerLikeResult(provider: "yandex" | "youtube", status: string): string {
  const place = provider === "yandex" ? "В Яндексе" : "В YouTube";
  if (["liked", "in_music", "youtube_like"].includes(status)) return `${place} лайк подтверждён.`;
  if (["already_liked", "already_in_music"].includes(status)) return `${place} лайк уже был поставлен.`;
  if (status === "no_match") return `${place} не найдена подходящая запись.`;
  if (status === "auth_required" || status === "not_configured") return `${place} нужно подключить аккаунт.`;
  if (status === "unavailable") return `${place} сейчас не удалось связаться с сервисом.`;
  if (status === "blocked") return `${place} лайк недоступен в этом профиле.`;
  if (status === "choose_version") return `${place} нужно выбрать запись.`;
  return `${place} результат лайка не подтверждён.`;
}

export function musicSaveResultText(operation: NonNullable<MusicProjection["operation"]>): string {
  if (operation.status.startsWith("link_")) return resultLabels[operation.status];
  if (operation.status === "choose_version" && operation.options.length === 1) return "Подтвердите эту запись.";
  if (operation.status === "working" || operation.status.startsWith("choose_")) {
    return resultLabels[operation.status] ?? "Проверяем песню…";
  }
  const outcomes = (["yandex", "youtube"] as const).flatMap(provider => {
    const status = operation.providerResults?.[provider];
    return status ? [providerLikeResult(provider, status)] : [];
  });
  return outcomes.join(" ") || resultLabels[operation.status] || "Результат лайка не подтверждён.";
}

export const musicSaveEndpoint = "/api/v1/station/music-save";

export async function submitMusicSave(path: "start" | "choose" | "link/options" | "link/reset", body: object): Promise<MusicProjection> {
  const response = await fetch(`${musicSaveEndpoint}/${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Panel-Intent": "music-save" },
    body: JSON.stringify(body)
  });
  if (!response.ok) {
    const error = await response.json().catch(() => null);
    throw new Error(typeof error?.detail === "string" ? error.detail : "unconfirmed");
  }
  return await response.json() as MusicProjection;
}
