"""From the actual HA gateway to the patched HTTP handler and a controlled Android TV.

Run with Panel Agent dependencies and one argument: the patched tv_executor.py.
"""

import asyncio
from datetime import datetime, timezone
import importlib.util
from pathlib import Path
import sys
import tempfile
from threading import Event
import time
from types import SimpleNamespace
import unittest

import test_native_executor as http_fixture

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "apps/panel-agent/src"))
from panel_agent.alice_native_devices import AliceNativeDevices, COMMAND_EVENT, RESULT_EVENT
from panel_agent.tv_api import TVExecutorClient

gateway_file = ROOT / "integration-patches/home-assistant/config/custom_components/artem_native_devices/native_gateway.py"
spec = importlib.util.spec_from_file_location("native_gateway", gateway_file)
gateway_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gateway_module)


class YouTubeRouteTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.http = http_fixture.NativeExecutorHttpTests()
        self.http.setUp()
        self.addCleanup(self.http.doCleanups)
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        token = Path(temp.name) / "bearer"
        token.write_text(self.http.token)
        self.client = TVExecutorClient(token, self.http.server.server_port)
        self.commands, self.receipts = [], []
        self.gateway = gateway_module.NativeGateway(self.send)
        self.bridge = AliceNativeDevices(
            tv=self.client, rog=SimpleNamespace(device=SimpleNamespace(configured=False, observed_health=lambda **_: None)),
            enabled=lambda: True, subscribed=lambda: True, publish=self.publish,
            access=SimpleNamespace(authorize=lambda *a, **k: SimpleNamespace(allowed=True),
                                   audit_capability=lambda *a, **k: None),
        )
        self.addAsyncCleanup(self.bridge.close)
        self.addCleanup(self.gateway.close)
        self.http.executor.refresh()
        await self.bridge._publish_state()

    def send(self, payload):
        self.commands.append(payload)
        self.bridge.handle({"event_type": COMMAND_EVENT, "data": payload, "origin": "LOCAL",
                            "time_fired": datetime.now(timezone.utc).isoformat(), "context": {"id": "fixture"}})

    async def publish(self, event, payload):
        if event == RESULT_EVENT:
            self.receipts.append(payload)
            self.gateway.result(payload)
        else:
            self.gateway.state(payload)

    async def launch(self, *, confirm, lose_post=False):
        shell = self.http.tv.shell
        intents = []
        release = Event()
        self.addCleanup(release.set)

        def android(command, *, timeout):
            if command.startswith("am start"):
                intents.append(command)
                if not release.wait(7):
                    raise AssertionError("fixture did not release Android")
                if confirm:
                    shell(command, timeout=timeout)
                raise OSError("the reply to the single intent was lost")
            return shell(command, timeout=timeout)

        self.http.tv.shell = android
        invoke = self.client.invoke
        posts = []

        def transport(command=None):
            code, result = invoke(command)
            if command:
                posts.append(command.action)
                if lose_post and code == 202:
                    return 503, {"outcome": "unconfirmed"}
            return code, result

        self.client.invoke = transport
        started = time.monotonic()
        try:
            await asyncio.wait_for(self.gateway.execute("youtube-start"), 1.65)
            self.assertEqual(self.gateway.outcomes["youtube-start"], "running")
            self.assertNotEqual(self.http.tv.focus.split("/")[0], "com.google.android.youtube.tv")
            with self.assertRaisesRegex(gateway_module.NativeDeviceError, "busy"):
                await self.gateway.execute("youtube-start")
            self.send(self.commands[0])  # duplicate HA delivery, same request
            if confirm and not lose_post:
                await asyncio.sleep(4.2)
                self.assertEqual(self.gateway.outcomes["youtube-start"], "running")
        finally:
            release.set()
        await asyncio.wait_for(self.bridge._jobs["tv"], 5)
        terminal = "confirmed" if confirm else "unconfirmed"
        self.assertEqual(self.gateway.outcomes["youtube-start"], terminal)
        request_id = self.commands[0]["request_id"]
        self.assertEqual(self.receipts, [{"request_id": request_id, "outcome": outcome}
                                        for outcome in ("accepted", terminal)])
        self.assertEqual(self.http.status()["nativeYoutube"], {"requestId": request_id, "outcome": terminal})
        self.assertEqual(self.http.tv.screen, "on")
        self.assertEqual(self.http.tv.focus.startswith("com.google.android.youtube.tv/"), confirm)
        self.assertEqual(self.http.post(action="youtube-launch", request_id=request_id)[0], 409)
        self.assertEqual(posts, ["youtube-launch"])
        self.assertEqual(len(intents), 1)
        if confirm and not lose_post:
            self.assertGreater(time.monotonic() - started, 4)

    async def test_slow_single_intent_confirmed_after_gateway_returns(self):
        await self.launch(confirm=True)

    async def test_lost_http_reply_recovers_receipt_by_read_only(self):
        await self.launch(confirm=True, lose_post=True)

    async def test_android_never_confirms_after_acceptance(self):
        await self.launch(confirm=False)


if __name__ == "__main__":
    http_fixture.EXECUTOR = http_fixture.load_executor(sys.argv.pop(1))
    unittest.main()
