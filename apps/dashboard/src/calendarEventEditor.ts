import type { PlanningCalendarEvent } from "@artem/contracts";
import { addCalendarDays, DEFAULT_PLANNING_TIME_ZONE } from "./calendarRange";
import { localDateTimeForUtc, reminderUtcFromLocal } from "./reminderMutationBody";
import type { EventMutationBody } from "./eventMutationBody";

/** UI-only destination. #105 can supply provider-capable calendars without changing the form. */
export interface CalendarEditorDestination {
  id: string;
  label: string;
  color: string;
  writable: boolean;
  providerKind: "local" | "icloud";
}

export interface CalendarEventEditorState {
  destinationId: string;
  title: string;
  notes: string;
  location: string;
  allDay: boolean;
  timezone: string;
  startDate: string;
  endDate: string; // inclusive in the editor; the API uses an exclusive end
  startTime: string;
  endTime: string;
  durationMinutes: number | null;
}

export const calendarDurationPresets = [15, 30, 60, 120] as const;

function validDate(value: string): boolean {
  try { return addCalendarDays(value, 0) === value; } catch { return false; }
}

function editorStartUtc(state: CalendarEventEditorState, originalStartUtc?: string | null): string | null {
  if (originalStartUtc) {
    const local = localDateTimeForUtc(originalStartUtc, state.timezone);
    if (local.date === state.startDate && local.time === state.startTime) return originalStartUtc;
  }
  return reminderUtcFromLocal(state.startDate, state.startTime, state.timezone);
}

function endUtcAfterDuration(startUtc: string, minutes: number): string {
  return new Date(Date.parse(startUtc) + minutes * 60_000).toISOString().replace(/\.000Z$/, "Z");
}

export function initialCalendarEventEditorState(
  selectedDate: string,
  destinationId: string,
  event: PlanningCalendarEvent | null = null
): CalendarEventEditorState {
  if (!event) return {
    destinationId, title: "", notes: "", location: "", allDay: false,
    timezone: DEFAULT_PLANNING_TIME_ZONE, startDate: selectedDate, endDate: selectedDate,
    startTime: "09:00", endTime: "10:00", durationMinutes: 60
  };
  const start = event.startAtUtc ? localDateTimeForUtc(event.startAtUtc, event.timezone) : null;
  const end = event.endAtUtc ? localDateTimeForUtc(event.endAtUtc, event.timezone) : null;
  return {
    destinationId, title: event.title, notes: event.notes ?? "", location: event.location ?? "",
    allDay: event.allDay, timezone: event.timezone,
    startDate: event.allDay ? (event.startDate ?? selectedDate) : (start?.date ?? selectedDate),
    endDate: event.allDay ? addCalendarDays(event.endDateExclusive ?? addCalendarDays(selectedDate, 1), -1) : (end?.date ?? selectedDate),
    startTime: start?.time ?? "09:00", endTime: end?.time ?? "10:00", durationMinutes: null
  };
}

export function calendarEditorWithStart(
  state: CalendarEventEditorState,
  patch: Pick<CalendarEventEditorState, "startDate"> | Pick<CalendarEventEditorState, "startTime">,
  originalStartUtc?: string | null
): CalendarEventEditorState {
  const next = { ...state, ...patch };
  if (next.allDay) return { ...next, endDate: next.endDate < next.startDate ? next.startDate : next.endDate };
  return next.durationMinutes === null ? next : calendarEditorWithDuration(next, next.durationMinutes, originalStartUtc);
}

export function calendarEditorWithDuration(
  state: CalendarEventEditorState, minutes: number, originalStartUtc?: string | null
): CalendarEventEditorState {
  const next = { ...state, durationMinutes: minutes };
  const start = editorStartUtc(state, originalStartUtc);
  if (!start) return next;
  const end = localDateTimeForUtc(endUtcAfterDuration(start, minutes), state.timezone);
  return { ...next, endDate: end.date, endTime: end.time };
}

export function calendarEditorFromParsedBody(state: CalendarEventEditorState, body: EventMutationBody): CalendarEventEditorState {
  if (body.all_day) return {
    ...state, title: body.title ?? state.title, notes: body.notes ?? state.notes,
    location: body.location ?? state.location, allDay: true,
    timezone: body.timezone ?? state.timezone,
    startDate: body.start_date ?? state.startDate,
    endDate: body.end_date_exclusive ? addCalendarDays(body.end_date_exclusive, -1) : state.endDate,
    durationMinutes: null
  };
  const timezone = body.timezone ?? state.timezone;
  const start = body.start_at_utc ? localDateTimeForUtc(body.start_at_utc, timezone) : null;
  const end = body.end_at_utc ? localDateTimeForUtc(body.end_at_utc, timezone) : null;
  return {
    ...state, title: body.title ?? state.title, notes: body.notes ?? state.notes,
    location: body.location ?? state.location, allDay: false, timezone,
    startDate: start?.date ?? state.startDate, startTime: start?.time ?? state.startTime,
    endDate: end?.date ?? state.endDate, endTime: end?.time ?? state.endTime,
    durationMinutes: null
  };
}

