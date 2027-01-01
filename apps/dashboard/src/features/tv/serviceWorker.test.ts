import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";
import { describe, expect, it } from "vitest";

const source = readFileSync(new URL("../../../public/remote/sw.js", import.meta.url), "utf-8");
describe("TV offline shell", () => {
  it("never intercepts API calls, mutations, or other origins", () => {
    const address = "https://test.example";
    const context = { URL, self: { location: { href: address + "/remote/sw.js?v=build" }, addEventListener() {} } };
    const allowed = runInNewContext(source + "\nisShell", context) as (request: { url: string; method: string }, origin: string) => boolean;
    const test = (path: string, method = "GET") => allowed({ url: new URL(path, address).href, method }, address);
    expect(test("/remote/")).toBe(true);
    expect(test("/assets/remote-build.js")).toBe(true);
    expect(test("/remote/api/status")).toBe(false);
    expect(test("/remote/api/command", "POST")).toBe(false);
    expect(test("/remote/", "POST")).toBe(false);
    expect(test("https://other.example/remote/")).toBe(false);
  });
});

describe("Installed remote", () => {
  const page = (id: string) => '<html data-tv-pwa><link href="/assets/base.css"><script src="/assets/' + id + '.js"></script></html>';
  function harness() {
    const origin = "https://remote.test";
    const store = new Map<string, Response>();
    const requests: string[] = [];
    const key = (arg: string | Request) => typeof arg === "string" ? arg : new URL(arg.url).pathname;
    const cache = {
      match: async (arg: string | Request) => store.get(key(arg))?.clone(),
      keys: async () => [...store.keys()].map(path => new Request(origin + path)),
      put: async (path: string, value: Response) => store.set(path, value),
      delete: async (path: string) => store.delete(path)
    };
    type Handler = (event: {request: Request; respondWith(r: Promise<Response>): void; waitUntil(r: Promise<unknown>): void}) => void;
    const handlers = new Map<string, Handler>();
    let revision = "first";
    let block = "";
    const context = {
      URL, AbortController, setTimeout, clearTimeout,
      self: {
        location: { origin }, clients: { claim() {} }, skipWaiting() {},
        addEventListener(name: string, handler: Handler) { handlers.set(name, handler); }
      },
      caches: { open: async () => cache, keys: async () => [] },
      fetch: async (arg: string | Request) => {
        const path = key(arg);
        requests.push(path);
        if (path === block) return new Response("outage", {status: 502});
        const type = path.endsWith("js") ? "text/javascript" : path.endsWith("css") ? "text/css" :
          path.endsWith("png") ? "image/png" : path.endsWith("webmanifest") ? "application/json" : "text/html";
        return new Response(path === "/remote/" ? page(revision) : path, {headers: {"content-type": type}});
      }
    };
    runInNewContext(source, context);
    function dispatch(path: string, kind = "fetch") {
      let response: Promise<Response> | undefined;
      let done: Promise<unknown> | undefined;
      handlers.get(kind)!({
        request: new Request(origin + path),
        waitUntil(work) { done = work; },
        respondWith(work) { response = work; }
      });
      return {response, done};
    }
    return {dispatch, requests, store, change(id: string, fail = "") { revision = id; block = fail; }};
  }

  it("serves the warm page and assets locally, then switches to a complete update on next launch", async () => {
    const h = harness();
    await h.dispatch("/remote/", "install").done;
    h.requests.length = 0;
    h.change("second");
    const launch = h.dispatch("/remote/");
    expect(await (await launch.response)?.text()).toBe(page("first"));
    await launch.done;
    expect(h.requests).toContain("/assets/second.js");
    h.requests.length = 0;
    const next = h.dispatch("/remote/");
    expect(await (await next.response)?.text()).toBe(page("second"));
    await next.done;
    expect(await (await h.dispatch("/assets/first.js").response)?.text()).toBe("/assets/first.js");
    expect(await (await h.dispatch("/assets/second.js").response)?.text()).toBe("/assets/second.js");
    expect(h.requests).toEqual(["/remote/"]);
  });

  it("retains the working shell on a failed page or bundle, retries and repairs an evicted asset", async () => {
    const h = harness();
    await h.dispatch("/remote/", "install").done;
    for (const fail of ["/remote/", "/assets/bad.js"]) {
      h.change("bad", fail);
      const launch = h.dispatch("/remote/");
      await launch.done;
      expect(await h.store.get("/remote/")?.clone().text()).toBe(page("first"));
    }
    h.change("good");
    await h.dispatch("/remote/").done;
    expect(await h.store.get("/remote/")?.clone().text()).toBe(page("good"));
    h.store.delete("/assets/good.js");
    await h.dispatch("/remote/").done;
    expect(h.store.has("/assets/good.js")).toBe(true);
  });

  it("leaves authenticated and unrelated paths to the network", () => {
    const h = harness();
    for (const path of ["/remote/api/status", "/remote/api/command", "/remote/fold/", "/remote/point/", "/remote/sw.js?v=1", "/remote/?diagnostic", "/assets/other.json"]) {
      expect(h.dispatch(path).response).toBeUndefined();
    }
  });
});
