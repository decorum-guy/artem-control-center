import asyncio
from datetime import timedelta
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException

from panel_agent.music_like_cache import (CHOICE_TTL, MATCH_TTL, LinkChanged, encode_candidate, track_key)
from panel_agent.music_likes import CurrentTrackLikes
from panel_agent.music_matching import Candidate
from test_music_save import CATALOG, LIVE, setup

FOUR = Candidate(CATALOG.video_id, CATALOG.title, ("Артист", "Гость", "Третий", "Четвёртый"), None, 202)


async def song(station, identity="1", artist="Артист"):
    await station.update("playing", CATALOG.title, artist, track_key=identity, duration=202)


def test_manual_comparison_survives_timeout_replay_and_restart_without_carrying_account_like(tmp_path):
    async def run():
        station, provider, save, clock, _ = setup(tmp_path)
        db = tmp_path / "ratings.sqlite3"
        provider.find = [FOUR]
        reader = CurrentTrackLikes(station, None, save, clock=lambda: clock[0], path=db)
        await song(station)
        save.start_manual("1")
        await save.task
        op = save.operation
        assert op.status == "choose_version" and op.versions == [FOUR]
        clock[0] += timedelta(minutes=4)
        await song(station, "2")
        assert save.projection()["operation"]["id"] == op.id
        assert save.task.done() and not reader.locks["youtube"].locked()
        save.choose(op.id, "choose_version", FOUR.video_id)
        await save.task
        assert provider.rates == 1 and reader.links.read("1") == (1, FOUR)
        assert reader.links.read("2") == (0, None)
        with pytest.raises(HTTPException):
            save.choose(op.id, "choose_version", FOUR.video_id)
        reader.cache.clear_provider("youtube")
        await reader.close()
        db.unlink()
        provider.version = b"another-account"
        provider.rating_state = "none"
        clock[0] += timedelta(days=10)
        await song(station, artist="Артист, Изменённые метаданные")
        reader = CurrentTrackLikes(station, None, save, clock=lambda: clock[0], path=db)
        reader.projection()
        await asyncio.gather(*reader.tasks.values())
        value = reader.projection()
        assert value["link"]["id"] == FOUR.video_id and value["youtube"]["state"] == "not_liked"
        assert len(provider.searches) == 1 and provider.rates == 1
        provider.verify_song = AsyncMock(return_value=False)
        reader.cache.clear_provider("youtube")
        reader.invalidate("youtube")
        reader.projection()
        await asyncio.gather(*reader.tasks.values())
        assert reader.projection()["youtube"]["state"] == "linked_unavailable"
        assert reader.links.read("1") == (1, FOUR) and len(provider.searches) == 1
        await reader.close()
    asyncio.run(run())


def test_edit_and_reset_are_revision_checked_and_never_rate_either_video(tmp_path):
    async def run():
        station, provider, save, clock, _ = setup(tmp_path)
        reader = CurrentTrackLikes(station, None, save, clock=lambda: clock[0], path=tmp_path/"likes.db")
        await song(station)
        reader.update_link(station.track, 0, FOUR)
        provider.find = [CATALOG, LIVE]
        generation = reader.projection()["generation"]
        save.start_manual("1", edit_revision=1, generation=generation)
        await save.task
        comparison = save.operation
        assert comparison.status == "choose_version"
        save.choose(comparison.id, comparison.status, LIVE.video_id)
        await save.task
        assert comparison.status == "link_saved" and reader.links.read("1") == (2, LIVE)
        with pytest.raises(LinkChanged):
            reader.update_link(station.track, 1, FOUR)
        generation = reader.projection()["generation"]
        save.reset_link("1", 2, generation)
        assert reader.links.read("1") == (3, None)
        reader.publish("youtube", station.track, provider.version, ("liked", clock[0].isoformat()), link_revision=2)
        assert reader.results["youtube"]["state"] != "liked"
        with pytest.raises(HTTPException):
            save.reset_link("1", 2, generation)
        assert provider.rates == 0
        await reader.close()
    asyncio.run(run())


