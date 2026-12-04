// Load the official API only after an explicit preview gesture.
export interface PreviewPlayer {
  playVideo(): void;
  pauseVideo(): void;
  loadVideoById(options: { videoId: string; startSeconds: number }): void;
  getCurrentTime(): number;
  getDuration(): number;
  getPlayerState(): number;
  seekTo(position: number, allowSeekAhead: boolean): void;
  destroy(): void;
}
interface PlayerAPI {
  Player: new (frame: HTMLIFrameElement, options: {
    events: {
      onReady(): void;
      onStateChange(event: { data: number }): void;
      onError(): void;
      onAutoplayBlocked(): void;
    };
  }) => PreviewPlayer;
}
const ytWindow = window as typeof window & { YT?: PlayerAPI; onYouTubeIframeAPIReady?: () => void };
let loading: Promise<PlayerAPI> | undefined;

export function loadPreviewAPI() {
  if (ytWindow.YT?.Player) return Promise.resolve(ytWindow.YT);
  if (!loading) loading = new Promise<PlayerAPI>((resolve, reject) => {
    const script = document.createElement("script");
    const previous = ytWindow.onYouTubeIframeAPIReady;
    function clean() {
      window.clearTimeout(timer);
      script.onerror = null;
      if (ytWindow.onYouTubeIframeAPIReady === ready) ytWindow.onYouTubeIframeAPIReady = previous;
    }
    function fail() {
      clean();
      script.remove();
      loading = undefined;
      reject(new Error("preview_api_unavailable"));
    }
    function ready() {
      previous?.();
      if (!ytWindow.YT?.Player) return fail();
      clean();
      resolve(ytWindow.YT);
    }
    const timer = window.setTimeout(fail, 12000);
    ytWindow.onYouTubeIframeAPIReady = ready;
    script.src = "https://www.youtube.com/iframe_api";
    script.referrerPolicy = "no-referrer";
    script.onerror = fail;
    document.head.append(script);
  });
  return loading;
}
