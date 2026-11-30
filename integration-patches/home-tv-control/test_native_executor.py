"""Run against a local copy of the pinned TV Executor after applying native-actions.patch."""

import importlib.util
import sys
import unittest
from types import ModuleType


def load_executor(path):
    module = ModuleType("tvctl")

    class ControlError(Exception):
        pass

    class DeviceUnavailable(ControlError):
        pass

    module.ControlError = ControlError
    module.DeviceUnavailable = DeviceUnavailable
    module.HAPP = "fixture.happ"
    module.TV = object
    sys.modules["tvctl"] = module
    spec = importlib.util.spec_from_file_location("native_tv_executor", path)
    executor = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(executor)
    return executor


class FakeTV:
    def __init__(self):
        self.effects = []
        self.screen = "off"
        self.volume = 5
        self.muted = False
        self.vpn = False
        self.audio_unavailable = False
        self.allow_vpn = True

    def connect(self):
        pass

    def snapshot(self, action):
        self.effects.append(action)
        self.screen = action.removeprefix("screen-")
        return {"screen": self.screen, "wakefulness": "awake"}

    def shell(self, command, *, timeout):
        if command.startswith("dumpsys audio"):
            if self.audio_unavailable:
                return "audio unreadable"
            return f"streamVolume:{self.volume} Muted: {str(self.muted).lower()} Min: 2 Max: 32"
        if command.startswith("dumpsys connectivity"):
            return "yes" if self.vpn else "no"
        if command.startswith("dumpsys window"):
            return "focus com.google.android.youtube.tv/MainActivity"
        self.effects.append(command)
        if command == "input keyevent KEYCODE_VOLUME_MUTE":
            self.muted = not self.muted
        elif command.startswith("cmd media_session volume"):
            self.volume = int(command.rsplit(" ", 1)[-1])
        elif "happ://connect_without_ui" in command:
            self.vpn = self.allow_vpn
        return "Status: ok"


class NativeExecutorTests(unittest.TestCase):
    def setUp(self):
        self.tv = FakeTV()
        self.executor = EXECUTOR.Executor(self.tv, {"adb_allowlist": []})

    def command(self, action, **params):
        return self.executor.command({"action": action, **params})

    def test_mute_is_idempotent_and_off_is_an_independent_target(self):
        for target in (True, True, False, False):
            status, payload = self.command("mute-set", muted=target)
            self.assertEqual(status, 200)
            self.assertIs(payload["audio"]["muted"], target)
        self.assertEqual(self.tv.effects, ["input keyevent KEYCODE_VOLUME_MUTE"] * 2)
        self.tv.audio_unavailable = True
        self.assertEqual(self.command("mute-set", muted=True), (502, {"outcome": "unconfirmed"}))
        self.assertEqual(len(self.tv.effects), 2)

    def test_volume_uses_observed_range_and_current_level(self):
        for percent, relative, expected in [(50, False, 17), (-10, True, 14), (3, True, 15),
                                              (100, True, 32), (3, True, 32), (0, False, 2)]:
            with self.subTest(percent=percent, relative=relative):
                status, payload = self.command("volume-percent", percent=percent, relative=relative)
                self.assertEqual(status, 200)
                self.assertEqual(payload["audio"]["volume"], expected)
        self.assertEqual(len(self.tv.effects), 5)
        with self.assertRaises(ValueError):
            self.command("volume-percent", percent=True, relative=False)

    def test_existing_screen_youtube_and_happ_sequence(self):
        self.assertEqual(self.command("screen-off"), (200, {"outcome": "confirmed", "screen": "off"}))
        status, youtube = self.command("youtube-start")
        self.assertEqual(status, 200)
        self.assertEqual(youtube["outcome"], "app-open")
        self.assertEqual(self.tv.effects[1], "screen-on")
        self.assertIn("com.google.android.youtube.tv", self.tv.effects[2])
        self.assertEqual(self.command("vpn-connect"), (200, {"outcome": "vpn-connected"}))
        self.assertEqual(self.command("vpn-connect"), (200, {"outcome": "vpn-already-connected"}))
        self.assertEqual(sum("happ://connect_without_ui" in effect for effect in self.tv.effects), 1)

    def test_busy_does_not_dispatch_or_replay(self):
        with self.executor.command_lock:
            self.assertEqual(self.command("mute-set", muted=True), (409, {"outcome": "busy"}))
        self.assertEqual(self.tv.effects, [])


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Pass the path of the patched scripts/tv_executor.py")
    EXECUTOR = load_executor(sys.argv.pop())
    unittest.main()
