"""Receive overlapping relative TV volume frames on one Yaha Cloud connection."""

import asyncio
import json
from contextlib import asynccontextmanager

TV = "media_player.artem_native_tv"
MAX_IN_FLIGHT = 16
MAX_RECEIPTS = 128


def relative_step(request):
    if request.platform != "yandex" or request.action != "/user/devices/action":
        return None
    try:
        device, = json.loads(request.message)["payload"]["devices"]
        capability, = device["capabilities"]
        state = capability["state"]
        value = state["value"]
        if (device["id"] == TV and capability["type"] == "devices.capabilities.range"
                and state["instance"] == "volume" and state.get("relative") is True
                and type(value) in (int, float) and -100 <= value <= 100 and int(value) == value):
            return int(value)
    except (KeyError, TypeError, ValueError):
        pass
    return None


def error_response(request_id, code):
    return json.dumps({"request_id": request_id, "payload": {"devices": [{
        "id": TV, "action_result": {"status": "ERROR", "error_code": code},
    }]}})


@asynccontextmanager
async def volume_messages(socket, receipts):
    # Receipts belong to this CloudManager/account and survive WebSocket reconnections.
    active = {}

    def remember(request_id, step, response):
        receipts[request_id] = (step, response)
        receipts.move_to_end(request_id)
        if len(receipts) > MAX_RECEIPTS:
            receipts.popitem(last=False)

    async with asyncio.TaskGroup() as tasks:
        async def dispatch(request, respond):
            step = relative_step(request)
            if step is None:
                if active:
                    await asyncio.gather(*(task for _, task in tuple(active.values())))
                if not socket.closed:
                    await socket.send_str(await respond())
                return

            key = request.request_id
            if key in active:
                if active[key][0] != step:
                    await socket.send_str(error_response(key, "INVALID_ACTION"))
                return  # The first copy owns the reply for this request ID.
            if key in receipts:
                previous, response = receipts[key]
                await socket.send_str(response if previous == step else error_response(key, "INVALID_ACTION"))
                return
            if len(active) >= MAX_IN_FLIGHT:
                response = error_response(key, "DEVICE_BUSY")
                remember(key, step, response)
                await socket.send_str(response)
                return

            # Disconnection can interrupt a request after Android has applied it.
            unknown = error_response(key, "INTERNAL_ERROR")
            remember(key, step, unknown)

            async def finish():
                response = unknown
                try:
                    if socket.closed:
                        return
                    response = await respond()
                    if not socket.closed:
                        await socket.send_str(response)
                finally:
                    remember(key, step, response)
                    active.pop(key, None)

            task = tasks.create_task(finish())
            if not task.done():
                active[key] = (step, task)

        try:
            yield dispatch
        finally:
            if socket.closed:
                for key, (step, task) in tuple(active.items()):
                    if key not in receipts:
                        remember(key, step, error_response(key, "INTERNAL_ERROR"))
                    task.cancel()
