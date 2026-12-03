"""Receive overlapping relative TV volume frames on one Yaha Cloud connection."""

import asyncio
import json
import logging
from contextlib import asynccontextmanager

TV = "media_player.artem_native_tv"
MAX_IN_FLIGHT = 16
MAX_RECEIPTS = 128
MAX_QUERIES = 4
_LOGGER = logging.getLogger(__name__)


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


def query_error(request, code):
    try:
        devices = [{"id": device["id"], "error_code": code}
                   for device in json.loads(request.message)["devices"]]
    except (ValueError, KeyError, TypeError):
        return json.dumps({"request_id": request.request_id})
    return json.dumps({"request_id": request.request_id, "payload": {"devices": devices}})


@asynccontextmanager
async def volume_messages(socket, receipts):
    # Receipts belong to this CloudManager/account and survive WebSocket reconnections.
    active = {}
    queries = set()

    def remember(request_id, step, response):
        receipts[request_id] = (step, response)
        receipts.move_to_end(request_id)
        if len(receipts) > MAX_RECEIPTS:
            receipts.popitem(last=False)

    async def send(response):
        if not socket.closed:
            try:
                await socket.send_str(response)
            except Exception:
                # A failed reply must not cancel unrelated requests or replay a write.
                _LOGGER.warning("Unable to deliver a YSH WebSocket response")

    async def read_state(request, respond):
        try:
            response = await respond()
        except Exception:
            response = query_error(request, "INTERNAL_ERROR")
        await send(response)

    async with asyncio.TaskGroup() as tasks:
        async def dispatch(request, respond):
            if request.platform == "yandex" and request.action == "/user/devices/query":
                # YSH reads the HA snapshot. It sees the last published device state
                # even if a relative step is awaiting Android confirmation.
                if len(queries) >= MAX_QUERIES:
                    await send(query_error(request, "DEVICE_BUSY"))
                else:
                    query = tasks.create_task(read_state(request, respond))
                    if not query.done():
                        queries.add(query)
                        query.add_done_callback(queries.discard)
                return

            step = relative_step(request)
            if step is None:
                if active:
                    await asyncio.gather(*(task for _, task in tuple(active.values())))
                if not socket.closed:
                    await send(await respond())
                return

            key = request.request_id
            if key in active:
                if active[key][0] != step:
                    await send(error_response(key, "INVALID_ACTION"))
                return  # The first copy owns the reply for this request ID.
            if key in receipts:
                previous, response = receipts[key]
                await send(response if previous == step else error_response(key, "INVALID_ACTION"))
                return
            if len(active) >= MAX_IN_FLIGHT:
                response = error_response(key, "DEVICE_BUSY")
                remember(key, step, response)
                await send(response)
                return

            unknown = error_response(key, "INTERNAL_ERROR")
            remember(key, step, unknown)

            async def finish():
                response = unknown
                try:
                    if socket.closed:
                        return
                    try:
                        response = await respond()
                    except Exception:
                        _LOGGER.warning("YSH relative volume outcome is unknown")
                    await send(response)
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
                for query in tuple(queries):
                    query.cancel()
                for key, (step, task) in tuple(active.items()):
                    if key not in receipts:
                        remember(key, step, error_response(key, "INTERNAL_ERROR"))
                    task.cancel()
