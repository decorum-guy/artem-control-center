"""Contract of the bounded, relative-volume-only hook in the YSH cloud reader."""

import asyncio
import importlib.util
import json
from collections import OrderedDict
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

MODULE = Path(__file__).resolve().parents[3] / "integration-patches/home-assistant/config/custom_components/artem_native_devices/volume_cloud.py"
spec = importlib.util.spec_from_file_location("test_native_volume_cloud", MODULE)
cloud = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cloud)


def request(key="volume", value=1, *, target=cloud.TV, relative=True, platform="yandex"):
    state = {"instance": "volume", "relative": relative, "value": value}
    device = {"id": target, "capabilities": [{"type": "devices.capabilities.range", "state": state}]}
    return SimpleNamespace(platform=platform, action="/user/devices/action", request_id=key,
                           message=json.dumps({"payload": {"devices": [device]}}))


@pytest.mark.parametrize("params", [{"target": "light.panel"}, {"relative": False}, {"value": True},
                                    {"value": 101}, {"value": 1.5}, {"platform": "vk"}])
def test_other_commands_use_the_serial_cloud_path(params):
    assert cloud.relative_step(request(**params)) is None


def test_overload_and_disconnect_never_retry_uncertain_volume():
    async def check():
        socket = SimpleNamespace(closed=False, send_str=AsyncMock())
        receipts = OrderedDict()
        started = asyncio.Queue()
        applied = []

        async def change(key):
            applied.append(key)
            started.put_nowait(key)
            await asyncio.Event().wait()  # The device changed, the reply is lost.

        async with cloud.volume_messages(socket, receipts) as dispatch:
            for i in range(cloud.MAX_IN_FLIGHT):
                await dispatch(request(str(i)), lambda i=i: change(i))
                assert await asyncio.wait_for(started.get(), 1) == i
            overflow = AsyncMock()
            await dispatch(request("overflow"), overflow)
            refusal = json.loads(socket.send_str.await_args.args[0])
            assert refusal["payload"]["devices"][0]["action_result"]["error_code"] == "DEVICE_BUSY"
            overflow.assert_not_called()
            socket.closed = True

        next_socket = SimpleNamespace(closed=False, send_str=AsyncMock())
        repeat = AsyncMock()
        async with cloud.volume_messages(next_socket, receipts) as dispatch:
            await dispatch(request("0"), repeat)
        repeat.assert_not_called()
        result = json.loads(next_socket.send_str.await_args.args[0])
        assert result["payload"]["devices"][0]["action_result"] == {"status": "ERROR", "error_code": "INTERNAL_ERROR"}
        assert applied == list(range(cloud.MAX_IN_FLIGHT))
    asyncio.run(check())


@pytest.mark.parametrize("next_action", ["absolute", "mute", "pause", "play"])
def test_other_mutations_observe_previous_relative_result(next_action):
    async def check():
        socket = SimpleNamespace(closed=False, send_str=AsyncMock())
        release = asyncio.Event()
        async def relative():
            await release.wait()
            return "relative-result"
        absolute = AsyncMock(return_value="absolute-result")
        async with cloud.volume_messages(socket, OrderedDict()) as dispatch:
            await dispatch(request("relative"), relative)
            next_request = request("next", relative=False)
            if next_action != "absolute":
                payload = json.loads(next_request.message)
                payload["payload"]["devices"][0]["capabilities"] = [{
                    "type": "devices.capabilities.toggle",
                    "state": {"instance": "mute" if next_action == "mute" else "pause", "value": next_action != "play"},
                }]
                next_request.message = json.dumps(payload)
            barrier = asyncio.create_task(dispatch(next_request, absolute))
            await asyncio.sleep(0)
            absolute.assert_not_called()
            release.set()
            await asyncio.wait_for(barrier, 1)
        assert [call.args[0] for call in socket.send_str.await_args_list] == ["relative-result", "absolute-result"]
    asyncio.run(check())


