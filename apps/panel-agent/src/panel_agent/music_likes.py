"""One read-only warm-up per provider, shared with the verified write paths."""
from __future__ import annotations

import asyncio
from collections import OrderedDict
from contextlib import suppress
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
import time
from uuid import uuid4

from .music_like_cache import (FAILURE_TTL, MATCH_TTL, NEGATIVE_TTL, RATING_TTL, VERIFIED_TTL,
                               LikeCache, ManualLinks, decode_candidate, encode_candidate, track_key)
from .music_matching import Track, match
from .youtube_music import MusicAuthRequired, MusicUnavailable


class CurrentTrackLikes:
    def __init__(self, station, yandex, music, *, clock=lambda: datetime.now(timezone.utc),
                 monotonic=time.monotonic, path: Path | None = None):
        self.station, self.yandex, self.music = station, yandex, music
        self.clock, self.monotonic = clock, monotonic
        self.cache = LikeCache(path, clock)
        self.links = ManualLinks(path)
        self.failure_since = {}
        self.index = None
        self.context = None
        self.generation = uuid4().hex
        self.results = {p: self._result("unknown") for p in ("yandex", "youtube")}
        self.expires = dict.fromkeys(self.results, 0.0)
        self.epochs = dict.fromkeys(self.results, 0)
        self.locks = {p: asyncio.Lock() for p in self.results}
        self.tasks: dict[str, asyncio.Task] = {}
        self.pending = {}
        self.failures = {p: OrderedDict() for p in self.results}
        self.closed = False
        if music is not None:
            music.current_likes = self

    @staticmethod
    def _result(state, stamp=None):
        return {"state": state, "checkedAt": stamp}

    def _track(self):
        state, track = self.station.state, self.station.track
        if not state or state.status not in {"playing", "paused"} or not track or not track.source_id:
            return None
        return self.station.displayed_track(track.source_id, self.clock())

    @staticmethod
    def _track_context(track):
        return (track.source_id, track.generation, track.title, track.artist, track.duration, track.album) if track else None

    def _provider_version(self, name):
        if name == "yandex":
            return self.yandex.version() if self.yandex else None
        provider = self.music.provider if self.music else None
        version = getattr(provider, "version", None)
        return version() if callable(version) else version

    def _key(self, track):
        return self._track_context(track), self._provider_version("yandex"), self._provider_version("youtube")

    def invalidate(self, name):
        self.epochs[name] += 1
        self.failures[name].clear()
        self.failure_since.pop(name, None)
        self.expires[name] = 0
        self.results[name] = self._result("unknown")
        self.pending.pop(name, None)

    async def on_playback_change(self):
        if self._key(self._track()) != self.context:
            self.projection()

    def projection(self):
        track = self._track()
        key = self._key(track)
        if key != self.context:
            for n, name in enumerate(self.results, 1):
                if self.context and self.context[n] != key[n]:
                    self.cache.clear_provider(name)
                    if name == "yandex":
                        self.index = None
                if not self.context or self.context[0] != key[0] or self.context[n] != key[n]:
                    self.invalidate(name)
            self.context, self.generation = key, uuid4().hex
        if track and not self.closed:
            for name in self.results:
                if self.monotonic() < self.expires[name]:
                    continue
                self.pending[name] = (track, key, self.epochs[name])
                previous = self.results[name]
                if previous["state"] in {"unknown", "liked", "not_liked"} or "lastKnown" in previous:
                    self.results[name] = self._refresh_result("checking", previous)
                if name not in self.tasks or self.tasks[name].done():
                    self.tasks[name] = asyncio.create_task(self._drain(name), name=f"current-like-{name}")
        link = None
        revision = None
        if track and track.source_id:
            try:
                revision, candidate = self.links.read(track.source_id)
                if candidate:
                    link = {"id": candidate.video_id, "title": candidate.title, "artist": candidate.artist,
                            "origin": "manual"}
            except (sqlite3.Error, ValueError, OSError):
                pass  # Keep Yandex independently available. YouTube reads fail closed.
        return {"link": link, "linkRevision": revision, "trackId": track.source_id if track else None, "generation": self.generation,
                **{name: value.copy() for name, value in self.results.items()}}

    async def _drain(self, name):
        while name in self.pending and not self.closed:
            track, context, epoch = self.pending.pop(name)
            async with self.locks[name]:
                if self.epochs[name] != epoch or self.monotonic() < self.expires[name]:
                    continue
                try:
                    if name == "yandex":
                        if self.yandex is None or context[1] is None:
                            raise MusicAuthRequired
                        account = await self.yandex._account()
                        result = await self.yandex_rating(account, track, context[1])
                    else:
                        provider = self.music.provider if self.music else None
                        if provider is None or context[2] is None:
                            raise MusicAuthRequired
                        session = await provider.sign_in()
                        if session.generation != context[2]:
                            raise MusicAuthRequired
                        candidate, choices = await self.youtube_match(session, track)
                        if candidate is None:
                            result = ("ambiguous" if choices else "no_match", None)
                        elif not await self.youtube_verify(session, candidate):
                            result = ("linked_unavailable" if self.links.read(track.source_id)[1] else "no_match", None)
                        else:
                            result = await self.youtube_rating(session, candidate)
                except MusicAuthRequired:
                    result = ("auth_required", None)
                except Exception:
                    result = ("unavailable", None)
                current = self._key(self._track())
                provider_index = 1 if name == "yandex" else 2
                if self.epochs[name] == epoch and current[0] == context[0] and current[provider_index] == context[provider_index]:
                    self._display(name, result)

    def _refresh_result(self, state, previous):
        known = previous.get("lastKnown", previous["state"])
        if known in {"liked", "not_liked"} and previous["checkedAt"]:
            return {"state": state, "checkedAt": previous["checkedAt"], "lastKnown": known,
                    **({"persistentFailure": True} if previous.get("persistentFailure") else {})}
        return self._result(state)

    def _display(self, name, result):
        state, stamp = result
        ttl = FAILURE_TTL if not stamp else max(0, RATING_TTL - (self.clock()-datetime.fromisoformat(stamp)).total_seconds())
        self.results[name] = (self._refresh_result(state, self.results[name]) if state == "unavailable"
                              else self._result(state, stamp))
        if state == "unavailable":
            since = self.failure_since.setdefault(name, self.monotonic())
            if self.monotonic() - since >= FAILURE_TTL:
                self.results[name]["persistentFailure"] = True
        else:
            self.failure_since.pop(name, None)
        self.expires[name] = self.monotonic() + ttl

    def publish(self, name, track, version, result, *, link_revision=None):
        if name == "youtube" and link_revision is not None and self.links.read(track.source_id)[0] != link_revision:
            return
        now = self._track()
        if now is None or self.context is None or now.started_at != track.started_at:
            return
        captured = self._track_context(track)
        if captured != self.context[0] or captured != self._track_context(now):
            return
        provider_index = 1 if name == "yandex" else 2
        if version != self.context[provider_index] or version != self._provider_version(name):
            return
        self.epochs[name] += 1
        self.pending.pop(name, None)
        self._display(name, result)

    async def _read_stage(self, name, key, read, *, force=False):
        failures = self.failures[name]
        failure = failures.get(key)
        if not force and failure and self.monotonic() < failure[0]:
            raise failure[1]()
        try:
            result = await read()
        except (MusicUnavailable, MusicAuthRequired) as exc:
            failures[key] = (self.monotonic() + FAILURE_TTL, type(exc))
            failures.move_to_end(key)
            if len(failures) > 64:
                failures.popitem(last=False)
            raise
        failures.pop(key, None)
        return result

    async def yandex_rating(self, uid, track, version, *, force=False):
        if self.yandex.version() != version:
            raise MusicAuthRequired
        identity = track_key(track)
        item = self.cache.get("yandex", uid, "rating", identity)
        if not force and item and item[0] in ("liked", "not_liked"):
            return item
        stamp = self.clock()
        cached = self.index
        if force or not cached or cached[:2] != (uid, version) or not 0 <= (stamp - cached[2]).total_seconds() < RATING_TTL:
            ids = await self._read_stage("yandex", (version, uid, "index"), lambda: self.yandex.liked_track_ids(uid), force=force)
            if self.yandex.version() != version:
                raise MusicAuthRequired
            stamp = self.clock()
            self.index = (uid, version, stamp, ids)
        else:
            stamp, ids = cached[2:]
        return self.cache.put("yandex", uid, "rating", identity,
                              "liked" if track.source_id in ids else "not_liked", RATING_TTL, observed=stamp)

    def link(self, session, track):
        revision, candidate = self.links.read(track.source_id)
        if not revision and track.source_id:
            legacy = self.cache.legacy_choice(session.channel_id, track)
            if legacy:
                revision = self.links.change(track.source_id, 0, legacy)
                candidate = legacy
        return revision, candidate

    async def youtube_match(self, session, track):
        self.music.provider.require_current(session)
        _, manual = self.link(session, track)
        if manual:
            return manual, []
        return await self.catalog_match(session, track)

    async def catalog_match(self, session, track, *, refresh=False):
        provider = self.music.provider
        provider.require_current(session)
        identity, account = track_key(track), session.channel_id
        existing = self.cache.get("youtube", account, "catalog-v2", identity)
        if existing and not refresh:
            with suppress(ValueError, TypeError, IndexError):
                single, options = existing[0]
                if isinstance(options, list) and len(options) <= 8:
                    return decode_candidate(single) if single is not None else None, [decode_candidate(x) for x in options]
        rows = await self._read_stage("youtube", (session.generation, identity, "search"), lambda: provider.search(session, track), force=refresh)
        candidate, choices = match(track, rows)
        provider.require_current(session)
        self.cache.put("youtube", account, "catalog-v2", identity,
                       [encode_candidate(candidate) if candidate else None, [encode_candidate(c) for c in choices]],
                       MATCH_TTL if candidate else NEGATIVE_TTL)
        return candidate, choices

    def update_link(self, track, revision, candidate):
        new_revision = self.links.change(track.source_id, revision, candidate)
        if self.context and self.context[0] and self.context[0][0] == track.source_id:
            self.invalidate("youtube")
            self.generation = uuid4().hex
        return new_revision

    async def youtube_verify(self, session, candidate):
        provider = self.music.provider
        provider.require_current(session)
        key = ("youtube", session.channel_id, "verified", candidate.video_id)
        item = self.cache.get(*key)
        if item and type(item[0]) is bool:
            return item[0]
        verified = await self._read_stage("youtube", (session.generation, candidate.video_id, "verify"),
                                          lambda: provider.verify_song(session, candidate.video_id))
        provider.require_current(session)
        self.cache.put(*key, verified, VERIFIED_TTL if verified else NEGATIVE_TTL)
        return verified

    async def youtube_rating(self, session, candidate, *, force=False):
        provider = self.music.provider
        provider.require_current(session)
        key = ("youtube", session.channel_id, "rating", candidate.video_id)
        item = self.cache.get(*key)
        if not force and item and item[0] in ("liked", "not_liked"):
            return item
        rating = await self._read_stage("youtube", (session.generation, candidate.video_id, "rating"),
                                        lambda: provider.rating(session, candidate), force=force)
        provider.require_current(session)
        if rating not in ("like", "none", "dislike"):
            raise MusicUnavailable
        return self.cache.put(*key, "liked" if rating == "like" else "not_liked", RATING_TTL)

    async def close(self):
        self.closed = True
        self.pending.clear()
        for task in self.tasks.values():
            task.cancel()
        await asyncio.gather(*self.tasks.values(), return_exceptions=True)
        self.tasks.clear()
        self.cache.close()
        self.links.close()