def test_only_identifiable_manual_cache_rows_migrate_and_reset_is_durable(tmp_path):
    async def run():
        station, provider, save, clock, _ = setup(tmp_path)
        reader = CurrentTrackLikes(station, None, save, clock=lambda: clock[0], path=tmp_path/"likes.db")
        session = await provider.sign_in()
        await song(station)
        track = station.track
        key = ("youtube", session.channel_id, "match", track_key(track))
        stored = [encode_candidate(FOUR), []]
        reader.cache.put(*key, stored, MATCH_TTL)
        assert reader.link(session, track) == (0, None)
        reader.cache.put(*key, stored, CHOICE_TTL)
        assert reader.link(session, track) == (1, FOUR)
        reader.update_link(track, 1, None)
        assert reader.link(session, track) == (2, None)
        await reader.close()
    asyncio.run(run())


def test_failed_persistence_or_changed_account_never_continues_the_like(tmp_path):
    async def run():
        _, provider, save, clock, _ = setup(tmp_path)
        station = save.station
        reader = CurrentTrackLikes(station, None, save, clock=lambda: clock[0], path=tmp_path/"likes.db")
        await song(station)
        provider.find = [FOUR]
        save.start_manual("1")
        await save.task
        op = save.operation
        provider.version = b"new"
        with pytest.raises(HTTPException):
            save.choose(op.id, "choose_version", FOUR.video_id)
        save.start_manual("1")
        await save.task
        op = save.operation
        reader.links._db().execute("PRAGMA query_only=ON")
        save.choose(op.id, "choose_version", FOUR.video_id)
        await save.task
        assert op.status == "link_unavailable" and reader.links.read("1") == (0, None)
        assert provider.rates == 0
        await reader.close()
    asyncio.run(run())


def test_detached_comparison_cannot_preempt_live_writer_or_restore_reset_link(tmp_path):
    async def run():
        station, provider, save, clock, _ = setup(tmp_path)
        reader = CurrentTrackLikes(station, None, save, clock=lambda: clock[0], path=tmp_path/"likes.db")
        await song(station)
        provider.find = [FOUR]
        save.start_manual("1")
        await save.task
        old = save.operation
        clock[0] += timedelta(minutes=3)
        await song(station, "2")
        provider.wait = asyncio.Event()
        save.start_manual("2")
        new = save.operation
        with pytest.raises(HTTPException, match="music_busy"):
            save.choose(old.id, "choose_version", FOUR.video_id)
        provider.wait.set()
        await save.task
        assert save.operation is new
        reader.update_link(old.track, 0, LIVE)
        reader.update_link(old.track, 1, None)
        clock[0] += timedelta(minutes=3)
        with pytest.raises(HTTPException, match="link_changed"):
            save.choose(old.id, "choose_version", FOUR.video_id)
        assert reader.links.read("1") == (2, None)
        assert provider.rates == 0
        await reader.close()
    asyncio.run(run())


def test_late_automatic_rating_cannot_colour_a_different_manual_recording(tmp_path):
    async def run():
        station, provider, save, clock, _ = setup(tmp_path)
        reader = CurrentTrackLikes(station, None, save, clock=lambda: clock[0], path=tmp_path/"likes.db")
        await song(station, artist=CATALOG.artist)
        started, release = asyncio.Event(), asyncio.Event()

        async def rating(_session, candidate):
            if candidate.video_id == CATALOG.video_id:
                started.set()
                await release.wait()
                return "like"
            return "none"

        provider.rating = rating
        reader.projection()
        await asyncio.wait_for(started.wait(), 1)
        reader.update_link(station.track, 0, LIVE)
        assert reader.projection()["youtube"].get("lastKnown") is None
        release.set()
        await asyncio.gather(*reader.tasks.values())
        assert reader.projection()["youtube"]["state"] == "not_liked"
        assert reader.links.read("1") == (1, LIVE)
        assert provider.rates == 0
        await reader.close()
    asyncio.run(run())
