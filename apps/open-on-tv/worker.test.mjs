import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";

const manifest = JSON.parse(readFileSync(new URL("./extension/manifest.json", import.meta.url), "utf8"));

function browser(reply = async () => ({status: "app-open"})) {
  const calls = [], badges = [], titles = [], events = {}, menus = [];
  const register = name => ({addListener(fn) { events[name] = fn; }});
  const chrome = {
    runtime: {
      getManifest: () => structuredClone(manifest),
      onInstalled: register("install"),
      sendNativeMessage(host, data) {
        assert.equal(host, "com.artem.open_on_tv");
        calls.push(structuredClone(data));
        return reply();
      }
    },
    contextMenus: {
      create(data) {
        menus.push(structuredClone(data));
        if (data.contexts.includes("link")) events.menu = structuredClone(data);
      },
      onClicked: register("link")
    },
    action: {
      onClicked: register("click"), setBadgeBackgroundColor() {}, setTitle({ title }) { titles.push(title); },
      setBadgeText({ text }) { badges.push(text); }
    }
  };
  vm.runInNewContext(readFileSync(new URL("./extension/worker.js", import.meta.url), "utf8"), { chrome, URL });
  events.install();
  return { calls, badges, titles, events, menus };
}

const tab = { id: 8, url: "https://example.org/page", title: "private" };
const linkUrl = "https://example.com/watch?a=3&b=%23#fragment";

test("toolbar help stays visible after sending and reading it cannot send anything", async () => {
  const { calls, menus, events, titles } = browser();
  assert.equal(new Set(menus.map(m => m.id)).size, menus.length);
  assert.equal(menus.filter(m => m.contexts.includes("link")).length, 1);
  const help = menus.filter(m => m.parentId === "alice-playback");
  assert.equal(help.filter(m => m.title?.startsWith("«Алиса")).length, 12);
  for (const item of help) {
    assert.deepEqual(item.contexts, ["action"]);
    assert.equal(item.enabled, false);
    await events.link({menuItemId: item.id, linkUrl}, tab);
  }
  assert.deepEqual(calls, []);
  await events.click(tab);
  for (const hint of [manifest.action.default_title, titles.at(-1)]) {
    assert.match(hint, /Алиса, смотрим дальше/);
    assert.match(hint, /Алиса, стоп-кадр/);
  }
});

test("YouTube uses the selected video only and avoids browser-specific advice", async () => {
  const { calls, events, titles, badges } = browser(async () => ({status: "sent"}));
  const url = "https://www.youtube.com/watch?v=abcdEF-12_3&t=8685s";
  await events.link({menuItemId: events.menu.id, linkUrl: url, pageUrl: tab.url}, tab);
  await events.click({...tab, url});
  assert.deepEqual(calls, [{url}, {url}]);
  assert.deepEqual(badges, ["…", "↗", "…", "↗"]);
  assert.ok(titles.every(title => !title.includes("браузеру")));
});

test("link click sends only the link, toolbar sends only the page", async () => {
  const { calls, events, badges } = browser();
  assert.deepEqual(events.menu.contexts, ["link"]);
  assert.deepEqual(events.menu.targetUrlPatterns, ["http://*/*", "https://*/*"]);
  assert.deepEqual(calls, []);
  await events.link({menuItemId: events.menu.id, linkUrl, pageUrl: tab.url}, tab);
  await events.click(tab);
  assert.deepEqual(calls, [{url: linkUrl}, {url: tab.url}]);
  assert.deepEqual(badges, ["…", "↗", "…", "↗"]);
});

test("no page fallback for missing links, wrong menus or unsafe URLs", async () => {
  const { calls, events } = browser();
  await events.link({menuItemId: "other", linkUrl}, tab);
  for (const url of [undefined, "file:///test", "javascript:void(0)", "https://u:p@example.org/"]) {
    await events.link({menuItemId: events.menu.id, linkUrl: url}, tab);
    await events.click({...tab, url});
  }
  assert.deepEqual(calls, []);
});

test("overlapping clicks and failed replies never cause automatic retries", async () => {
  const { calls, events, badges } = browser(async () => { throw Error("offline"); });
  await Promise.all([events.click(tab), events.click(tab)]);
  assert.deepEqual(calls, [{url: tab.url}]);
  assert.deepEqual(badges, ["…", "!"]);
});

test("delivery describes the browser handoff without claiming page load", async () => {
  const { events, titles, badges } = browser();
  await events.click(tab);
  assert.match(titles.at(-1), /Ссылка передана браузеру ТВ/);
  assert.match(titles.at(-1), /Назад/);
  assert.equal(badges.at(-1), "↗");
  for (const status of ["unknown", "unconfirmed", "pending"]) {
    const client = browser(async () => ({status}));
    await client.events.click(tab);
    assert.deepEqual(client.badges, ["…", "!"]);
    assert.equal(client.calls.length, 1);
  }
});

test("a second tab gets busy feedback without replacing the first URL", async () => {
  const { events, calls, titles } = browser();
  const first = events.click(tab);
  await events.link({menuItemId: events.menu.id, linkUrl}, {id: 42});
  await first;
  assert.ok(titles.some(text => text.includes("занят")));
  assert.deepEqual(calls, [{url: tab.url}]);
});
