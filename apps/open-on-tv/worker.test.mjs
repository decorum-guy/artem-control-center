import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";

function browser(reply = async () => ({status: "app-open"})) {
  const calls = [], badges = [], events = {};
  const register = name => ({addListener(fn) { events[name] = fn; }});
  const chrome = {
    runtime: {
      onInstalled: register("install"),
      sendNativeMessage(host, data) {
        assert.equal(host, "com.artem.open_on_tv");
        calls.push(structuredClone(data));
        return reply();
      }
    },
    contextMenus: { create(data) { events.menu = structuredClone(data); }, onClicked: register("link") },
    action: {
      onClicked: register("click"), setBadgeBackgroundColor() {}, setTitle() {},
      setBadgeText({ text }) { badges.push(text); }
    }
  };
  vm.runInNewContext(readFileSync(new URL("./extension/worker.js", import.meta.url), "utf8"), { chrome, URL });
  events.install();
  return { calls, badges, events };
}

const tab = { id: 8, url: "https://example.org/page", title: "private" };
const linkUrl = "https://example.com/watch?a=3&b=%23#fragment";

test("link click sends only the link, toolbar sends only the page", async () => {
  const { calls, events, badges } = browser();
  assert.deepEqual(events.menu.contexts, ["link"]);
  assert.deepEqual(events.menu.targetUrlPatterns, ["http://*/*", "https://*/*"]);
  assert.deepEqual(calls, []);
  await events.link({menuItemId: events.menu.id, linkUrl, pageUrl: tab.url}, tab);
  await events.click(tab);
  assert.deepEqual(calls, [{url: linkUrl}, {url: tab.url}]);
  assert.deepEqual(badges, ["…", "✓", "…", "✓"]);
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
