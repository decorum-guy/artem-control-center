import { useEffect, useRef, useState, type FormEvent } from "react";
import type { StationReminderList } from "@artem/contracts";
import { DEFAULT_PLANNING_TIME_ZONE } from "./calendarRange";
import { ReminderDictation } from "./ReminderDictation";
import { useNoticeCenter } from "./NoticeCenter";
import { useInteractionLock } from "./InteractionLock";
import { PlanningSheet } from "./PlanningRoutePrimitives";
import { RouteHeader } from "./ShellPrimitives";
import { pageTitleField, useInterfaceCopy } from "./interfaceCopy";
import { SelectField } from "./ui/SelectField";
import { v3VisualSkinEnabled } from "./visualShellConfig";
import { useOwnerWarningDwell } from "./planningWarningDwell";

const dateTime = new Intl.DateTimeFormat("ru-RU", {
  dateStyle: "medium",
  timeStyle: "short",
  timeZone: DEFAULT_PLANNING_TIME_ZONE
});
const formTime = new Intl.DateTimeFormat("en-GB", {
  year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit",
  hourCycle: "h23", timeZone: DEFAULT_PLANNING_TIME_ZONE
});
const presets = [
  [30, "Через 30 минут"],
  [60, "Через час"],
  [120, "Через 2 часа"],
  [180, "Через 3 часа"]
] as const;
const statusText: Record<StationReminderList["status"], string> = {
  not_configured: "Источник Алисы не настроен",
  loading: "Загружаем напоминания…",
  fresh: "",
  partial: "Яндекс вернул неполный список",
  stale: "Нет свежих данных",
  auth_required: "Нужно восстановить вход в Яндекс"
};
const syncText = {
  connection: "Не удалось обновить список",
  partial: statusText.partial,
  stale: statusText.stale
};
const writeErrors: Record<string, string> = {
  unsupported_schedule: "Это расписание можно изменить в приложении «Дом с Алисой».",
  time_must_be_future: "Выберите время в будущем.",
  invalid_time: "Проверьте дату и время.",
  auth_required: "Нужно восстановить вход в Яндекс.",
  voice_target_required: "Выберите колонку для озвучивания в настройках подключения.",
  incomplete_source: "Сохранение недоступно, пока Яндекс не вернёт полный список.",
  source_unavailable: "Яндекс недоступен. Повторите после восстановления связи.",
  reminder_changed: "Запись уже изменилась. Закройте окно и откройте её снова.",
  busy: "Сейчас сохраняется другое напоминание. Повторите чуть позже.",
  already_submitted: "Запрос уже был отправлен. Сверьтесь со списком.",
  unconfirmed: "Яндекс не подтвердил результат. Сверьтесь со списком перед повторной попыткой."
};
type Reminder = StationReminderList["items"][number];
type Delivery = "station" | "phone" | "both";
type Repeat = "once" | "daily" | "weekly";
type ReminderDraft = { title?: string; dueLocal?: string; delivery?: Delivery; repeat?: Repeat };
const repeatLabels: Record<Repeat, string> = { once: "Один раз", daily: "Каждый день", weekly: "Каждую неделю" };
const deliveryLabels = { station: "На Станцию", phone: "На телефон", both: "На оба", unknown: "Неизвестно" };

function fields(date: Date) {
  const parts = Object.fromEntries(formTime.formatToParts(date).map(({ type, value }) => [type, value]));
  return { date: `${parts.year}-${parts.month}-${parts.day}`, time: `${parts.hour}:${parts.minute}` };
}

