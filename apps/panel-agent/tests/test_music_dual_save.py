from __future__ import annotations

import asyncio
from datetime import timedelta

import pytest
from fastapi import HTTPException

from panel_agent.alice_voice_feedback import AliceVoiceFeedback, music_result_phrase
from panel_agent.music_library import MusicLibrary
from panel_agent.music_save import BOTH_SCENARIOS, YANDEX_SCENARIOS, dispatch_scenario
from panel_agent.youtube_music import MusicUnavailable
from test_music_save import CATALOG, LIVE, SCENARIO, event, setup


class YandexWriter:
    def __init__(self):
        self.epoch = (1,)
        self.liked = set()
        self.writes = []
        self.wait = None
        self.started = asyncio.Event()
        self.timeout = False

    def version(self):
        return self.epoch

    async def _account(self):
        self.started.set()
        if self.wait is not None:
            await self.wait.wait()
        return "fixture-owner"

    async def liked_track_ids(self, _uid):
        return set(self.liked)

    async def like_track(self, _uid, identity, may_send):
        if not may_send():
            return False
        self.writes.append(identity)
        if not self.timeout:
            self.liked.add(identity)
        else:
            raise MusicUnavailable
        return True


def connect_yandex(station, bridge, access):
    provider = YandexWriter()
    library = MusicLibrary(station, provider, None, access=lambda: access, writes=lambda: True,
                           paired_track=lambda _: None)
    bridge.yandex_like = library.like_captured
    bridge.yandex_version = library.yandex_like_version
    bridge.yandex_allowed = library.can_like_yandex
    return provider, library


def connect_feedback(bridge):
    spoken = []

    async def local(phrase, may_send):
        if may_send():
            spoken.append(phrase)
            return True
        return False

    async def forbidden(*_):
        raise AssertionError("Music completion must not fall back to HA")

    bridge.feedback = AliceVoiceFeedback(forbidden, local_music_entity=bridge.target, speak_local=local)
    return spoken


async def song(station, identity="1"):
    await station.update("playing", CATALOG.title, CATALOG.artist, track_key=identity, duration=202)


def test_both_destinations_pin_same_track_before_any_await(tmp_path):
    async def run():
        station, youtube, bridge, clock, access = setup(tmp_path)
        yandex, library = connect_yandex(station, bridge, access)
        yandex.wait = asyncio.Event()
        await song(station)
        request = event(clock[0], scenario=next(iter(BOTH_SCENARIOS)))
        bridge.handle(request)
        await yandex.started.wait()
        clock[0] += timedelta(seconds=2)
        await station.update("playing", "Другая песня", "Другой артист", track_key="2", duration=240)
        yandex.wait.set()
        await bridge.task
        assert yandex.writes == ["1"]
        assert [track.source_id for track in youtube.searches] == ["1"]
        op = bridge.projection()["operation"]
        assert op["status"] == "liked_all" and op["trackId"] == "1"
        assert op["providerResults"] == {"yandex": "liked", "youtube": "in_music"}
        bridge.handle(request)
        assert yandex.writes == ["1"] and youtube.rates == 1
        await library.close()
    asyncio.run(run())


def test_yandex_voice_does_not_depend_on_youtube_configuration(tmp_path):
    async def run():
        station, _, bridge, clock, access = setup(tmp_path)
        yandex, _ = connect_yandex(station, bridge, access)
        bridge.provider = None
        await song(station)
        bridge.handle(event(clock[0], scenario=next(iter(YANDEX_SCENARIOS))))
        await bridge.task
        assert bridge.operation.status == "liked_yandex"
        assert yandex.writes == ["1"]
        assert bridge.projection()["canStart"] is False  # Existing button remains YouTube-only.
    asyncio.run(run())


def test_combined_partial_result_and_single_provider_not_found_are_spoken_once(tmp_path):
    async def run():
        station, youtube, bridge, clock, access = setup(tmp_path)
        yandex, _ = connect_yandex(station, bridge, access)
        spoken = connect_feedback(bridge)
        youtube.find = []
        await song(station)
        first = event(clock[0], scenario=next(iter(BOTH_SCENARIOS)))
        bridge.handle(first)
        await bridge.task
        await bridge.feedback.task
        assert bridge.operation.status == "partial"
        assert spoken == ["Сохраняю.", "В Яндексе поставила лайк, а в YouTube не нашла."]
        bridge.handle(first)
        assert yandex.writes == ["1"] and youtube.rates == 0
        bridge.handle(event(clock[0], "youtube-only", SCENARIO))
        await bridge.task
        await bridge.feedback.task
        assert spoken[-1] == "В YouTube не нашла."
        assert len(spoken) == 4
    asyncio.run(run())


