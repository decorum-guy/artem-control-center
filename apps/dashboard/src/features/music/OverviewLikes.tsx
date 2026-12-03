import { useId, type RefObject } from "react";
import { presentLike, useCurrentLikes } from "./currentLikes";
import "./overviewLikes.css";

const heart = "M12 21 3.4 12.6A5.5 5.5 0 0 1 11 4.7L12 5.7l1-1a5.5 5.5 0 0 1 7.6 7.9Z";
const providers = ["yandex", "youtube"] as const;

export function OverviewHeart({ trackId, buttonRef, expanded, disabled, open }: {
  trackId: string | null; buttonRef: RefObject<HTMLButtonElement | null>;
  expanded: boolean; disabled: boolean; open: () => void;
}) {
  const id = useId().replace(/:/g, "");
  const likes = useCurrentLikes(trackId);
  const views = providers.map(p => presentLike(trackId ? likes.data?.[p] : { state: "unknown", checkedAt: null }, likes.unavailable));
  const states = views.map(v => v.state);
  const description = views.map((v, i) => (i ? "YouTube" : "Яндекс Музыка")+" · "+v.description).join(". ");
  return <button type="button" ref={buttonRef} className="station-mini-widget__button station-likes-trigger"
    aria-label={"Лайки текущей песни. "+description} title={description} aria-haspopup="dialog"
    aria-expanded={expanded} disabled={disabled} onClick={open} data-testid="station-likes">
    <svg viewBox="-2 -2 28 28" width="28" height="28" aria-hidden="true">
      <defs>{providers.map((p,i) => <clipPath id={id+p} key={p}><rect x={i ? 12 : -2} y="-2" width="14" height="28"/></clipPath>)}</defs>
      {providers.map((p,i) => <g key={p} clipPath={`url(#${id+p})`} data-provider={p} data-like-state={states[i]}>
        <path d={heart} fill={states[i] === "liked" ? "currentColor" : "none"} stroke="currentColor"
          strokeWidth="1.8" strokeLinejoin="round" strokeDasharray={["liked","not_liked"].includes(states[i]) ? undefined : "2 2"} />
        {!["liked","not_liked"].includes(states[i]) && <text x={i ? 16.4 : 7.5} y="14" textAnchor="middle"
          fill="currentColor" fontSize="9" fontWeight="700">{states[i] === "checking" ? "…" : states[i] === "unavailable" ? "!" : "?"}</text>}
      </g>)}
      {views.some(v => v.stale) && <g stroke="currentColor" strokeWidth="1.3">
        <circle cx="21" cy="20" r="4" fill="var(--cc-surface)"/>
        <path d="M21 17.7V20l1.6 1" fill="none"/>
      </g>}
    </svg>
  </button>;
}
