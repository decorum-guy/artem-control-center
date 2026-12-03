import { expect, test, type Page } from "@playwright/test";
import type { CurrentLikes } from "../../apps/dashboard/src/features/music/currentLikes";
import type { MusicProjection } from "../../apps/dashboard/src/features/music/musicSaveApi";
import { unlockTouchLockIfNeeded } from "./touch-lock-test-helpers";

// Controlled API responses only. These tests do not contact accounts or a speaker.
async function likesFixture(page: Page) {
  await page.emulateMedia({ reducedMotion: "reduce" });
  const observedAt = new Date().toISOString();
  const state = {
    trackId: "123", title: "Тестовая композиция с очень длинным названием и уточнением версии записи",
    likesStatus: 200,
    likes: { trackId: "123", generation: "synthetic-account-one", yandex: { state: "liked", checkedAt: observedAt },
      youtube: { state: "not_liked", checkedAt: observedAt } } as CurrentLikes,
    operation: null as MusicProjection["operation"],
    startResult: "no_match", likeRequests: [] as unknown[],
    chooseRequests: [] as unknown[], unexpectedWrites: [] as string[]
  };
  const projection = (): MusicProjection => ({ connection: "ready", channel: "Synthetic channel", destination: "LM",
    canStart: true, canChoose: true, busyEvents: 0, operation: state.operation });
  await page.addInitScript(() => {
    localStorage.setItem("artem-control-center.accent", "rose");
    class FixtureEvents extends EventTarget {
      constructor() { super(); queueMicrotask(() => this.dispatchEvent(new Event("connected"))); }
      close() { /* no device event subscription in this fixture */ }
    }
    Object.defineProperty(window, "EventSource", { value: FixtureEvents });
  });
  await page.route("**/api/**", route => {
    if (new URL(route.request().url()).pathname === "/api/v1/system/runtime/kiosk-presence") return route.fulfill({ status: 204 });
    if (route.request().method() !== "GET") {
      state.unexpectedWrites.push(new URL(route.request().url()).pathname);
      return route.fulfill({ status: 405, json: { detail: "controlled_fixture_only" } });
    }
    return route.fallback();
  });
  await page.route("**/api/v1/station-playback", route => route.fulfill({ json: {
    status: "playing", title: state.title, artist: "Тестовый исполнитель с длинным именем", trackId: state.trackId,
    volume: .3, observedAt: new Date().toISOString(), coverPath: null
  } }));
  await page.route("**/api/v1/actions/station/availability", route => route.fulfill({ json: {
    schemaVersion: 1, actions: Object.fromEntries(["play", "pause", "previous", "next", "volume_down", "volume_up", "like"]
      .map(action => [`media.alice.${action}`, { allowed: true, availability: "allowed", gateEnabled: true,
        integrationAvailable: true, busy: false }]))
  } }));
  await page.route("**/api/v1/station/playlist", route => route.fulfill({ json: null }));
  await page.route("**/api/v1/station/music-save", route => route.fulfill({ json: projection() }));
  await page.route("**/api/v1/station/music-save/start", route => {
    state.likeRequests.push(route.request().postDataJSON());
    state.operation = { id: "synthetic-manual-one", origin: "manual", trackId: state.trackId, title: state.title,
      status: state.startResult, destinations: ["youtube"], providerResults: { youtube: state.startResult }, options: [] };
    return route.fulfill({ json: projection() });
  });
  await page.route("**/api/v1/station/music-save/choose", route => {
    const body = route.request().postDataJSON();
    state.chooseRequests.push(body);
    state.operation = body.stage === "choose_source"
      ? { ...state.operation!, trackId: state.trackId, status: "choose_version", title: state.title,
        options: [{ id: "recording-one", title: "Тестовая запись YouTube", artist: "Тестовый исполнитель" }] }
      : { ...state.operation!, status: "liked_all", options: [], providerResults: { yandex: "liked", youtube: "in_music" } };
    return route.fulfill({ json: projection() });
  });
  await page.route("**/api/v1/music/**", route => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/current-likes")) return route.fulfill({ status: state.likesStatus, json: state.likes });
    if (path.endsWith("/like-current")) {
      state.likeRequests.push(route.request().postDataJSON());
      return route.fulfill({ json: { status: "already_liked" } });
    }
    if (path.endsWith("/status")) return route.fulfill({ json: { generation: "c".repeat(32), status: "ready", canPlay: true } });
    const yandex = path.includes("/yandex/");
    return route.fulfill({ json: { generation: "c".repeat(32), items: path.endsWith("/catalog")
      ? [{ key: yandex ? "likes" : "LM", title: yandex ? "Мне нравится" : "Liked", kind: "liked", count: 1, cover: null }]
      : [{ key: "a".repeat(32), trackId: "123", title: "Тестовая композиция", artist: "Тестовый исполнитель",
        album: "Тестовый альбом", duration: 180, playable: true, cover: null }], next: null, observedAt } });
  });
  return state;
}

