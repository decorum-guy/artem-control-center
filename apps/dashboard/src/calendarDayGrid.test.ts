import { describe, expect, it } from "vitest";
import type { PlanningCalendarEvent } from "@artem/contracts";
import { CALENDAR_HOUR_HEIGHT as hour, CALENDAR_MIN_EVENT_HEIGHT, calendarDayGrid } from "./calendarDayGrid";

const date = "2026-11-30";
function event(id: string, startAtUtc: string, endAtUtc: string): PlanningCalendarEvent {
  return {
    id, startAtUtc, endAtUtc, allDay: false, timezone: "UTC", title: id, version: 1,
    source: "calendar-provider", sourceLabel: "Fixture", notes: null, location: null,
    localOnlyMutable: false, syncState: "synced", startDate: null, endDateExclusive: null,
    deletedAt: null, createdAt: startAtUtc, updatedAt: startAtUtc
  };
}

describe("calendar day grid", () => {
  it("lays out Moscow midnight to midnight, including empty hours and a current-time position", () => {
    const grid = calendarDayGrid(date, []);
    expect(grid.hours).toHaveLength(25);
    expect(grid.hours[0]).toEqual({ top: 0, label: "00:00" });
    expect(grid.hours.at(-1)).toEqual({ top: 24 * hour, label: "24:00" });
    expect(grid.nowPosition(new Date("2026-11-30T09:30:00Z"))).toBe(12.5 * hour);
    expect(grid.nowPosition(new Date("2026-11-30T21:00:00Z"))).toBeNull();
  });

  it("clips overnight events at Moscow day boundaries even when the event uses another timezone", () => {
    const grid = calendarDayGrid(date, [
      event("early", "2026-11-29T20:30:00Z", "2026-11-29T22:30:00Z"),
      event("late", "2026-11-30T20:30:00Z", "2026-11-30T23:15:00Z"),
      event("tomorrow", "2026-11-30T21:00:00Z", "2026-11-30T22:00:00Z")
    ]);
    expect(grid.slots).toMatchObject([
      { label: "00:00–01:30", top: 0, height: 1.5 * hour },
      { label: "23:30–24:00", top: 23.5 * hour, height: CALENDAR_MIN_EVENT_HEIGHT, durationHeight: .5 * hour }
    ]);
  });

  it("puts overlaps and nearby short hit targets in different lanes and restores full width after the group", () => {
    const clock = (value: string) => `${date}T${value}:00Z`;
    const grid = calendarDayGrid(date, [
      event("a", clock("10:00"), clock("10:10")),
      event("b", clock("10:05"), clock("11:00")),
      event("c", clock("10:15"), clock("11:20")),
      event("d", clock("11:20"), clock("12:20"))
    ]);
    expect(grid.maxLanes).toBe(3);
    expect(grid.slots.map(({ lane, lanes }) => [lane, lanes])).toEqual([[0, 3], [1, 3], [2, 3], [0, 1]]);
    expect(grid.slots[0].height).toBe(CALENDAR_MIN_EVENT_HEIGHT);
    expect(grid.slots[0].durationHeight).toBeCloseTo(hour / 6);
  });
});
