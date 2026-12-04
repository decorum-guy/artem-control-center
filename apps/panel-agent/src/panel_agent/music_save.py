"""Save the Station track selected at receipt of a known Alice scenario."""

from __future__ import annotations

import asyncio
import logging
import sqlite3
import time
from collections import OrderedDict
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Awaitable, Callable, Literal
from urllib.parse import urlsplit
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from .access_policy import AccessPolicyStore, parse_datetime
from .alice_voice_feedback import AliceVoiceFeedback
from .music_like_cache import LinkChanged
from .music_matching import Candidate, Track, match
from .station_playback import StationPlaybackCollector
from .youtube_music import MusicAuthRequired, MusicProxyUnavailable, MusicSession, MusicUnavailable, OAuthChannelMismatch, YouTubeMusic

LOGGER = logging.getLogger(__name__)
CAPABILITY = "media.youtube.save_current"
SCENARIO = "Панель · Сохранить песню в YouTube Music"
YOUTUBE_SCENARIOS = frozenset({
    SCENARIO,
    "Панель · Добавить трек в YouTube Music",
    "Панель · Лайк в YouTube Music",
    "Панель · Сохранить трек в YouTube Music",
})
YANDEX_SCENARIOS = frozenset({"Панель · Лайк в Яндекс Музыке"})
BOTH_SCENARIOS = frozenset({"Панель · Лайк везде", "Панель · Лайк в Яндексе и YouTube"})
SCENARIOS = YOUTUBE_SCENARIOS | YANDEX_SCENARIOS | BOTH_SCENARIOS
CHOICE_SECONDS = 90
VOICE_ACK_SECONDS = 2
VOICE_COMPLETION_SECONDS = 45
PROVIDER_SUCCESS = frozenset({"liked", "already_liked", "in_music", "already_in_music", "youtube_like"})


def _music_scenario(data: object) -> bool:
    name = data.get("scenario_name") if isinstance(data, dict) else None
    return isinstance(name, str) and name in SCENARIOS


@dataclass
class Operation:
    id: str = field(default_factory=lambda: uuid4().hex)
    status: str = "working"
    title: str | None = None
    source_options: tuple[Track, ...] = ()
    versions: list[Candidate] = field(default_factory=list)
    track: Track | None = None
    session: MusicSession | None = None
    changed_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    destinations: tuple[str, ...] = ("youtube",)
    provider_results: dict[str, str] = field(default_factory=dict)
    origin: str = "manual"
    requested_at: datetime | None = None
    edit_link: bool = False
    link_revision: int | None = None
    voice_epoch: int = 0
    completion_attempted: bool = False
    acknowledgment: asyncio.Task | None = None
    yandex_version: object = None
    youtube_version: bytes | None = None


