// @vitest-environment jsdom
import { act, useEffect } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { readCurrentLikes, useCurrentLikes, type CurrentLikes } from "./currentLikes";
import { musicSaveResultText, providerLikeResult } from "./musicSaveApi";

(globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

type State = ReturnType<typeof useCurrentLikes>;
const snapshot = (trackId = "123", generation = "account-a"): CurrentLikes => ({
  trackId, generation,
  yandex: { state: "liked", checkedAt: "2026-11-30T12:00:00Z" },
  youtube: { state: "not_liked", checkedAt: "2026-11-30T12:00:00Z" }
});
const response = (data: unknown, ok = true) => ({ ok, json: async () => data }) as Response;
const defer = () => {
  let resolve!: (value: Response) => void;
  const promise = new Promise<Response>(done => { resolve = done; });
  return { promise, resolve };
};

function Harness({ track, operation, onState }: {
  track: string | null; operation: string; onState: (state: State) => void;
}) {
  const value = useCurrentLikes(track, operation);
  useEffect(() => onState(value), [onState, value]);
  return null;
}

describe("current track like readback", () => {
  let root: Root;
  let host: HTMLDivElement;
  let latest: State;
  const capture = (state: State) => { latest = state; };
  let fetcher: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    vi.useFakeTimers();
    fetcher = vi.fn();
    vi.stubGlobal("fetch", fetcher);
    host = document.createElement("div");
    document.body.append(host);
    root = createRoot(host);
  });
  afterEach(async () => {
    await act(async () => root.unmount());
    host.remove();
    vi.unstubAllGlobals();
    vi.useRealTimers();
  });
  async function render(track: string | null, operation = "") {
    await act(async () => root.render(<Harness track={track} operation={operation} onState={capture} />));
  }

  it("reads independent existing likes and picks up an external voice change without a click", async () => {
    let current = snapshot();
    fetcher.mockImplementation(async () => response(current));
    await render("123");
    expect(latest.data?.yandex.state).toBe("liked");
    expect(latest.data?.youtube.state).toBe("not_liked");
    current = { ...current, youtube: { ...current.youtube, state: "liked" } };
    await act(async () => vi.advanceTimersByTimeAsync(3000));
    expect(latest.data?.youtube.state).toBe("liked");
    expect(fetcher).toHaveBeenCalledTimes(2);
    expect(fetcher.mock.calls.every(([url]) => url === "/api/v1/music/current-likes")).toBe(true);
  });

  it("does not paint a new track with a late response from the preceding track", async () => {
    const old = defer();
    fetcher.mockReturnValueOnce(old.promise).mockResolvedValueOnce(response(snapshot("456")));
    await render("123");
    await render("456");
    expect(latest.data?.trackId).toBe("456");
    await act(async () => old.resolve(response(snapshot("123"))));
    expect(latest.data?.trackId).toBe("456");
    expect((fetcher.mock.calls[0][1] as RequestInit).signal?.aborted).toBe(true);
  });

  it("atomically replaces the account generation and rejects a cancelled older request", async () => {
    const old = defer();
    const fresh = snapshot("123", "account-b");
    fresh.yandex.state = "not_liked";
    fresh.youtube.state = "unknown";
    fetcher.mockReturnValueOnce(old.promise).mockResolvedValueOnce(response(fresh));
    await render("123", "old-operation");
    await render("123", "new-operation");
    expect(latest.data?.generation).toBe("account-b");
    await act(async () => old.resolve(response(snapshot())));
    expect(latest.data).toEqual(fresh);
  });

  it("retains the previous observation as unverified during a transport error and recovers", async () => {
    fetcher.mockResolvedValueOnce(response(snapshot())).mockResolvedValueOnce(response({}, false))
      .mockResolvedValue(response(snapshot()));
    await render("123");
    await act(async () => vi.advanceTimersByTimeAsync(3000));
    expect(latest.data?.yandex.state).toBe("liked");
    expect(latest.failed).toBe(false);
    await act(async () => vi.advanceTimersByTimeAsync(3000));
    expect(latest.failed).toBe(false);
  });

  it("signals sustained transport loss after the provider retry window and clears it on recovery", async () => {
    fetcher.mockResolvedValueOnce(response(snapshot())).mockResolvedValue(response({}, false));
    await render("123");
    for (let i = 0; i < 7; i++) await act(async () => vi.advanceTimersByTimeAsync(3000));
    expect(latest.failed).toBe(false);
    await act(async () => vi.advanceTimersByTimeAsync(3000));
    expect(latest.failed).toBe(true);
    fetcher.mockResolvedValue(response(snapshot()));
    await act(async () => vi.advanceTimersByTimeAsync(3000));
    expect(latest.failed).toBe(false);
  });

  it("does not read providers when there is no fresh current track", async () => {
    await render(null);
    await act(async () => vi.advanceTimersByTimeAsync(30_000));
    expect(fetcher).not.toHaveBeenCalled();
    expect(latest.data).toBeNull();
  });
});

describe("like result semantics", () => {
  it("rejects unknown response shapes instead of treating them as not liked", () => {
    expect(() => readCurrentLikes({ trackId: "123", yandex: false, youtube: false })).toThrow();
    expect(() => readCurrentLikes({ ...snapshot(), youtube: { state: "false", checkedAt: null } })).toThrow();
  });

  it("distinguishes no matching recording from authorization, networking and uncertain write", () => {
    expect(providerLikeResult("youtube", "no_match")).toBe("В YouTube не найдена подходящая запись.");
    expect(providerLikeResult("youtube", "auth_required")).toContain("подключить аккаунт");
    expect(providerLikeResult("youtube", "unavailable")).toContain("связаться с сервисом");
    expect(providerLikeResult("youtube", "unconfirmed")).toContain("не подтверждён");
  });

  it("names each destination of a partially successful voice command", () => {
    expect(musicSaveResultText({ id: "voice-test", status: "partial", title: "Тестовая песня", options: [],
      origin: "voice", destinations: ["yandex", "youtube"], providerResults: { yandex: "liked", youtube: "no_match" }
    })).toBe("В Яндексе лайк подтверждён. В YouTube не найдена подходящая запись.");
  });
});