const player = (page: Page) => page.getByRole("region", { name: "Плеер Яндекс Станции", exact: true });
const heart = (page: Page, provider: "yandex" | "youtube") => player(page).locator(`.music-like-button[data-provider=${provider}]`);
const wake = (page: Page) => page.evaluate(() => document.dispatchEvent(new Event("visibilitychange")));

test("independent known likes refresh after a voice result, with honest error and account states", async ({ page }) => {
  const fixture = await likesFixture(page);
  await page.goto("/music");
  await expect(player(page)).toBeVisible();
  await unlockTouchLockIfNeeded(page);
  await expect(heart(page, "yandex")).toHaveAttribute("aria-pressed", "true");
  await expect(heart(page, "youtube")).toHaveAttribute("aria-pressed", "false");
  await expect(heart(page, "yandex").locator("svg")).toHaveAttribute("fill", "currentColor");
  await expect(heart(page, "youtube").locator("svg")).toHaveAttribute("fill", "none");

  // A voice/external operation changes both provider state and the visible outcome.
  fixture.likes.youtube.state = "liked";
  fixture.operation = { id: "synthetic-voice-one", trackId: "123", origin: "voice", destinations: ["yandex", "youtube"],
    status: "liked_all", title: fixture.title, options: [], providerResults: { yandex: "already_liked", youtube: "in_music" } };
  await expect(heart(page, "youtube")).toHaveAttribute("aria-pressed", "true", { timeout: 7000 });
  await expect(player(page).getByRole("status")).toContainText("В Яндексе лайк уже был поставлен. В YouTube лайк подтверждён.");
  expect(fixture.likeRequests).toEqual([]);

  fixture.likes.yandex = { ...fixture.likes.yandex, state: "checking", lastKnown: "liked" };
  await wake(page);
  await expect(heart(page, "yandex")).toHaveAttribute("title", /Ранее лайк подтверждён · обновляем/);
  await expect(heart(page, "yandex").locator("svg")).toHaveAttribute("fill", "currentColor");
  fixture.likesStatus = 503;
  await wake(page);
  await expect(heart(page, "yandex")).toHaveAttribute("aria-pressed", "true");
  await expect(heart(page, "yandex")).toHaveAttribute("title", /Ранее лайк подтверждён · сейчас не удалось проверить/);
  await expect(heart(page, "youtube")).toHaveAttribute("data-like-state", "liked");

  fixture.likesStatus = 200;
  fixture.likes = { ...fixture.likes, generation: "synthetic-account-two", yandex: { state: "not_liked", checkedAt: null },
    youtube: { state: "auth_required", checkedAt: null } };
  await wake(page);
  await expect(heart(page, "yandex")).toHaveAttribute("aria-pressed", "false");
  await expect(heart(page, "youtube")).toHaveAttribute("aria-pressed", "mixed");
  await expect(heart(page, "youtube")).toHaveAttribute("title", /Нужно подключить аккаунт/);
  expect(fixture.unexpectedWrites).toEqual([]);
});