class MusicSave:
    def __init__(self, station: StationPlaybackCollector, provider: YouTubeMusic | None, *, target: str,
                 access: Callable[[], AccessPolicyStore], writes: Callable[[], bool],
                 feedback: AliceVoiceFeedback | None = None,
                 clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc)) -> None:
        self.station, self.provider, self.target = station, provider, target
        self.access, self.writes, self.clock = access, writes, clock
        self.feedback = feedback
        self.current_likes = None
        self.on_new_like: Callable[[], None] | None = None
        self.yandex_like: Callable[[Track, object], Awaitable[dict]] | None = None
        self.yandex_version: Callable[[], object] = lambda: None
        self.yandex_allowed: Callable[[], bool] | None = None
        self.session: MusicSession | None = None
        self.operation: Operation | None = None
        self.comparisons: OrderedDict[str, Operation] = OrderedDict()
        self.task: asyncio.Task | None = None
        self.seen: OrderedDict[str, None] = OrderedDict()
        self.uncertain: OrderedDict[tuple[bytes, str], None] = OrderedDict()
        self.saved: OrderedDict[tuple[bytes, str], Candidate] = OrderedDict()
        self.closed = False
        self.connection = "unchecked" if provider is not None else "not_configured"
        self.last_connected = 0.0
        self.busy_events = 0
        self.voice_epoch = 0

    def allowed(self, destination: str = "youtube") -> bool:
        if self.closed:
            return False
        if destination == "yandex":
            return (self.yandex_allowed() if self.yandex_allowed is not None else
                    self.access().authorize("media.alice.like", gate_enabled=self.writes()).allowed)
        return self.access().authorize(CAPABILITY, gate_enabled=self.writes()).allowed

    def _operation_allowed(self, op: Operation) -> bool:
        return any(self.allowed(name) for name in op.destinations)

    def _youtube_version(self) -> bytes | None:
        version = getattr(self.provider, "version", None)
        return version() if callable(version) else version

    def _changed_accounts(self, op: Operation) -> set[str]:
        return {name for name, captured, current in (
            ("yandex", op.yandex_version, self.yandex_version()),
            ("youtube", op.youtube_version, self._youtube_version()),
        ) if name in op.destinations and captured != current}

    def _state(self, op: Operation, status: str) -> None:
        op.status, op.changed_at = status, self.clock()

    def _acknowledge(self, op: Operation, cue: str, requested_at: datetime) -> None:
        if self.feedback is None:
            return

        def may_speak() -> bool:
            return (self.operation is op and self._operation_allowed(op)
                    and op.voice_epoch == self.voice_epoch
                    and (self.clock() - requested_at).total_seconds() <= VOICE_ACK_SECONDS)

        self.feedback.announce(self.target, f"music.{cue}", may_speak)
        op.acknowledgment = self.feedback.task

    def note_scenario(self, event: dict) -> None:
        """Fence late responses after another known request to this Station.

        Scenario events do not expose every native microphone utterance. This is
        deliberately not described as a complete speech/dialogue identifier.
        """
        data = event.get("data")
        fired = parse_datetime(event.get("time_fired"))
        if (event.get("event_type") == "yandex_scenario" and event.get("origin") == "LOCAL"
                and isinstance(data, dict) and data.get("entity_id") == self.target and fired is not None
                and -2 <= (self.clock() - fired).total_seconds() <= 12):
            self.voice_epoch += 1

    async def _complete_voice(self, op: Operation) -> None:
        if op.origin != "voice" or op.completion_attempted or self.feedback is None:
            return
        op.completion_attempted = True

        def may_speak() -> bool:
            if (self.operation is not op or op.voice_epoch != self.voice_epoch or op.requested_at is None
                    or not 0 <= (self.clock() - op.requested_at).total_seconds() <= VOICE_COMPLETION_SECONDS
                    or not self._operation_allowed(op)):
                return False
            if ("youtube" in op.destinations and op.youtube_version != self._youtube_version()
                    or "yandex" in op.destinations and op.yandex_version != self.yandex_version()):
                return False
            if op.track is None:
                return op.status == "choose_source"
            current = self.station.displayed_track(op.track.source_id or "", self.clock())
            return current is not None and current.generation == op.track.generation

        if op.acknowledgment is not None and not op.acknowledgment.done():
            await asyncio.gather(asyncio.shield(op.acknowledgment), return_exceptions=True)
        if may_speak():
            self.feedback.announce_music_result(self.target, op.id, op.destinations,
                                               op.provider_results, op.status, may_speak)

    def _prune(self) -> None:
        if self.session is not None and self.provider is not None and not self.provider.is_current(self.session):
            self.connection = "auth_required"
            self.session = None
            self.saved.clear()
        op = self.operation
        if op and op.status in {"choose_source", "choose_version"}:
            changed_accounts = self._changed_accounts(op)
            if changed_accounts:
                # A choice belongs to the captured accounts. Retain its honest
                # outcome, but make it terminal so a new request is not blocked.
                op.provider_results.update({name: "auth_required" for name in changed_accounts})
                self._state(op, "partial" if any(value in PROVIDER_SUCCESS for value in op.provider_results.values())
                            else "auth_required")
                op.versions.clear()
                op.completion_attempted = True
            elif op.status == "choose_source" and (self.clock() - op.changed_at).total_seconds() > CHOICE_SECONDS:
                self.operation = None

    def _busy(self):
        op = self.operation
        return ((self.task is not None and not self.task.done()) or
                (op is not None and op.status.startswith("choose_")
                 and (self.clock() - op.changed_at).total_seconds() <= CHOICE_SECONDS))

    def connection_status(self) -> str:
        self._prune()
        if self.connection == "connected" and time.monotonic() - self.last_connected > 660:
            return "unchecked"
        return self.connection

    def projection(self) -> dict:
        self._prune()
        op = self.operation
        result = None
        changed_accounts = set()
        if op is not None:
            changed_accounts = self._changed_accounts(op)
            results = dict(op.provider_results)
            results.update({name: "auth_required" for name in changed_accounts})
            status = ("partial" if any(value in PROVIDER_SUCCESS for value in results.values()) else "auth_required"
                      ) if changed_accounts else op.status
            options = (
                [] if changed_accounts else
                [{"id": str(idx), "title": item.title, "artist": item.artist, "duration": item.duration, "album": item.album}
                 for idx, item in enumerate(op.source_options)] if op.status == "choose_source" else
                [{**asdict(item), "id": item.video_id, "artist": item.artist} for item in op.versions] if op.status == "choose_version" else []
            )
            result = {"id": op.id, "status": status, "title": op.title, "options": options,
                      "trackId": op.track.source_id if op.track else None, "origin": op.origin,
                      "destinations": list(op.destinations), "providerResults": results}
        return {"connection": self.connection_status(), "channel": self.session.handle if self.session else None,
                "destination": "Понравившаяся музыка", "operation": result, "busyEvents": self.busy_events,
                "canChoose": bool(op and not changed_accounts and self._operation_allowed(op)
                                  and (op.status == "choose_source" or self.allowed() and self.session is not None)),
                "canStart": self.allowed() and self.provider is not None and not self._busy()}

    def paired_track(self, video_id: str) -> str | None:
        self._prune()
        if self.session is None:
            return None
        tracks = {track for (generation, track), candidate in self.saved.items()
                  if generation == self.session.generation and candidate.video_id == video_id}
        return next(iter(tracks)) if len(tracks) == 1 else None

    def handle(self, event: dict) -> None:
        data, context = event.get("data"), event.get("context")
        if (self.closed or event.get("event_type") != "yandex_scenario" or event.get("origin") != "LOCAL"
                or not _music_scenario(data) or not isinstance(context, dict)
                or data.get("entity_id") != self.target
                or data.get("instance") != "text_action" or data.get("value") != "ничего не делай"):
            return
        event_id, fired = context.get("id"), parse_datetime(event.get("time_fired"))
        now = self.clock()
        if (not isinstance(event_id, str) or not 0 < len(event_id) <= 80 or event_id in self.seen
                or fired is None or not -2 <= (now - fired).total_seconds() <= 12):
            return
        self.seen[event_id] = None
        if len(self.seen) > 256:
            self.seen.popitem(last=False)
        self._prune()
        # New known speech suppresses an older completion even if this action is busy.
        self.voice_epoch += 1
        if self._busy():
            self.busy_events = min(self.busy_events + 1, 9999)
            return
        # Snapshot context synchronously before authorization and any network await.
        tracks = self.station.capture_tracks(now)
        name = data["scenario_name"]
        destinations = ("yandex", "youtube") if name in BOTH_SCENARIOS else ("yandex",) if name in YANDEX_SCENARIOS else ("youtube",)
        op = self.operation = Operation(source_options=tracks, changed_at=now,
                                        destinations=destinations, origin="voice", requested_at=min(fired, now),
                                        voice_epoch=self.voice_epoch, yandex_version=self.yandex_version(),
                                        youtube_version=self._youtube_version())
        if not self._operation_allowed(op):
            self._state(op, "blocked")
        elif not tracks:
            self._state(op, "no_track")
            self._acknowledge(op, "no_track", min(fired, now))
        else:
            self._acknowledge(op, "working", min(fired, now))
            self.task = asyncio.create_task(self._run(op), name="music-save")

    def start_manual(self, track_id: str, *, edit_revision: int | None = None, generation: str | None = None) -> None:
        self._prune()
        if not self.allowed():
            raise HTTPException(403, "music_write_blocked")
        if self.provider is None:
            raise HTTPException(409, "auth_required")
        if self._busy():
            raise HTTPException(409, "music_busy")
        now = self.clock()
        track = self.station.displayed_track(track_id, now)
        if track is None:
            raise HTTPException(409, "track_changed")
        if edit_revision is not None:
            self.check_link_context(track, edit_revision, generation)
        op = self.operation = Operation(edit_link=edit_revision is not None, link_revision=edit_revision, title=track.title, track=track, source_options=(track,), changed_at=now,
                                        youtube_version=self._youtube_version())
        self.task = asyncio.create_task(self._run(op), name="music-save-manual")

    def check_link_context(self, track, revision, generation):
        reader = self.current_likes
        if not self.allowed():
            raise HTTPException(403, "music_write_blocked")
        if not reader or not track or reader.projection()["generation"] != generation:
            raise HTTPException(409, "track_changed")
        try:
            current_revision = reader.links.read(track.source_id)[0]
        except (sqlite3.Error, ValueError):
            raise HTTPException(503, "link_unavailable") from None
        if current_revision != revision:
            raise HTTPException(409, "link_changed")

    def reset_link(self, track_id, revision, generation):
        track = self.station.displayed_track(track_id, self.clock())
        self.check_link_context(track, revision, generation)
        if self.task is not None and not self.task.done():
            raise HTTPException(409, "music_busy")
        # All code through the compare-and-swap is synchronous on the agent loop.
        try:
            self.current_likes.update_link(track, revision, None)
        except LinkChanged:
            raise HTTPException(409, "link_changed") from None
        except (sqlite3.Error, ValueError):
            raise HTTPException(503, "link_unavailable") from None
        for key in list(self.saved):
            if key[1] == track_id:
                self.saved.pop(key)

    async def _run(self, op: Operation, choice: Candidate | None = None) -> None:
        if op.track is None and len(op.source_options) > 1:
            self._state(op, "choose_source")
            await self._complete_voice(op)
            return
        op.track = op.track or op.source_options[0]
        op.title = op.track.title
        if "yandex" in op.destinations and "yandex" not in op.provider_results:
            await self._save_yandex(op)
        if "youtube" not in op.destinations:
            self._finish(op)
            await self._complete_voice(op)
            return
        try:
            if self.provider is None:
                raise MusicAuthRequired
            if self.session is None:
                self.session = await self.provider.sign_in()
            else:
                session = await self.provider.sign_in()
                if session.generation != self.session.generation:
                    raise MusicAuthRequired
                self.session = session
            if self.session.generation != op.youtube_version:
                raise MusicAuthRequired
            if op.session is not None and op.session.generation != self.session.generation:
                raise MusicAuthRequired
            op.session = self.session
            self.connection, self.last_connected = "connected", time.monotonic()
            if self.current_likes is not None:
                async with self.current_likes.locks["youtube"]:
                    await self._match_and_save(op, choice)
            else:
                await self._match_and_save(op, choice)
        except MusicAuthRequired as exc:
            self.session = None
            self.saved.clear()
            self.connection = ("wrong_channel" if isinstance(exc, OAuthChannelMismatch)
                               else "auth_required" if self.provider else "not_configured")
            self._state(op, "auth_required")
        except LinkChanged:
            self._state(op, "link_changed")
        except (sqlite3.Error, ValueError):
            self._state(op, "link_unavailable")
        except MusicUnavailable as exc:
            self.connection = "proxy_unavailable" if isinstance(exc, MusicProxyUnavailable) else "unavailable"
            self._state(op, "unavailable")
        except Exception:
            self._state(op, "unavailable")
            LOGGER.warning("Music save failed")
        finally:
            op.provider_results["youtube"] = op.status
            self._finish(op)
            await self._complete_voice(op)

    async def _match_and_save(self, op, choice):
        provider, session, track = self.provider, op.session, op.track
        chosen = choice is not None
        reader = self.current_likes
        if reader:
            revision, _ = reader.link(session, track)
            if op.link_revision is not None and revision != op.link_revision:
                raise LinkChanged
            op.link_revision = revision
        if choice is None and reader:
            if op.edit_link:
                exact, choices = await reader.catalog_match(session, track, refresh=True)
                if exact:
                    choices = [exact]
            else:
                choice, choices = await reader.youtube_match(session, track)
        elif choice is None:
            choice = self.saved.get((session.generation, track.source_id))
            if choice is None:
                choice, choices = match(track, await provider.search(session, track))
                provider.require_current(session)
        if choice is None:
            if choices:
                op.versions = choices
                self._state(op, "choose_version")
                self.comparisons[op.id] = op
                if len(self.comparisons) > 16:
                    self.comparisons.popitem(last=False)
            else:
                self._state(op, "no_match")
            return
        await self._save(op, choice, session, chosen=chosen)

    async def _save_yandex(self, op: Operation) -> None:
        assert op.track is not None
        if not self.allowed("yandex"):
            op.provider_results["yandex"] = "blocked"
            return
        if self.yandex_like is None:
            op.provider_results["yandex"] = "not_configured"
            return
        try:
            result = await self.yandex_like(op.track, op.yandex_version)
            op.provider_results["yandex"] = result.get("status", "unconfirmed")
        except HTTPException as exc:
            op.provider_results["yandex"] = (
                "blocked" if exc.status_code == 403 else "auth_required" if exc.detail == "auth_required"
                else "not_configured" if exc.detail == "not_configured" else "unavailable"
            )
        except (MusicAuthRequired, MusicUnavailable) as exc:
            op.provider_results["yandex"] = "auth_required" if isinstance(exc, MusicAuthRequired) else "unavailable"
        except Exception:
            op.provider_results["yandex"] = "unavailable"

    def _finish(self, op: Operation) -> None:
        if op.status.startswith("choose_"):
            return
        if op.destinations == ("youtube",):
            return
        results = [op.provider_results.get(name) for name in op.destinations]
        if op.destinations == ("yandex",):
            state = {"liked": "liked_yandex", "already_liked": "already_liked_yandex"}.get(results[0], results[0])
        elif all(value in PROVIDER_SUCCESS for value in results):
            state = "liked_all"
        elif any(value in PROVIDER_SUCCESS for value in results):
            state = "partial"
        else:
            state = "failed"
        self._state(op, state or "unconfirmed")

    async def _save(self, op: Operation, candidate: Candidate, session: MusicSession, *, chosen=False) -> None:
        assert self.provider is not None and op.track is not None
        reader = self.current_likes
        verified = (await reader.youtube_verify(session, candidate) if reader else
                    await self.provider.verify_song(session, candidate.video_id))
        if not verified:
            self._state(op, "no_match")
            return
        key = (session.generation, candidate.video_id)
        if reader:
            if not self.allowed():
                self._state(op, "blocked")
                return
            if chosen:
                self.provider.require_current(session)
                op.link_revision = reader.update_link(op.track, op.link_revision, candidate)
                self.saved.pop((session.generation, op.track.source_id), None)
                if op.edit_link:
                    self._state(op, "link_saved")
                    return
            rating = await reader.youtube_rating(session, candidate, force=key in self.uncertain)
            already_liked = rating[0] == "liked"
        else:
            rating = None
            already_liked = await self.provider.rating(session, candidate) == "like"
        if not already_liked:
            if key in self.uncertain:
                self._state(op, "unconfirmed")
                return
            self.provider.require_current(session)
            if not self.allowed():
                self._state(op, "blocked")
                return
            self.uncertain[key] = None
            if len(self.uncertain) > 128:
                self.uncertain.popitem(last=False)
            try:
                await self.provider.rate(session, candidate)
            except MusicUnavailable:
                pass  # A timed-out write may have committed. Never send it again.
            try:
                if reader:
                    rating = await reader.youtube_rating(session, candidate, force=True)
                    confirmed = rating[0] == "liked"
                else:
                    confirmed = await self.provider.rating(session, candidate) == "like"
                if not confirmed:
                    self._state(op, "unconfirmed")
                    return
            except MusicUnavailable:
                self._state(op, "unconfirmed")
                return
        self.uncertain.pop(key, None)
        if reader and rating:
            reader.publish("youtube", op.track, session.generation, rating, link_revision=op.link_revision)
        try:
            in_music = await self.provider.liked(session, candidate.video_id)
        except (MusicUnavailable, MusicAuthRequired):
            in_music = False
        self.provider.require_current(session)
        state = "already_in_music" if already_liked and in_music else "in_music" if in_music else "youtube_like"
        self._state(op, state)
        if self.on_new_like is not None:
            self.on_new_like()
        self.access().audit_capability(CAPABILITY, result=state)
        if op.track.source_id:
            key = (session.generation, op.track.source_id)
            self.saved[key] = candidate
            self.saved.move_to_end(key)
            if len(self.saved) > 128:
                self.saved.popitem(last=False)

    def choose(self, identity: str, stage: str, choice_id: str) -> None:
        self._prune()
        op = self.comparisons.get(identity) if stage == "choose_version" else self.operation
        if op is None or op.id != identity or op.status != stage or self._changed_accounts(op):
            raise HTTPException(409, "music_choice_expired")
        if not (self._operation_allowed(op) if stage == "choose_source" else self.allowed()):
            raise HTTPException(403, "music_write_blocked")
        if self.task and not self.task.done() or self.operation is not op and self._busy():
            raise HTTPException(409, "music_busy")
        if op.link_revision is not None and self.current_likes.links.read(op.track.source_id)[0] != op.link_revision:
            raise HTTPException(409, "link_changed")
        # A later manual choice gets its result in the panel, not an unsolicited
        # late reply to the original voice request.
        op.completion_attempted = True
        choice = None
        if stage == "choose_source":
            if choice_id not in {"0", "1"} or int(choice_id) >= len(op.source_options):
                raise HTTPException(422, "invalid_music_choice")
            op.track = op.source_options[int(choice_id)]
        else:
            choice = next((item for item in op.versions if item.video_id == choice_id), None)
            if choice is None:
                raise HTTPException(422, "invalid_music_choice")
        self.comparisons.pop(op.id, None)
        self.operation = op
        self._state(op, "working")
        self.task = asyncio.create_task(self._run(op, choice), name="music-save-choice")

    async def verify(self) -> None:
        self._prune()
        if self.task is not None and not self.task.done():
            raise HTTPException(409, "music_busy")
        if self.provider is None:
            return
        self.task = asyncio.create_task(self._verify(), name="music-save-account")
        await asyncio.shield(self.task)

    async def _verify(self) -> None:
        assert self.provider is not None
        try:
            session = await self.provider.sign_in()
            self.session, self.connection, self.last_connected = session, "connected", time.monotonic()
        except MusicAuthRequired as exc:
            self.connection = "wrong_channel" if isinstance(exc, OAuthChannelMismatch) else "auth_required"
            self.session = None
        except MusicUnavailable as exc:
            self.connection = "proxy_unavailable" if isinstance(exc, MusicProxyUnavailable) else "unavailable"
            self.session = None

    async def close(self) -> None:
        self.closed = True
        if self.task is not None:
            # Provider calls are bounded. Wait for any dispatched write to be
            # checked and disallow the next write even if a search finishes.
            await self.task