function ReminderEditor({ item, writable, voiceReady, onClose, onSave }: {
  item: Reminder | null;
  writable: boolean;
  voiceReady: boolean;
  onClose: () => void;
  onSave: (draft: ReminderDraft) => Promise<void>;
}) {
  const scheduleMode = item?.scheduleMode ?? (item?.repeats ? "unknown" : "once");
  const canChangeSchedule = scheduleMode !== "unknown";
  const itemStart = item?.repeats ? item.seriesStartAt : item?.dueAt;
  const [initial] = useState(() => fields(itemStart ? new Date(itemStart) : new Date(Date.now() + 30 * 60_000)));
  const [title, setTitle] = useState(item?.title ?? "");
  const [date, setDate] = useState(initial.date);
  const [time, setTime] = useState(initial.time);
  const [delivery, setDelivery] = useState<Delivery>(voiceReady ? "station" : "phone");
  const [repeat, setRepeat] = useState(scheduleMode);
  const [selectedPreset, setSelectedPreset] = useState<number | null>(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [unconfirmed, setUnconfirmed] = useState(false);
  const pending = useRef(false);

  const draft: ReminderDraft = {};
  if (!item || title.trim() !== item.title) draft.title = title;
  if (canChangeSchedule && (!item || date !== initial.date || time !== initial.time)) draft.dueLocal = `${date}T${time}`;
  if (repeat !== "unknown" && (!item || repeat !== scheduleMode)) draft.repeat = repeat;
  if (!item) draft.delivery = delivery;

  async function submit() {
    if (pending.current || !writable) return;
    pending.current = true;
    setSaving(true);
    setError(null);
    try {
      await onSave(draft);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : writeErrors.unconfirmed);
      if (!(reason instanceof Error) || reason.message === writeErrors.unconfirmed) setUnconfirmed(true);
    } finally {
      pending.current = false;
      setSaving(false);
    }
  }

  return (
    <PlanningSheet title={item ? item.repeats ? "Изменить серию" : "Изменить напоминание" : "Добавить напоминание"} eyebrow="Алиса"
      onClose={() => { if (!pending.current) onClose(); }} testId="alice-reminder-editor">
      <form className="planning-alice-reminders-form" onSubmit={(event: FormEvent<HTMLFormElement>) => {
        event.preventDefault();
        if (Object.keys(draft).length) void submit();
      }}>
        <label>О чём напомнить
          <input required maxLength={200} value={title} onChange={(event) => setTitle(event.target.value)} />
        </label>
        <ReminderDictation mode={item ? "edit" : "create"} disabled={!writable || saving}
          onText={(text) => setTitle((current) => [current.trim(), text].filter(Boolean).join(" ").slice(0, 200))} />
        {item?.repeats && <p className="planning-route-note">Изменения относятся ко всей серии. Дата в форме — её начало.</p>}
        {!item && (
          <div className="planning-alice-reminders-presets" role="group" aria-label="Быстрый выбор времени">
            {presets.map(([minutes, label]) => (
              <button key={minutes} type="button" className="planning-secondary-button"
                aria-pressed={selectedPreset === minutes} onClick={() => {
                  const next = fields(new Date(Date.now() + minutes * 60_000));
                  setDate(next.date);
                  setTime(next.time);
                  setSelectedPreset(minutes);
                }}>{label}</button>
            ))}
          </div>
        )}
        {canChangeSchedule ? <>
          <div className="planning-alice-reminders-time">
            <label>Дата
              <input type="date" required min={item ? undefined : fields(new Date()).date} value={date}
                onChange={(event) => { setDate(event.target.value); setSelectedPreset(null); }} />
            </label>
            <label>Время (МСК)
              <input type="time" required value={time}
                onChange={(event) => { setTime(event.target.value); setSelectedPreset(null); }} />
            </label>
          </div>
          <div className="planning-alice-reminders-repeat">
            {!v3VisualSkinEnabled && <span aria-hidden="true">Повтор</span>}
            <SelectField aria-label="Повтор" value={repeat} onValueChange={(value) => setRepeat(value as Repeat)}>
              {(Object.entries(repeatLabels) as [Repeat, string][]).map(([mode, label]) => (
                <option key={mode} value={mode}>{label}</option>
              ))}
            </SelectField>
          </div>
        </> : <p className="planning-route-note">Расписание сохранится без изменений. Этот тип расписания доступен для правки в «Доме с Алисой».</p>}
        {item && <p className="planning-route-note">Доставка · {deliveryLabels[item.delivery ?? "unknown"]}. Изменение доставки доступно в «Доме с Алисой».</p>}
        {!item && <>
          <fieldset className="planning-alice-reminders-destination">
            <legend>Куда напомнить</legend>
            <div className="planning-alice-reminders-presets">
              {([["station", "На Станцию"], ["phone", "На телефон"], ["both", "На оба"]] as const).map(([mode, label]) => (
                <button key={mode} type="button" className="planning-secondary-button" aria-pressed={delivery === mode}
                  disabled={mode !== "phone" && !voiceReady} onClick={() => setDelivery(mode)}>{label}</button>
              ))}
            </div>
          </fieldset>
          <p className="planning-route-note">{delivery === "phone"
            ? "Панель передаст Яндексу запрос на личный push. Доставка на телефон пока не подтверждена."
            : "Запись с озвучкой на Станции видна участникам дома."}</p>
        </>}
        {!writable && <p role="status" className="planning-route-note">Храним введённые данные. Сохранение временно недоступно.</p>}
        {error && <p role="alert">{error}</p>}
        <button type="submit" className="planning-primary-button" aria-disabled={!writable || undefined}
          disabled={saving || unconfirmed || !title.trim() || !Object.keys(draft).length}>
          {saving ? "Проверяем в Алисе…" : "Сохранить"}
        </button>
      </form>
    </PlanningSheet>
  );
}