type EventTiming = Pick<PlanningCalendarEvent, "startAtUtc" | "endAtUtc">;

export function calendarEventBodyFromEditor(
  state: CalendarEventEditorState, precise?: Partial<EventTiming>
): { body: EventMutationBody | null; error: string | null } {
  const title = state.title.trim();
  if (!title || title.length > 500) return { body: null, error: "Укажите название до 500 символов." };
  if (state.notes.length > 4000 || state.location.length > 1000) return { body: null, error: "Сократите заметки или место." };
  if (!validDate(state.startDate) || !validDate(state.endDate) || state.endDate < state.startDate) {
    return { body: null, error: "Проверьте даты начала и конца." };
  }
  const shared = {
    title, notes: state.notes.trim() || null, location: state.location.trim() || null,
    all_day: state.allDay, timezone: state.timezone
  };
  if (state.allDay) return {
    body: { ...shared, start_date: state.startDate, end_date_exclusive: addCalendarDays(state.endDate, 1), start_at_utc: null, end_at_utc: null },
    error: null
  };
  const start = editorStartUtc(state, precise?.startAtUtc);
  const end = start && state.durationMinutes !== null
    ? endUtcAfterDuration(start, state.durationMinutes)
    : precise?.endAtUtc ?? reminderUtcFromLocal(state.endDate, state.endTime, state.timezone);
  if (!start || !end) return { body: null, error: "Это время неоднозначно или недоступно в выбранном часовом поясе." };
  if (Date.parse(end) <= Date.parse(start)) return { body: null, error: "Конец должен быть позже начала." };
  return {
    body: { ...shared, start_at_utc: start, end_at_utc: end, start_date: null, end_date_exclusive: null },
    error: null
  };
}

/** Compare editor controls before conversion so untouched times retain seconds and DST identity. */
export function calendarEventPatchFromEditor(
  initial: CalendarEventEditorState, state: CalendarEventEditorState, original: EventTiming | null = null
): ReturnType<typeof calendarEventBodyFromEditor> {
  const body: EventMutationBody = {};
  if (state.title !== initial.title) {
    const title = state.title.trim();
    if (!title || title.length > 500) return { body: null, error: "Укажите название до 500 символов." };
    body.title = title;
  }
  for (const field of ["notes", "location"] as const) {
    if (state[field] === initial[field]) continue;
    if (state[field].length > (field === "notes" ? 4000 : 1000)) {
      return { body: null, error: "Сократите заметки или место." };
    }
    body[field] = state[field].trim() || null;
  }
  const shapeChanged = state.allDay !== initial.allDay;
  const zoneChanged = state.timezone !== initial.timezone;
  const startChanged = state.startDate !== initial.startDate || (!state.allDay && state.startTime !== initial.startTime);
  const durationSelected = !state.allDay && state.durationMinutes !== null;
  const endChanged = state.endDate !== initial.endDate || (!state.allDay && (state.endTime !== initial.endTime || durationSelected));
  if (shapeChanged || zoneChanged || startChanged || endChanged) {
    const precise = !shapeChanged && !zoneChanged ? {
      startAtUtc: startChanged ? null : original?.startAtUtc,
      endAtUtc: endChanged ? null : original?.endAtUtc,
    } : undefined;
    const timing = calendarEventBodyFromEditor(state, precise);
    if (!timing.body) return timing;
    if (shapeChanged) body.all_day = state.allDay;
    if (zoneChanged) body.timezone = state.timezone;
    if (startChanged || shapeChanged || zoneChanged) {
      if (state.allDay) body.start_date = timing.body.start_date;
      else body.start_at_utc = timing.body.start_at_utc;
    }
    if (endChanged || shapeChanged || zoneChanged) {
      if (state.allDay) body.end_date_exclusive = timing.body.end_date_exclusive;
      else body.end_at_utc = timing.body.end_at_utc;
    }
  }
  return { body: Object.keys(body).length ? body : null, error: null };
}