def test_provider_rotation_during_first_destination_does_not_write_second_account(tmp_path):
    async def run():
        station, youtube, bridge, clock, access = setup(tmp_path)
        yandex, _ = connect_yandex(station, bridge, access)
        yandex.wait = asyncio.Event()
        await song(station)
        bridge.handle(event(clock[0], scenario=next(iter(BOTH_SCENARIOS))))
        await yandex.started.wait()
        youtube.version = b"new-account"
        yandex.wait.set()
        await bridge.task
        assert yandex.writes == ["1"] and youtube.rates == 0
        assert bridge.operation.status == "partial"
        assert bridge.operation.provider_results["youtube"] == "auth_required"
    asyncio.run(run())


def test_revoked_policy_blocks_both_and_uncertain_yandex_is_not_resent(tmp_path):
    async def run():
        station, youtube, bridge, clock, access = setup(tmp_path)
        yandex, _ = connect_yandex(station, bridge, access)
        yandex.wait = asyncio.Event()
        await song(station)
        bridge.handle(event(clock[0], scenario=next(iter(BOTH_SCENARIOS))))
        await yandex.started.wait()
        access.set_profile("read_only")
        yandex.wait.set()
        await bridge.task
        assert not yandex.writes and youtube.rates == 0
        assert bridge.operation.provider_results == {"yandex": "blocked", "youtube": "blocked"}

        access.set_profile("standard")
        yandex.timeout = True
        for identity in ("uncertain-first", "uncertain-repeat"):
            bridge.handle(event(clock[0], identity, next(iter(YANDEX_SCENARIOS))))
            await bridge.task
        assert yandex.writes == ["1"]
        assert bridge.operation.status == "unconfirmed"
    asyncio.run(run())


def test_youtube_choice_does_not_repeat_yandex_or_speak_after_manual_choice(tmp_path):
    async def run():
        station, youtube, bridge, clock, access = setup(tmp_path)
        yandex, _ = connect_yandex(station, bridge, access)
        spoken = connect_feedback(bridge)
        youtube.find = [CATALOG, LIVE]
        await song(station)
        bridge.handle(event(clock[0], scenario=next(iter(BOTH_SCENARIOS))))
        await bridge.task
        await bridge.feedback.task
        assert bridge.operation.status == "choose_version"
        assert "нужно выбрать версию" in spoken[-1]
        previous = list(spoken)
        bridge.choose(bridge.operation.id, "choose_version", CATALOG.video_id)
        await bridge.task
        assert bridge.operation.status == "liked_all"
        assert yandex.writes == ["1"] and youtube.rates == 1
        assert spoken == previous
    asyncio.run(run())


@pytest.mark.parametrize("fence", ["deadline", "track", "scenario", "scenario_without_tv"])
def test_completion_is_not_spoken_after_original_request_loses_context(tmp_path, fence):
    async def run():
        station, youtube, bridge, clock, _ = setup(tmp_path)
        spoken = connect_feedback(bridge)
        youtube.wait = asyncio.Event()
        await song(station)
        bridge.handle(event(clock[0]))
        await bridge.feedback.task
        if fence == "deadline":
            clock[0] += timedelta(seconds=46)
            await song(station)
        elif fence == "track":
            await station.update("playing", "Другая песня", "Другой", track_key="2")
        else:
            dispatch_scenario(event(clock[0], "tv-request", "Панель ТВ · YouTube"), bridge,
                              None if fence == "scenario_without_tv" else lambda _: None)
        youtube.wait.set()
        await bridge.task
        assert youtube.rates == 1
        assert spoken == ["Сохраняю."]
    asyncio.run(run())


