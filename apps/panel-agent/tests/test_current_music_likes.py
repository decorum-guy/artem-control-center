from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone

from panel_agent.music_likes import CurrentTrackLikes, RATING_TTL
from panel_agent.music_matching import Candidate
from panel_agent.station_playback import StationPlaybackCollector
from panel_agent.youtube_music import MusicAuthRequired, MusicSession, MusicUnavailable

NOW = datetime(2026, 11, 30, 10, 0, tzinfo=timezone.utc)
SONG = Candidate("ABCDEFGHIJK", "Тестовая песня", ("Тестовый артист",), "Альбом", 202)


class Yandex:
    def __init__(self):
        self.current = (1, 1)
        self.liked = {"1"}
        self.reads = 0
        self.error = None

    def version(self):
        return self.current

    async def _account(self):
        return "fixture-owner"

    async def liked_track_ids(self, _uid):
        self.reads += 1
        if self.error:
            raise self.error
        return set(self.liked)


class YouTube:
    def __init__(self):
        self.current = b"private-credential-version"
        self.find = [SONG]
        self.value = "none"
        self.searches = 0
        self.verifications = 0
        self.ratings = 0
        self.error = None
        self.rating_error = None
        self.wait = None

    def version(self):
        return self.current

    async def sign_in(self):
        if self.error:
            raise self.error
        return MusicSession(self.current, "fixture-token", "fixture-channel", "@example", 0)

    def require_current(self, session):
        if session.generation != self.current:
            raise MusicAuthRequired

    async def search(self, _session, _track):
        self.searches += 1
        return self.find

    async def verify_song(self, _session, _identity):
        self.verifications += 1
        return True

    async def rating(self, session, candidate):
        self.ratings += 1
        if self.wait:
            await self.wait.wait()
        self.require_current(session)
        if self.rating_error:
            raise self.rating_error
        assert candidate.video_id == SONG.video_id
        return self.value

    async def rate(self, *_):
        raise AssertionError("A rating read must never mutate the provider")


def setup():
    from types import SimpleNamespace

    clock, mono = [NOW], [100.0]
    station = StationPlaybackCollector(None, clock=lambda: clock[0])
    yandex, youtube = Yandex(), YouTube()
    save = SimpleNamespace(provider=youtube, saved={})
    reader = CurrentTrackLikes(station, yandex, save, clock=lambda: clock[0], monotonic=lambda: mono[0])
    return station, yandex, youtube, reader, clock, mono


async def observe(station, identity="1"):
    await station.update("playing", SONG.title, SONG.artist, track_key=identity, duration=202, album="Альбом")


async def settle(reader):
    await asyncio.gather(*tuple(reader.tasks.values()))


def test_existing_ratings_and_external_changes_are_read_without_writes_or_tab_fanout():
    async def run():
        station, yandex, youtube, reader, clock, mono = setup()
        await observe(station)
        first = reader.projection()
        assert first["yandex"]["state"] == "checking"
        assert first["youtube"]["state"] == "checking"
        for _ in range(8):
            reader.projection()
        await settle(reader)
        result = reader.projection()
        assert result["yandex"]["state"] == "liked"
        assert result["youtube"]["state"] == "not_liked"
        assert yandex.reads == youtube.ratings == youtube.searches == 1
        assert result["yandex"]["checkedAt"] == NOW.isoformat()
        assert result["generation"] != youtube.current.hex()

        # A native voice/app mutation is found without a panel write callback.
        yandex.liked.clear()
        youtube.value = "like"
        clock[0] += timedelta(seconds=RATING_TTL + 1)
        mono[0] += RATING_TTL + 1
        await observe(station)  # A fresh frame keeps the same recording current.
        reader.projection()
        await settle(reader)
        changed = reader.projection()
        assert changed["yandex"]["state"] == "not_liked"
        assert changed["youtube"]["state"] == "liked"
        assert yandex.reads == youtube.ratings == 2
        assert youtube.searches == youtube.verifications == 1  # Only the rating is reread.
        await reader.close()
    asyncio.run(run())