test("manual no-match and partial voice result are explicit without shifting the libraries", async ({ page }) => {
  const fixture = await likesFixture(page);
  await page.goto("/music");
  await expect(player(page)).toBeVisible();
  await unlockTouchLockIfNeeded(page);
  await expect(heart(page, "youtube")).toBeEnabled();
  await page.evaluate(() => document.fonts.ready);
  const libraries = page.locator(".music-page__libraries");
  const before = await libraries.boundingBox();
  await heart(page, "youtube").click();
  await expect(player(page).getByRole("status")).toHaveText("В YouTube не найдена подходящая запись.");
  expect(fixture.likeRequests).toEqual([{ trackId: "123" }]);
  expect((await libraries.boundingBox())!.y).toBeCloseTo(before!.y, 1);
  await expect(heart(page, "youtube")).toHaveAttribute("aria-pressed", "false");

  fixture.operation = { id: "synthetic-voice-partial", trackId: "123", origin: "voice", title: fixture.title,
    destinations: ["yandex", "youtube"], status: "partial", options: [], providerResults: { yandex: "liked", youtube: "no_match" } };
  await expect(player(page).getByRole("status")).toHaveText("В Яндексе лайк подтверждён. В YouTube не найдена подходящая запись.", { timeout: 7000 });
  expect((await libraries.boundingBox())!.y).toBeCloseTo(before!.y, 1);
  expect(fixture.unexpectedWrites).toEqual([]);
});

test("a voice source and recording choice preserve the pinned operation", async ({ page }) => {
  const fixture = await likesFixture(page);
  fixture.operation = { id: "synthetic-voice-choice", trackId: null, origin: "voice", title: null,
    destinations: ["yandex", "youtube"], status: "choose_source", options: [{ id: "source-one", title: "Тестовая исходная песня" }] };
  await page.goto("/music");
  await expect(player(page)).toBeVisible();
  await unlockTouchLockIfNeeded(page);
  await player(page).getByRole("button", { name: "Выбрать запись", exact: true }).click();
  const sheet = page.getByTestId("music-save-choice");
  await sheet.getByRole("button", { name: "Тестовая исходная песня", exact: true }).click();
  await expect(sheet).toContainText("Выберите запись");
  await sheet.getByRole("button", { name: /Тестовая запись YouTube/ }).click();
  await expect(sheet).toHaveCount(0);
  await expect(player(page).getByRole("status")).toHaveText("В Яндексе лайк подтверждён. В YouTube лайк подтверждён.");
  expect(fixture.chooseRequests).toEqual([
    { operationId: "synthetic-voice-choice", stage: "choose_source", choiceId: "source-one" },
    { operationId: "synthetic-voice-choice", stage: "choose_version", choiceId: "recording-one" }
  ]);
  expect(fixture.unexpectedWrites).toEqual([]);
});

for (const viewport of [{ width: 1280, height: 720 }, { width: 720, height: 1280 }]) {
  for (const theme of ["night", "day"]) {
    test(`all seven controls fit one touch row in ${theme} at ${viewport.width}x${viewport.height}`, async ({ page }, testInfo) => {
      test.skip(process.env.VITE_V3_VISUAL_SKIN !== "true", "V3 skin profile required");
      const fixture = await likesFixture(page);
      await page.setViewportSize(viewport);
      await page.emulateMedia({ reducedMotion: "reduce" });
      await page.goto(`/music?theme=${theme}&motion=reduced`);
      await expect(player(page)).toBeVisible();
      await unlockTouchLockIfNeeded(page);
      await expect(heart(page, "yandex")).toHaveAttribute("aria-pressed", "true");
      await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
      await page.evaluate(() => document.fonts.ready);
      const geometry = await player(page).evaluate(node => {
        const bounds = node.getBoundingClientRect();
        const controls = node.querySelector<HTMLElement>(".music-mini__controls")!;
        return { left: bounds.left, right: bounds.right, overflow: controls.scrollWidth - controls.clientWidth,
          pageOverflow: document.documentElement.scrollWidth - document.documentElement.clientWidth,
          buttons: Array.from(controls.querySelectorAll("button")).map(button => {
            const box = button.getBoundingClientRect();
            return { x: box.x, y: box.y, right: box.right, width: box.width, height: box.height };
          }) };
      });
      expect(geometry.buttons).toHaveLength(7);
      expect(new Set(geometry.buttons.map(button => button.y)).size).toBe(1);
      expect(geometry.overflow).toBeLessThanOrEqual(1);
      expect(geometry.pageOverflow).toBeLessThanOrEqual(1);
      for (const button of geometry.buttons) {
        expect(button.width).toBeGreaterThanOrEqual(48);
        expect(button.height).toBeGreaterThanOrEqual(48);
        expect(button.x).toBeGreaterThanOrEqual(geometry.left);
        expect(button.right).toBeLessThanOrEqual(geometry.right);
      }
      await page.screenshot({ path: testInfo.outputPath(`synthetic-music-likes-${theme}-${viewport.width}.png`) });
      expect(fixture.unexpectedWrites).toEqual([]);
    });
  }
}