def test_manual_save_has_no_early_or_final_voice_feedback(tmp_path):
    async def run():
        station, youtube, bridge, _, _ = setup(tmp_path)
        spoken = connect_feedback(bridge)
        await song(station)
        bridge.start_manual("1")
        await bridge.task
        assert bridge.operation.status == "in_music" and youtube.rates == 1
        assert spoken == [] and bridge.feedback.task is None
    asyncio.run(run())


def test_failure_wording_does_not_turn_auth_network_or_uncertain_into_not_found():
    for status in ("auth_required", "unavailable", "unconfirmed", "blocked"):
        spoken = music_result_phrase(("youtube",), {"youtube": status}, status)
        assert "не нашла" not in spoken
        assert "поставила лайк" not in spoken
    assert music_result_phrase(("youtube",), {"youtube": "no_match"}, "no_match") == "В YouTube не нашла."


def test_plain_native_like_is_not_one_of_the_custom_scenarios(tmp_path):
    station, _, bridge, clock, _ = setup(tmp_path)
    dispatch_scenario(event(clock[0], scenario="поставь лайк"), bridge, None)
    assert bridge.operation is None


def test_yandex_account_rotation_during_readback_does_not_claim_confirmed_success(tmp_path):
    async def run():
        station, _, bridge, clock, access = setup(tmp_path)
        yandex, _ = connect_yandex(station, bridge, access)
        reads = 0

        async def read(_uid):
            nonlocal reads
            reads += 1
            if reads == 2:
                yandex.epoch = (2,)
            return set(yandex.liked)

        yandex.liked_track_ids = read
        await song(station)
        bridge.handle(event(clock[0], scenario=next(iter(YANDEX_SCENARIOS))))
        await bridge.task
        assert yandex.writes == ["1"]
        assert bridge.operation.status == "unconfirmed"
    asyncio.run(run())


def test_projection_does_not_show_old_account_success_or_choices_as_current(tmp_path):
    async def run():
        station, youtube, bridge, clock, access = setup(tmp_path)
        yandex, _ = connect_yandex(station, bridge, access)
        await song(station)
        bridge.handle(event(clock[0], scenario=next(iter(BOTH_SCENARIOS))))
        await bridge.task
        assert bridge.projection()["operation"]["status"] == "liked_all"
        youtube.version = b"another-account"
        changed = bridge.projection()
        assert changed["operation"]["status"] == "partial"
        assert changed["operation"]["providerResults"] == {"yandex": "liked", "youtube": "auth_required"}
        assert changed["canChoose"] is False
        yandex.epoch = (2,)
        changed = bridge.projection()
        assert changed["operation"]["status"] == "auth_required"
        assert changed["operation"]["providerResults"] == {"yandex": "auth_required", "youtube": "auth_required"}
        assert changed["operation"]["options"] == []
    asyncio.run(run())


@pytest.mark.parametrize("stage", ["choose_source", "choose_version"])
def test_account_rotation_terminates_old_choice_and_allows_a_new_request(tmp_path, stage):
    async def run():
        station, youtube, bridge, clock, access = setup(tmp_path)
        yandex, _ = connect_yandex(station, bridge, access)
        await song(station)
        if stage == "choose_source":
            clock[0] += timedelta(seconds=1)
            await song(station, "2")
        else:
            youtube.find = [CATALOG, LIVE]
        bridge.handle(event(clock[0], scenario=next(iter(BOTH_SCENARIOS))))
        await bridge.task
        old = bridge.operation
        assert old.status == stage
        youtube.version = b"new-account"
        projection = bridge.projection()
        assert old.status == ("partial" if stage == "choose_version" else "auth_required")
        assert projection["canChoose"] is False and projection["canStart"] is True
        assert projection["operation"]["providerResults"]["youtube"] == "auth_required"
        if stage == "choose_version":
            assert projection["operation"]["providerResults"]["yandex"] == "liked"
        with pytest.raises(HTTPException, match="music_choice_expired"):
            bridge.choose(old.id, stage, "0" if stage == "choose_source" else CATALOG.video_id)
        assert youtube.rates == 0

        youtube.find = [CATALOG]
        bridge.start_manual("2" if stage == "choose_source" else "1")
        await bridge.task
        assert bridge.operation.id != old.id and bridge.operation.status == "in_music"
        assert youtube.rates == 1
        assert yandex.writes == ([] if stage == "choose_source" else ["1"])
    asyncio.run(run())