def test_failed_and_ambiguous_queries_never_claim_not_liked():
    async def run():
        station, yandex, youtube, reader, _, _ = setup()
        await observe(station)
        yandex.error = MusicUnavailable()
        youtube.find = [SONG, Candidate("ABCDEFGHIJL", SONG.title, SONG.artists, "Альбом", 202)]
        reader.projection()
        await settle(reader)
        result = reader.projection()
        assert result["yandex"] == {"state": "unavailable", "checkedAt": None}
        assert result["youtube"] == {"state": "ambiguous", "checkedAt": None}
        assert youtube.ratings == 0
        await reader.close()
    asyncio.run(run())


def test_missing_match_and_missing_auth_are_distinct():
    async def run():
        station, yandex, youtube, reader, _, _ = setup()
        await observe(station)
        youtube.find = []
        reader.projection()
        await settle(reader)
        assert reader.projection()["youtube"]["state"] == "no_match"
        youtube.current = b"new-account"
        youtube.error = MusicAuthRequired()
        yandex.current = None
        reader.projection()
        await settle(reader)
        value = reader.projection()
        assert value["youtube"]["state"] == value["yandex"]["state"] == "auth_required"
        await reader.close()
    asyncio.run(run())


def test_account_rotation_and_track_change_clear_confirmed_state_immediately():
    async def run():
        station, yandex, youtube, reader, _, _ = setup()
        await observe(station)
        youtube.value = "like"
        reader.projection()
        await settle(reader)
        before = reader.projection()
        youtube.current = b"another-account"
        youtube.value = "none"
        youtube.wait = asyncio.Event()
        pending = reader.projection()
        assert pending["generation"] != before["generation"]
        assert pending["youtube"]["state"] == "checking"
        await asyncio.sleep(0)
        await observe(station, "2")
        switched = reader.projection()
        assert switched["trackId"] == "2" and switched["generation"] != pending["generation"]
        assert switched["youtube"]["state"] == "checking"
        youtube.wait.set()
        await settle(reader)
        assert reader.projection()["youtube"]["state"] == "not_liked"
        assert reader.projection()["yandex"]["state"] == "not_liked"
        await reader.close()
    asyncio.run(run())


def test_idle_stale_and_closed_reader_do_not_keep_a_current_like():
    async def run():
        station, _, _, reader, clock, _ = setup()
        await observe(station)
        reader.projection()
        await settle(reader)
        clock[0] += timedelta(minutes=2)
        result = reader.projection()
        assert result["trackId"] is None
        assert result["yandex"]["state"] == result["youtube"]["state"] == "unknown"
        await station.update("idle")
        assert reader.projection()["trackId"] is None
        await reader.close()
        await observe(station)
        assert reader.projection()["youtube"]["state"] == "unknown"
        assert not reader.tasks
    asyncio.run(run())


def test_confirmed_write_invalidates_a_read_that_started_before_the_write():
    async def run():
        station, _, youtube, reader, _, _ = setup()
        await observe(station)
        youtube.wait = asyncio.Event()
        reader.projection()
        await asyncio.sleep(0)
        reader.invalidate("youtube")
        youtube.value = "like"
        youtube.wait.set()
        reader.projection()
        await settle(reader)
        assert reader.projection()["youtube"]["state"] == "liked"
        await reader.close()
    asyncio.run(run())


def test_revoked_auth_and_unknown_ratings_clear_previous_like_instead_of_becoming_false():
    async def run():
        station, _, youtube, reader, clock, mono = setup()
        await observe(station)
        youtube.value = "like"
        reader.projection()
        await settle(reader)
        assert reader.projection()["youtube"]["state"] == "liked"
        youtube.rating_error = MusicAuthRequired()
        clock[0] += timedelta(seconds=RATING_TTL + 1)
        mono[0] += RATING_TTL + 1
        await observe(station)
        reader.projection()
        await settle(reader)
        assert reader.projection()["youtube"] == {"state": "auth_required", "checkedAt": None}

        youtube.rating_error = None
        youtube.value = "unknown-provider-value"
        reader.invalidate("youtube")
        reader.projection()
        await settle(reader)
        assert reader.projection()["youtube"] == {"state": "unavailable", "checkedAt": None}
        assert youtube.verifications == 1
        await reader.close()
    asyncio.run(run())