test("overview split heart opens beside its anchor and preserves each rating", async ({ page }) => {
  test.skip(process.env.VITE_OVERVIEW_V2_ENABLED !== "true", "Overview V2");
  const fixture = await likesFixture(page);
  await page.route(/\/api\/v1\/snapshot(?:\?|$)/, async route => {
    const response = await route.fetch();
    const snapshot = await response.json();
    await route.fulfill({ json: { ...snapshot, stationPlayback: { status: "playing", coverPath: null, trackId: "123",
      title: fixture.title, artist: "Тестовый исполнитель", observedAt: new Date().toISOString(), volume: .3 } } });
  });
  await page.goto("/overview?motion=reduced");
  await unlockTouchLockIfNeeded(page);
  const trigger = page.getByTestId("station-likes");
  for (const [ya, yt] of [["liked","not_liked"],["liked","liked"],["not_liked","liked"],["not_liked","not_liked"],["checking","unavailable"]] as const) {
    fixture.likes.yandex.state = ya;
    fixture.likes.youtube.state = yt;
    await wake(page);
    await expect(trigger.locator('[data-provider="yandex"]')).toHaveAttribute("data-like-state", ya);
    await expect(trigger.locator('[data-provider="youtube"]')).toHaveAttribute("data-like-state", yt);
  }
  fixture.likes.yandex = { ...fixture.likes.yandex, state: "checking", lastKnown: "liked" };
  fixture.likes.youtube = { ...fixture.likes.youtube, state: "unavailable", lastKnown: "not_liked" };
  await wake(page);
  await expect(trigger).toHaveAttribute("aria-label", /Ранее лайк подтверждён · обновляем/);
  await expect(trigger.locator('[data-provider="yandex"] path')).toHaveAttribute("fill", "currentColor");
  await expect(trigger.locator('[data-provider="youtube"] path')).toHaveAttribute("fill", "none");
  for (const [width, height] of [[1280,720],[720,1280]]) {
    await page.setViewportSize({width,height});
    await trigger.scrollIntoViewIfNeeded();
    await trigger.click();
    const popup = page.getByTestId("station-likes-dialog");
    await expect(popup).toBeVisible();
    await expect(trigger).toHaveAttribute("aria-expanded", "true");
    const box = (await popup.boundingBox())!;
    const anchor = (await trigger.boundingBox())!;
    expect(anchor.width).toBeGreaterThanOrEqual(48);
    expect(anchor.height).toBeGreaterThanOrEqual(48);
    expect(box.x).toBeGreaterThanOrEqual(0);
    expect(box.y).toBeGreaterThanOrEqual(0);
    expect(box.x+box.width).toBeLessThanOrEqual(width);
    expect(box.y+box.height).toBeLessThanOrEqual(height);
    expect(Math.abs(box.x+box.width-(anchor.x+anchor.width))).toBeLessThan(305);
    await expect(popup.locator(".track-like-targets button")).toHaveCount(2);
    await expect(popup).toContainText("Поставить лайк");
    await expect(popup).toContainText("Ранее лайка не было · сейчас не удалось проверить");
    await expect(popup.locator("time").first()).toHaveAttribute("datetime", fixture.likes.yandex.checkedAt!);
    await page.keyboard.press("Escape");
    await expect(popup).toHaveCount(0);
    await expect(trigger).toBeFocused();
  }
  expect(fixture.likeRequests).toEqual([]);
  expect(fixture.unexpectedWrites).toEqual([]);
});
