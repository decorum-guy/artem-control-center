import type { PlanningCalendarEvent } from "@artem/contracts";
import { calendarDayRangeUtc, DEFAULT_PLANNING_TIME_ZONE } from "./calendarRange";

export const CALENDAR_HOUR_HEIGHT = 76;
export const CALENDAR_MIN_EVENT_HEIGHT = 58;
const HOUR_MS = 60 * 60 * 1000;

const timeFormat = new Intl.DateTimeFormat("ru-RU", {
  timeZone: DEFAULT_PLANNING_TIME_ZONE, hour: "2-digit", minute: "2-digit", hourCycle: "h23"
});

export interface CalendarDaySlot {
  event: PlanningCalendarEvent;
  top: number;
  height: number;
  durationHeight: number;
  label: string;
  lane: number;
  lanes: number;
}

export function calendarDayGrid(date: string, events: readonly PlanningCalendarEvent[]) {
  const { fromUtc, toUtc } = calendarDayRangeUtc(date);
  const start = Date.parse(fromUtc);
  const end = Date.parse(toUtc);
  const position = (instant: number) => (instant - start) / HOUR_MS * CALENDAR_HOUR_HEIGHT;
  const height = position(end);
  const hours = Array.from({ length: Math.ceil((end - start) / HOUR_MS) }, (_, index) => ({
    top: index * CALENDAR_HOUR_HEIGHT,
    label: timeFormat.format(start + index * HOUR_MS)
  }));
  hours.push({ top: height, label: "24:00" });

  const timed = events.flatMap((event) => {
    if (event.allDay || !event.startAtUtc || !event.endAtUtc) return [];
    const from = Math.max(start, Date.parse(event.startAtUtc));
    const to = Math.min(end, Date.parse(event.endAtUtc));
    if (!(to > from)) return [];
    const top = position(from);
    const durationHeight = position(to) - top;
    return [{
      event, top, durationHeight, height: Math.max(CALENDAR_MIN_EVENT_HEIGHT, durationHeight),
      label: `${timeFormat.format(from)}–${to === end ? "24:00" : timeFormat.format(to)}`
    }];
  }).sort((a, b) => a.top - b.top || b.durationHeight - a.durationHeight || a.event.id.localeCompare(b.event.id));

  const slots: CalendarDaySlot[] = [];
  let laneEnds: number[] = [];
  let groupStart = 0;
  let groupEnd = 0;
  let maxLanes = 1;

  function finishGroup() {
    for (let index = groupStart; index < slots.length; index += 1) slots[index].lanes = laneEnds.length;
    maxLanes = Math.max(maxLanes, laneEnds.length);
    groupStart = slots.length;
    laneEnds = [];
  }

  for (const slot of timed) {
    if (slot.top >= groupEnd) finishGroup();
    const available = laneEnds.findIndex((laneEnd) => laneEnd <= slot.top);
    const lane = available === -1 ? laneEnds.length : available;
    laneEnds[lane] = slot.top + slot.height;
    groupEnd = Math.max(groupEnd, laneEnds[lane]);
    slots.push({ ...slot, lane, lanes: 1 });
  }
  finishGroup();

  return {
    height, hours, slots, maxLanes,
    nowPosition: (now: Date) => now.getTime() >= start && now.getTime() < end ? position(now.getTime()) : null
  };
}
