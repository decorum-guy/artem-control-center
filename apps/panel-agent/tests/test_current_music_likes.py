from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock

import pytest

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

    def is_current(self, session):
        return self.current == session.generation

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
        updating = reader.projection()
        for name in ("yandex", "youtube"):
            assert updating[name] == {"state": "checking", "lastKnown": result[name]["state"], "checkedAt": NOW.isoformat()}
        await settle(reader)
        changed = reader.projection()
        assert changed["yandex"]["state"] == "not_liked"
        assert changed["youtube"]["state"] == "liked"
        assert yandex.reads == youtube.ratings == 2
        assert youtube.searches == youtube.verifications == 1  # Only the rating is reread.
        await reader.close()
    asyncio.run(run())


def test_failed_background_rating_keeps_observation_until_auth_changes():
    async def run():
        station, yandex, _, reader, clock, mono = setup()
        await observe(station)
        reader.projection()
        await settle(reader)
        clock[0] += timedelta(seconds=RATING_TTL + 1)
        mono[0] += RATING_TTL + 1
        await observe(station)
        yandex.error = MusicUnavailable()
        reader.projection()
        await settle(reader)
        assert reader.projection()["yandex"] == {"state": "unavailable", "lastKnown": "liked", "checkedAt": NOW.isoformat()}
        yandex.current = None
        assert reader.projection()["yandex"] == {"state": "checking", "checkedAt": None}
        await settle(reader)
        assert reader.projection()["yandex"] == {"state": "auth_required", "checkedAt": None}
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
        assert pending["youtube"] == {"state": "checking", "checkedAt": None}
        assert pending["yandex"] == before["yandex"]
        await asyncio.sleep(0)
        await observe(station, "2")
        switched = reader.projection()
        assert switched["trackId"] == "2" and switched["generation"] != pending["generation"]
        assert switched["youtube"] == switched["yandex"] == {"state": "checking", "checkedAt": None}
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


def test_warming_latest_only_and_restart_reuses_verified_account_cache(tmp_path):
    async def run():
        from types import SimpleNamespace
        path = tmp_path / "ratings.sqlite3"
        station, ya, yt, old, clock, _ = setup()
        await old.close()
        save = SimpleNamespace(provider=yt, saved={})
        make = lambda: CurrentTrackLikes(station, ya, save, path=path, clock=lambda: clock[0])
        reader = make()
        station.on_change = reader.on_playback_change
        await observe(station)
        await settle(reader)
        assert [yt.searches, yt.verifications, yt.ratings, ya.reads] == [1, 1, 1, 1]
        await observe(station)
        for _ in range(10):
            reader.projection()
        await settle(reader)
        await reader.close()
        reader = make()
        station.on_change = reader.on_playback_change
        reader.projection()
        await settle(reader)
        assert reader.projection()["youtube"]["state"] == "not_liked"
        assert [yt.searches, yt.verifications, yt.ratings, ya.reads] == [1, 1, 1, 1]
        yt.wait = asyncio.Event()
        await observe(station, "2")
        await asyncio.sleep(0)
        for identity in ("3", "4", "5"):
            await observe(station, identity)
            reader.projection()
        assert len(reader.tasks) <= 2 and len(reader.pending) <= 2
        yt.wait.set()
        await settle(reader)
        assert reader.projection()["trackId"] == "5"
        assert yt.searches <= 3 and ya.reads == 2  # one full account index per process
        await reader.close()
        path.write_bytes(b"damaged optional cache")
        reader = make()
        reader.projection()
        await settle(reader)
        assert reader.projection()["youtube"]["state"] == "not_liked"
        await reader.close()
    asyncio.run(run())


async def setup_writers(tmp_path):
    from panel_agent.access_policy import AccessPolicyStore
    from panel_agent.music_save import MusicSave
    from panel_agent.music_library import MusicLibrary

    station, ya, yt, old, clock, _ = setup()
    await old.close()
    ya.liked.clear()
    access = AccessPolicyStore(tmp_path / "access.json")
    access.set_profile("standard")
    save = MusicSave(station, yt, target="media_player.fixture", access=lambda: access,
                     writes=lambda: True, clock=lambda: clock[0])
    lib = MusicLibrary(station, ya, None, access=lambda: access, writes=lambda: True,
                       paired_track=save.paired_track)
    reader = lib.current_likes = CurrentTrackLikes(station, ya, save, clock=lambda: clock[0])
    station.on_change = reader.on_playback_change
    save.on_new_like = lib.invalidate_youtube_likes
    return station, ya, yt, reader, save, lib