class ManualMusicSave(BaseModel):
    model_config = ConfigDict(extra="forbid")

    trackId: str = Field(pattern=r"^[0-9]{1,20}$")


class LinkIntent(ManualMusicSave):
    revision: int = Field(ge=0, strict=True)
    generation: str = Field(min_length=1, max_length=64)


class MusicChoice(BaseModel):
    model_config = ConfigDict(extra="forbid")

    operationId: str = Field(pattern=r"^[a-f0-9]{32}$")
    stage: Literal["choose_source", "choose_version"]
    choiceId: str = Field(min_length=1, max_length=11)


def dispatch_scenario(event: dict, music: MusicSave | None, tv: Callable[[dict], None] | None) -> None:
    data = event.get("data")
    if _music_scenario(data):
        if music is not None:
            music.handle(event)
    else:
        if music is not None:
            music.note_scenario(event)
        if tv is not None:
            tv(event)


def build_music_save_router(service: MusicSave | None) -> APIRouter:
    router = APIRouter(prefix="/api/v1/station/music-save")

    def ready(request: Request) -> MusicSave:
        if service is None:
            raise HTTPException(404)
        try:
            origin = urlsplit(request.headers.get("origin", ""))
        except ValueError as exc:
            raise HTTPException(403, "local_panel_required") from exc
        if (request.headers.get("x-panel-intent") != "music-save"
                or request.headers.get("sec-fetch-site") == "cross-site"
                or origin.scheme not in {"http", "https"}
                or origin.hostname not in {"127.0.0.1", "localhost", "::1"}
                or origin.netloc != request.headers.get("host")):
            raise HTTPException(403, "local_panel_required")
        return service

    @router.get("")
    async def read(response: Response):
        response.headers["Cache-Control"] = "no-store"
        return service.projection() if service is not None else None

    @router.post("/start")
    async def start(payload: ManualMusicSave, request: Request):
        target = ready(request)
        target.start_manual(payload.trackId)
        return target.projection()

    @router.post("/link/options")
    async def link_options(payload: LinkIntent, request: Request):
        target = ready(request)
        target.start_manual(payload.trackId, edit_revision=payload.revision, generation=payload.generation)
        return target.projection()

    @router.post("/link/reset")
    async def link_reset(payload: LinkIntent, request: Request):
        target = ready(request)
        target.reset_link(payload.trackId, payload.revision, payload.generation)
        return target.projection()

    @router.post("/verify")
    async def verify(request: Request):
        target = ready(request)
        await target.verify()
        return target.projection()

    @router.post("/choose")
    async def choose(payload: MusicChoice, request: Request):
        target = ready(request)
        target.choose(payload.operationId, payload.stage, payload.choiceId)
        return target.projection()

    return router
