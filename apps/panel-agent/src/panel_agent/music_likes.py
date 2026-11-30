"""Bounded, read-only provider ratings for the current Station recording."""

from __future__ import annotations

import asyncio
import time
from collections import OrderedDict
from datetime import datetime, timezone
from typing import Callable, TYPE_CHECKING
from uuid import uuid4

from .music_matching import Candidate, Track, match
from .youtube_music import MusicAuthRequired, MusicUnavailable

if TYPE_CHECKING:
    from .music_save import MusicSave
    from .station_playback import StationPlaybackCollector
    from .yandex_library import YandexLibrary

RATING_TTL = 45
FAILURE_TTL = 20
MATCH_TTL = 300
VERIFIED_TTL = 3600


class CurrentTrackLikes:
    """One refresh per provider/context, irrespective of browser tab count.

    A negative Yandex state comes from its complete liked-ID index, and a
    negative YouTube state from getRating on a verified, unambiguous video ID.
    A missing/ambiguous match or a failed read never becomes ``not_liked``.
    """

    def __init__(self, station: StationPlaybackCollector, yandex: YandexLibrary | None,
                 music: MusicSave | None, *,
                 clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
                 monotonic: Callable[[], float] = time.monotonic):
        self.station, self.yandex, self.music = station, yandex, music
        self.clock, self.monotonic = clock, monotonic
        self.context: tuple | None = None
        self.generation = uuid4().hex
        self.results = {name: self._result("unknown") for name in ("yandex", "youtube")}
        self.expires = {name: 0.0 for name in self.results}
        self.epochs = {name: 0 for name in self.results}
        self.tasks: dict[str, asyncio.Task] = {}
        self.matches: OrderedDict[tuple, tuple[float, str, Candidate | None]] = OrderedDict()
        self.verified: OrderedDict[tuple, float] = OrderedDict()
        self.closed = False

    @staticmethod
    def _result(state: str, checked_at: str | None = None) -> dict:
        return {"state": state, "checkedAt": checked_at}

    def _track(self) -> Track | None:
        state, track = self.station.state, self.station.track
        if state is None or state.status not in {"playing", "paused"} or track is None or not track.source_id:
            return None
        return self.station.displayed_track(track.source_id, self.clock())

    def _key(self, track: Track | None) -> tuple:
        youtube = self.music.provider if self.music else None
        return (
            (track.source_id, track.generation, track.title, track.artist, track.duration, track.album) if track else None,
            self.yandex.version() if self.yandex else None,
            youtube.version() if youtube else None,
        )

    def _sync(self) -> tuple[Track | None, tuple]:
        track = self._track()
        key = self._key(track)
        if key != self.context:
            self.context, self.generation = key, uuid4().hex
            for provider in self.results:
                self.invalidate(provider)
        return track, key

    def invalidate(self, provider: str) -> None:
        self.epochs[provider] += 1
        self.expires[provider] = 0
        self.results[provider] = self._result("unknown")
        pending = self.tasks.pop(provider, None)
        if pending is not None and not pending.done():
            pending.cancel()

    def projection(self) -> dict:
        track, key = self._sync()
        if track is not None and not self.closed:
            for provider in self.results:
                task = self.tasks.get(provider)
                if self.monotonic() >= self.expires[provider] and (task is None or task.done()):
                    if self.results[provider]["state"] == "unknown":
                        self.results[provider] = self._result("checking")
                    self.tasks[provider] = asyncio.create_task(
                        self._refresh(provider, track, key, self.epochs[provider]), name=f"current-like-{provider}",
                    )
        return {"trackId": track.source_id if track else None, "generation": self.generation,
                **{name: dict(value) for name, value in self.results.items()}}

    async def _refresh(self, name: str, track: Track, context: tuple, epoch: int) -> None:
        try:
            async with asyncio.timeout(25):
                state = await (self._yandex(track, context[1]) if name == "yandex"
                               else self._youtube(track, context[2]))
        except MusicAuthRequired:
            state = "auth_required"
        except (MusicUnavailable, TimeoutError):
            state = "unavailable"
        except Exception:
            state = "unavailable"
        # Neither late account responses nor an older read racing a like may
        # become the displayed state. No credentials or raw provider payloads escape.
        if (self.closed or self.epochs[name] != epoch or self._key(self._track()) != context):
            return
        checked = self.clock().isoformat() if state in {"liked", "not_liked"} else None
        self.results[name] = self._result(state, checked)
        self.expires[name] = self.monotonic() + (RATING_TTL if checked else FAILURE_TTL)

    async def _yandex(self, track: Track, version: object) -> str:
        if self.yandex is None or version is None:
            return "auth_required"
        uid = await self.yandex._account()
        liked = await self.yandex.liked_track_ids(uid)
        if self.yandex.version() != version:
            raise MusicAuthRequired
        return "liked" if track.source_id in liked else "not_liked"

    async def _youtube(self, track: Track, version: object) -> str:
        music = self.music
        if music is None or music.provider is None or version is None:
            return "auth_required"
        provider = music.provider
        session = await provider.sign_in()
        if session.generation != version:
            raise MusicAuthRequired
        key = (version, track.source_id, track.title, track.artist, track.duration, track.album)
        candidate = music.saved.get((session.generation, track.source_id))
        if candidate is None:
            known = self.matches.get(key)
            if known and self.monotonic() < known[0]:
                _, state, candidate = known
                if candidate is None:
                    return state
            else:
                candidate, choices = match(track, await provider.search(session, track))
                provider.require_current(session)
                state = "ambiguous" if choices else "no_match" if candidate is None else "checking"
                self.matches[key] = (self.monotonic() + MATCH_TTL, state, candidate)
                self.matches.move_to_end(key)
                if len(self.matches) > 64:
                    self.matches.popitem(last=False)
                if candidate is None:
                    return state
        verified_key = (version, candidate.video_id)
        if self.monotonic() >= self.verified.get(verified_key, 0):
            if not await provider.verify_song(session, candidate.video_id):
                return "no_match"
            provider.require_current(session)
            self.verified[verified_key] = self.monotonic() + VERIFIED_TTL
            self.verified.move_to_end(verified_key)
            if len(self.verified) > 64:
                self.verified.popitem(last=False)
        rating = await provider.rating(session, candidate)
        provider.require_current(session)
        if rating not in {"like", "none", "dislike"}:
            raise MusicUnavailable
        return "liked" if rating == "like" else "not_liked"

    async def close(self) -> None:
        self.closed = True
        for task in self.tasks.values():
            task.cancel()
        await asyncio.gather(*self.tasks.values(), return_exceptions=True)
        self.tasks.clear()