def test_independent_readback_published_before_music_library_check(tmp_path):
    async def run():
        station, ya, yt, reader, save, lib = await setup_writers(tmp_path)
        verifying, release = asyncio.Event(), asyncio.Event()
        writes = []
        async def rate(session, candidate):
            writes.append("youtube")
            yt.value = "like"
        async def in_library(session, identity):
            verifying.set()
            await release.wait()
            return True
        async def ya_rate(uid, identity, may_send):
            assert may_send()
            writes.append("yandex")
            ya.liked.add(identity)
            return True
        yt.rate, yt.liked, ya.like_track = rate, in_library, ya_rate
        await observe(station)
        reader.projection()
        save.start_manual("1")
        await asyncio.wait_for(verifying.wait(), 2)
        assert reader.projection()["youtube"]["state"] == "liked"
        assert yt.searches == yt.verifications == 1 and yt.ratings == 2
        assert (await lib.like_captured(station.track, ya.version()))["status"] == "liked"
        assert reader.projection()["yandex"]["state"] == "liked" and ya.reads == 2
        release.set()
        await save.task
        reader.projection()
        await settle(reader)
        assert writes == ["youtube", "yandex"] and yt.ratings == ya.reads == 2
        assert save.paired_track(SONG.video_id) == "1"
        await reader.close()
    asyncio.run(run())


@pytest.mark.parametrize("provider", ["yandex", "youtube"])
def test_confirmed_write_survives_other_account_rotation_before_projection(tmp_path, provider):
    async def run():
        station, ya, yt, reader, save, lib = await setup_writers(tmp_path)
        await observe(station)
        await settle(reader)
        assert reader.projection()[provider]["state"] == "not_liked"

        if provider == "yandex":
            async def like(uid, identity, may_send):
                assert may_send()
                ya.liked.add(identity)
                yt.current = b"replacement-youtube-account"
                return True

            ya.like_track = AsyncMock(side_effect=like)
            assert await lib.like_captured(station.track, ya.version()) == {"status": "liked"}
            write = ya.like_track
        else:
            async def rate(session, candidate):
                assert candidate.video_id == SONG.video_id
                yt.value = "like"
                ya.current = (2, 2)

            yt.rate = AsyncMock(side_effect=rate)
            yt.liked = AsyncMock(return_value=True)
            save.start_manual("1")
            await save.task
            assert save.projection()["operation"]["status"] == "in_music"
            write = yt.rate

        assert reader.projection()[provider]["state"] == "liked"
        await settle(reader)
        assert reader.projection()[provider]["state"] == "liked"
        assert (ya.reads if provider == "yandex" else yt.ratings) == 2
        write.assert_awaited_once()
        await reader.close()
    asyncio.run(run())


@pytest.mark.parametrize("provider", ["yandex", "youtube"])
@pytest.mark.parametrize("changed", ["track", "replayed_track", "own_account"])
def test_late_publication_cannot_replace_current_observation(provider, changed):
    async def run():
        station, ya, yt, reader, clock, _ = setup()
        ya.liked.clear()
        await observe(station)
        captured = station.track
        version = (ya if provider == "yandex" else yt).version()
        reader.projection()
        await settle(reader)
        if changed in {"track", "replayed_track"}:
            await observe(station, "2")
            if changed == "replayed_track":
                clock[0] += timedelta(seconds=1)
                await observe(station, "1")
        elif provider == "yandex":
            ya.current = (2, 2)
        else:
            yt.current = b"new-account"

        # Test before and after the UI has seen the changed context.
        for _ in range(2):
            reader.publish(provider, captured, version, ("liked", NOW.isoformat()))
            assert reader.results[provider]["state"] == "not_liked"
            reader.projection()
            await settle(reader)
        assert reader.projection()[provider]["state"] == "not_liked"
        await reader.close()
    asyncio.run(run())