function DeleteReminderDialog({ item, writable, onClose, onDelete }: {
  item: Reminder;
  writable: boolean;
  onClose: () => void;
  onDelete: () => Promise<void>;
}) {
  const pending = useRef(false);
  const [deleting, setDeleting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [unconfirmed, setUnconfirmed] = useState(false);
  const title = item.repeats ? "Удалить всю серию напоминаний?" : "Удалить напоминание?";

  async function remove() {
    if (!writable || pending.current || unconfirmed) return;
    pending.current = true;
    setDeleting(true);
    setError(null);
    try {
      await onDelete();
    } catch (reason) {
      const message = reason instanceof Error ? reason.message : writeErrors.unconfirmed;
      setUnconfirmed(message === writeErrors.unconfirmed);
      setError(message);
    } finally {
      pending.current = false;
      setDeleting(false);
    }
  }

  return (
    <PlanningSheet title={title} eyebrow="Алиса" testId="alice-reminder-delete"
      onClose={() => { if (!pending.current) onClose(); }}
      footer={<div className="calendar-detail__actions">
        <button type="button" className="planning-secondary-button" disabled={deleting} onClick={onClose}>Отмена</button>
        <button type="button" className="planning-primary-button" disabled={!writable || deleting || unconfirmed}
          onClick={() => void remove()}>{deleting ? "Проверяем в Алисе…" : "Подтвердить удаление"}</button>
      </div>}>
      <p>{item.title}</p>
      {!writable && <p role="status">Дождитесь обновления списка Алисы.</p>}
      {error && <p role="alert">{error}</p>}
    </PlanningSheet>
  );
}

function expiration(item: Reminder): number {
  if (item.repeats || !item.dueAt) return Infinity;
  const time = Date.parse(item.dueAt);
  return Number.isFinite(time) ? time : Infinity;
}

export function AliceRemindersSection() {
  const [list, setList] = useState<StationReminderList>();
  const [failedReads, setFailedReads] = useState(0);
  const readFailed = failedReads > 0;
  const [editor, setEditor] = useState<Reminder | "new" | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<Reminder | null>(null);
  const [now, setNow] = useState(Date.now);
  const { showNotice } = useNoticeCenter();
  const { guardMutation } = useInteractionLock();
  const { copy } = useInterfaceCopy();
  const readEpoch = useRef(0);
  const status = list?.status ?? "loading";
  const confirmed = Boolean(list?.observedAt);
  // Keep the last known source problem across failed transport reads.
  const sourceProblem = status === "stale" || status === "partial" ? status : null;
  const syncProblem = sourceProblem ?? (readFailed ? "connection" : null);
  // A single transport failure still blocks writes while a healthy list stays quiet.
  const isolatedFailure = syncProblem === "connection" && failedReads === 1;
  const delayedProblem = useOwnerWarningDwell(confirmed && !isolatedFailure ? syncProblem : null);
  const visibleProblem = confirmed ? delayedProblem : syncProblem;
  const label = visibleProblem
    ? visibleProblem === "connection" && !confirmed ? "Не удалось связаться с панелью" : syncText[visibleProblem]
    : status === "fresh" && list?.voiceTargetConfigured === false
      ? "Колонка для озвучивания не настроена"
      : syncProblem && confirmed ? "" : statusText[status];
  const writable = status === "fresh" && !readFailed;
  const activeItems = list?.items.filter((item) => expiration(item) > now) ?? [];
  const nextExpiration = activeItems.reduce((next, item) => Math.min(next, expiration(item)), Infinity);
  const showEmpty = Boolean(list && activeItems.length === 0 && (status === "fresh" || confirmed));

  useEffect(() => {
    if (!Number.isFinite(nextExpiration)) return;
    const delay = Math.min(2_147_483_647, Math.max(0, nextExpiration - Date.now()));
    const timer = window.setTimeout(() => setNow(Date.now()), delay);
    return () => window.clearTimeout(timer);
  }, [nextExpiration, now]);

  useEffect(() => {
    const controller = new AbortController();
    let timer: number | undefined;
    let inFlight = false;
    async function read() {
      if (inFlight) return;
      inFlight = true;
      window.clearTimeout(timer);
      const epoch = readEpoch.current;
      try {
        const response = await fetch("/api/v1/station/reminders", {
          cache: "no-store",
          signal: AbortSignal.any([controller.signal, AbortSignal.timeout(5_000)])
        });
        if (!response.ok && response.status !== 404) throw new Error("Could not read Alice reminders");
        const result: StationReminderList | null = response.status === 404 ? null : await response.json();
        if (!controller.signal.aborted && epoch === readEpoch.current) {
          const next = result ?? { status: "not_configured", observedAt: null, items: [] } as const;
          if (!Object.hasOwn(statusText, next.status) || !Array.isArray(next.items)) {
            throw new Error("Unexpected Alice reminder projection");
          }
          setList((previous) => {
            // The agent retains a checked list on source failure. Keep its
            // controls mounted for focus, with writes blocked while degraded.
            if ((next.status === "partial" || next.status === "stale")
              && next.observedAt && next.observedAt === previous?.observedAt) {
              return { ...next, canCreate: previous.canCreate, canReschedule: previous.canReschedule, canEdit: previous.canEdit, canDelete: previous.canDelete };
            }
            return next;
          });
          setNow(Date.now());
          if (next.status === "auth_required" || next.status === "not_configured") {
            setEditor(null);
            setDeleteTarget(null);
          }
          setFailedReads(0);
        }
      } catch {
        if (!controller.signal.aborted && epoch === readEpoch.current) {
          setFailedReads(count => Math.min(2, count + 1));
        }
      } finally {
        inFlight = false;
        if (!controller.signal.aborted) timer = window.setTimeout(read, 10_000);
      }
    }

    const onVisibilityChange = () => { if (!document.hidden) void read(); };
    document.addEventListener("visibilitychange", onVisibilityChange);
    void read();
    return () => {
      document.removeEventListener("visibilitychange", onVisibilityChange);
      controller.abort();
      window.clearTimeout(timer);
    };
  }, []);

  async function save(target: Reminder | "new", draft: ReminderDraft, deleting = false) {
    if (!guardMutation()) throw new Error("Панель заблокирована.");
    const editing = target !== "new";
    if (!writable || !(deleting ? list?.canDelete : editing ? (list?.canEdit ?? list?.canReschedule) : list?.canCreate)) throw new Error(writeErrors.source_unavailable);
    const endpoint = "/api/v1/station/reminders";
    const base = { attemptId: crypto.randomUUID() };
    readEpoch.current += 1;
    try {
      const response = await fetch(editing ? `${endpoint}/${target.id}` : endpoint, {
        method: deleting ? "DELETE" : editing ? "PATCH" : "POST",
        headers: { "Content-Type": "application/json", "X-Panel-Intent": "station-reminders" },
        body: JSON.stringify(editing ? { ...base, ...(deleting ? {} : draft), expectedVersion: target.version } : { ...base, ...draft })
      });
      const result = await response.json();
      if (!response.ok) {
        const detail = typeof result.detail === "string" ? result.detail : "";
        throw new Error(writeErrors[detail] ?? "Алиса не приняла изменение. Сверьтесь со списком.");
      }
      setList(result as StationReminderList);
      setFailedReads(0);
      showNotice({
        id: "station-reminders-saved",
        severity: "success",
        title: deleting ? "Запись удалена из Алисы." : editing ? "Напоминание обновилось в Алисе." : "Напоминание добавлено в Алису.",
        detail: "Изменение подтверждено повторным чтением."
      });
      if (deleting) setDeleteTarget(null);
      else setEditor(null);
    } catch (error) {
      if (error instanceof TypeError || error instanceof SyntaxError) throw new Error(writeErrors.unconfirmed);
      throw error;
    } finally {
      readEpoch.current += 1;
    }
  }

  return (
    <div className="planning-route-page" data-testid="route-reminders">
      <RouteHeader title={copy(pageTitleField("reminders"))} description="" />
      <section className="planning-card planning-alice-reminders" aria-labelledby="alice-reminders-title"
        data-testid="alice-reminders" data-status={readFailed ? "transport_error" : status}>
        <div className="planning-alice-reminders-heading">
          <h2 id="alice-reminders-title">Напоминания Алисы</h2>
          {list?.canCreate && (
            <button className="planning-primary-button" type="button" aria-disabled={!writable || undefined}
              onClick={() => { if (writable) setEditor("new"); }}>Добавить</button>
          )}
        </div>
        <div className="planning-route-note planning-alice-reminders-sync">
          <span role="status" aria-atomic="true">{label}</span>
          {visibleProblem && list?.observedAt && (
            <span>Проверено <time dateTime={list.observedAt}>{dateTime.format(new Date(list.observedAt))}</time></span>
          )}
        </div>
        {showEmpty && <p data-testid="alice-reminders-empty">
          {!visibleProblem && confirmed ? "Активных напоминаний Алисы нет." : "В последнем списке напоминаний не было."}
        </p>}
        {activeItems.length > 0 && (
          <ul className="planning-route-list">
            {activeItems.map((item) => (
              <li key={item.id} className="planning-route-row reminder-route-row">
                <div className="planning-route-row__main">
                  <span className="planning-route-row__eyebrow">
                    {item.dueAt ? <><time dateTime={item.dueAt}>{dateTime.format(new Date(item.dueAt))}</time> · МСК</> : "Ближайшее время неизвестно"}
                    {item.repeats && " · Повторяется"}
                  </span>
                  <strong>{item.title}</strong>
                </div>
                <div className="planning-alice-reminder-actions">
                  {(list?.canEdit ?? list?.canReschedule) && item.version && (
                    <button type="button" className="planning-secondary-button" disabled={!writable}
                      onClick={() => setEditor(item)}>{item.repeats ? "Изменить серию" : "Изменить"}</button>
                  )}
                  {list?.canDelete && item.version && (
                    <button type="button" className="planning-secondary-button" disabled={!writable}
                      onClick={() => setDeleteTarget(item)}>{item.repeats ? "Удалить серию" : "Удалить"}</button>
                  )}
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>
      {editor && <ReminderEditor item={editor === "new" ? null : editor}
        writable={writable && Boolean(editor === "new" ? list?.canCreate : list?.canEdit ?? list?.canReschedule)}
        voiceReady={list?.voiceTargetConfigured !== false}
        onClose={() => setEditor(null)} onSave={(draft) => save(editor, draft)} />}
      {deleteTarget && <DeleteReminderDialog item={deleteTarget}
        writable={writable && Boolean(list?.canDelete)}
        onClose={() => setDeleteTarget(null)} onDelete={() => save(deleteTarget, {}, true)} />}
    </div>
  );
}