@pytest.mark.skipif(not hasattr(asyncio, "eager_task_factory"), reason="Eager tasks require Python 3.12")
def test_immediate_cloud_responses_release_capacity_with_eager_tasks():
    async def check():
        socket = SimpleNamespace(closed=False, send_str=AsyncMock())
        loop = asyncio.get_running_loop()
        original_factory = loop.get_task_factory()
        loop.set_task_factory(asyncio.eager_task_factory)
        try:
            async with cloud.volume_messages(socket, OrderedDict()) as dispatch:
                for index in range(cloud.MAX_IN_FLIGHT + 2):
                    response = AsyncMock(return_value="confirmed")
                    await dispatch(request(str(index)), response)
                    response.assert_awaited_once()
            assert all(call.args == ("confirmed",) for call in socket.send_str.await_args_list)
        finally:
            loop.set_task_factory(original_factory)
    asyncio.run(check())


def state_query(key):
    return SimpleNamespace(platform="yandex", action="/user/devices/query", request_id=key,
                           message=json.dumps({"devices": [{"id": cloud.TV}]}))


def test_slow_state_reads_do_not_block_volume_or_consume_mutation_capacity():
    async def check():
        socket = SimpleNamespace(closed=False, send_str=AsyncMock())
        confirmed = 27
        release_read = asyncio.Event()
        release_step = asyncio.Event()
        received = asyncio.Queue()

        async def change():
            nonlocal confirmed
            received.put_nowait("step")
            await release_step.wait()
            confirmed += 1
            return "applied"

        async def read():
            last_published = confirmed
            received.put_nowait("query")
            await release_read.wait()
            return str(last_published)

        async with cloud.volume_messages(socket, OrderedDict()) as dispatch:
            await dispatch(request("first"), change)
            assert await asyncio.wait_for(received.get(), 1) == "step"
            for index in range(cloud.MAX_QUERIES):
                await asyncio.wait_for(dispatch(state_query(str(index)), read), 1)
                assert await asyncio.wait_for(received.get(), 1) == "query"
            await dispatch(state_query("overload"), read)
            failure = json.loads(socket.send_str.await_args.args[0])
            assert failure["payload"]["devices"] == [{"id": cloud.TV, "error_code": "DEVICE_BUSY"}]
            await dispatch(request("second"), change)
            assert await asyncio.wait_for(received.get(), 1) == "step"
            release_read.set()
            release_step.set()
        replies = [c.args[0] for c in socket.send_str.await_args_list]
        assert replies.count("27") == cloud.MAX_QUERIES
        assert replies.count("applied") == 2 and confirmed == 29

    asyncio.run(check())


@pytest.mark.parametrize("fault", ["respond", "send"])
def test_fault_in_an_applied_step_isolated_from_sibling_and_reconnect(fault):
    async def check():
        receipts = OrderedDict()
        started = asyncio.Event()
        release = asyncio.Event()
        changes = []

        async def sibling():
            changes.append("sibling")
            started.set()
            await release.wait()
            return "sibling-confirmed"

        async def failed():
            changes.append("failed")
            if fault == "respond":
                raise RuntimeError("lost confirmation after physical effect")
            return "known-confirmed"

        async def send(value):
            if value == "known-confirmed":
                raise ConnectionResetError("lost write of a known response")

        socket = SimpleNamespace(closed=False, send_str=AsyncMock(side_effect=send))
        async with cloud.volume_messages(socket, receipts) as dispatch:
            await dispatch(request("a"), sibling)
            await asyncio.wait_for(started.wait(), 1)
            await dispatch(request("b", -1), failed)
            await dispatch(request("a", -1), AsyncMock(side_effect=AssertionError))
            release.set()
        assert changes == ["sibling", "failed"]
        assert any('"INVALID_ACTION"' in c.args[0] for c in socket.send_str.await_args_list)
        assert receipts["a"] == (1, "sibling-confirmed")

        responder = AsyncMock()
        async with cloud.volume_messages(SimpleNamespace(closed=False, send_str=AsyncMock()), receipts) as push:
            await push(request("b", -1), responder)
        responder.assert_not_called()
        if fault == "respond":
            assert "INTERNAL_ERROR" in receipts["b"][1]
        else:
            assert receipts["b"][1] == "known-confirmed"

    asyncio.run(check())
