"""Run against a local copy of the pinned TV Executor after applying native-actions.patch."""

import importlib.util
import json
from queue import Queue
from subprocess import TimeoutExpired
from threading import Event, Thread
from time import monotonic, perf_counter, sleep
import sys
import unittest
from types import ModuleType, SimpleNamespace
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen


def load_executor(path):
    module = ModuleType("tvctl")

    class ControlError(Exception):
        pass

    class DeviceUnavailable(ControlError):
        pass

    module.BOARD = ("fixture-device", "fixture-name", "fixture-board")
    module.ControlError = ControlError
    module.DeviceUnavailable = DeviceUnavailable
    module.HAPP = "fixture.happ"
    module.TV = object
    sys.modules["tvctl"] = module
    spec = importlib.util.spec_from_file_location("native_tv_executor", path)
    executor = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(executor)
    return executor


def session_record(package, tag, uid, state=3, actions=6, *, active=True):
    return (f"  {tag} {package}/{tag} (userId=0)\n"
            f"    ownerPid=80, ownerUid={uid}, userId=0\n    active={str(active).lower()}\n"
            f"    state=PlaybackState {{state={state}, actions={actions}\n")


def media_stack(*sessions):
    return ("Media button session is fixture.player/movie (userId=0)\n"
            f"Sessions Stack - have {len(sessions)} sessions:\n" + "".join(sessions))


class FakeTV:
    def __init__(self):
        self.effects = []
        self.screen = "off"
        self.focus = "fixture.home/Home"
        self.volume = 5
        self.muted = False
        self.vpn = False
        self.audio_unavailable = False
        self.allow_vpn = True
        self.playback = None
        self.media_actions = 6
        self.board = ("fixture-device", "fixture-name", "fixture-board")

    def connect(self):
        pass

    def guard_payload(self, _addresses):
        return "fixture-guard"

    def snapshot(self, action=None, payload=None):
        if action is None:
            return {"screen": self.screen, "wakefulness": "Awake", "vpn_connected": str(self.vpn).lower(),
                    "happ_stopped": "false", "policy": "enabled", "adb_guard": "active", "boot_id": "test-boot"}
        self.effects.append(action)
        self.screen = action.removeprefix("screen-")
        return {"screen": self.screen, "wakefulness": "awake"}

    def shell(self, command, *, timeout):
        if command.startswith("getprop ro.product.device;") and "dumpsys media_session" in command:
            media = self.shell(command[command.index("dumpsys media_session"):], timeout=timeout)
            return "\n".join((*self.board, media))
        if command.startswith("dumpsys media_session"):
            return (media_stack(session_record("fixture.player", "movie", 100, self.playback, self.media_actions))
                    if self.playback is not None else media_stack())
        if command.startswith("dumpsys audio"):
            if self.audio_unavailable:
                return "audio unreadable"
            return f"streamVolume:{self.volume} Muted: {str(self.muted).lower()} Min: 2 Max: 32"
        if command.startswith("dumpsys connectivity"):
            return "yes" if self.vpn else "no"
        if command.startswith("dumpsys window"):
            return f"mCurrentFocus=Window{{abc u0 {self.focus}}}"
        self.effects.append(command)
        if "cmd media_session dispatch" in command:
            pause = command.endswith(" pause")
            if self.media_actions & (2 if pause else 4):
                self.playback = 2 if pause else 3
        if command.startswith("am start") and " -p com.google.android.youtube.tv" in command:
            self.focus = "com.google.android.youtube.tv/MainActivity"
        elif command == "input keyevent KEYCODE_VOLUME_MUTE":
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

    def test_only_readable_active_default_player_with_unique_tag_is_selected(self):
        default = session_record("fixture.player", "movie", 100)
        self.assertIs(EXECUTOR.active_media(media_stack(default)).paused, False)
        for records in [[], [session_record("fixture.player", "movie", 100, active=False)],
                        [default, session_record("fixture.other", "movie", 102)],
                        [session_record("fixture.other", "different", 102)],
                        [session_record("fixture.player", "movie", 100, state=6)]]:
            with self.subTest(records=records):
                self.assertIsNone(EXECUTOR.active_media(media_stack(*records)))
        self.assertIsNotNone(EXECUTOR.active_media(media_stack(default, session_record("fixture.other", "other", 102))))

    def test_lost_dispatch_response_only_reads_and_replacement_player_cannot_confirm(self):
        self.tv.playback = 3
        real_shell = self.tv.shell
        def lose_reply(command, *, timeout):
            output = real_shell(command, timeout=timeout)
            if "cmd media_session dispatch" in command:
                raise EXECUTOR.ControlError("fixture lost acknowledgement")
            return output
        with patch.object(self.tv, "shell", lose_reply):
            self.assertEqual(self.command("media-pause"), (200, {"outcome": "confirmed", "mediaPaused": True}))
        self.assertEqual(len(self.tv.effects), 1)
        self.tv.effects.clear()
        def changed_owner(command, *, timeout):
            output = real_shell(command, timeout=timeout)
            return output.replace("ownerUid=100", "ownerUid=101") if self.tv.effects else output
        with patch.object(self.tv, "shell", changed_owner):
            self.assertEqual(self.command("media-play"), (502, {"outcome": "unconfirmed"}))
        self.assertEqual(len(self.tv.effects), 1)

    def test_media_state_expires_independently_of_screen_and_clears_on_missing_session(self):
        self.tv.playback = 3
        self.executor.refresh()
        self.assertIs(self.executor.status()["mediaPaused"], False)
        self.executor.media_observed_at -= EXECUTOR.STATE_TTL + 1
        self.command("screen-on")
        self.assertIsNone(self.executor.status()["mediaPaused"])
        self.tv.playback = 2
        self.executor.read_media()
        self.assertIs(self.executor.status()["mediaPaused"], True)
        self.tv.playback = None
        self.executor.read_media()
        self.assertIsNone(self.executor.status()["mediaPaused"])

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


class NativeExecutorHttpTests(unittest.TestCase):
    def setUp(self):
        self.tv = FakeTV()
        executor = EXECUTOR.Executor(self.tv, {"adb_allowlist": []})
        self.executor = executor
        executor.monitor = executor.restore_monitor = lambda: None
        server_type = EXECUTOR.ThreadingHTTPServer
        ready = Queue()

        def create_server(address, handler):
            server = server_type(address, handler)
            ready.put(server)
            return server

        self.token = "local-http-test-bearer"
        with patch.object(EXECUTOR, "ThreadingHTTPServer", create_server):
            self.thread = Thread(target=EXECUTOR.serve, args=(executor, 0, self.token), daemon=True)
            self.thread.start()
            self.server = ready.get(timeout=3)
        self.addCleanup(self.stop_server)

    def stop_server(self):
        self.server.shutdown()
        self.thread.join(timeout=3)

    def post(self, **payload):
        url = f"http://127.0.0.1:{self.server.server_port}/v1/tv/command"
        request = Request(url, json.dumps(payload).encode(), {
            "Authorization": "Bearer " + self.token, "Content-Type": "application/json",
        })
        return self.request(request)

    def request(self, request):
        try:
            response = urlopen(request, timeout=3)
        except HTTPError as error:
            response = error
        with response:
            return response.code, json.load(response)

    def receipt(self, key, *, authorized=True):
        url = f"http://127.0.0.1:{self.server.server_port}/v1/tv/receipts/{key}"
        headers = {"Authorization": "Bearer " + self.token} if authorized else {}
        return self.request(Request(url, headers=headers))

    def test_api30_individual_media_keys_require_their_own_action_bit(self):
        for mask in (512, 514, 516, 6):
            for pause in (True, False):
                action = "media-pause" if pause else "media-play"
                for async_receipt in (False, True):
                    key = f"{mask * 4 + 2 * pause + async_receipt:032x}"
                    params = {"request_id": key} if async_receipt else {}
                    self.tv.media_actions = mask
                    self.tv.playback = 3 if pause else 2
                    self.tv.effects.clear()
                    self.executor.refresh()
                    with self.subTest(mask=mask, action=action, receipt=async_receipt):
                        code, result = self.post(action=action, **params)
                        if mask & (2 if pause else 4):
                            self.assertEqual(code, 202 if async_receipt else 200)
                            if async_receipt:
                                until = monotonic() + 1
                                while self.receipt(key)[1]["outcome"] == "running" and monotonic() < until:
                                    sleep(0.01)
                                self.assertIs(self.receipt(key)[1]["observed"], pause)
                            self.assertEqual(len(self.tv.effects), 1)
                        else:
                            self.assertEqual((code, result["outcome"]), (409, "unsupported"))
                            self.assertEqual(self.tv.effects, [])
                            if async_receipt:
                                self.assertIs(result["reserved"], False)
                                self.assertEqual(self.receipt(key), (200, result))
                            else:
                                self.assertEqual(self.receipt(key)[0], 404)
                        # Same-state requests need no individual transport key.
                        self.tv.playback = 2 if pause else 3
                        self.tv.effects.clear()
                        self.assertEqual(self.post(action=action)[0], 200)
                        self.assertEqual(self.tv.effects, [])

    def test_windows_adb_line_endings_preserve_playback_receipts(self):
        self.tv.playback = 3
        original_shell = self.tv.shell

        def windows_adb(command, *, timeout):
            output = original_shell(command, timeout=timeout)
            if "dumpsys media_session" in command:
                return "\r\n".join(output.splitlines())
            return output

        with patch.object(self.tv, "shell", windows_adb):
            self.executor.refresh()
            for index, (action, paused, acceptance) in enumerate((
                ("media-pause", True, 202),
                ("media-pause", True, 200),
                ("media-play", False, 202),
                ("media-play", False, 200),
            ), start=1):
                key = f"{index:032x}"
                self.assertEqual(self.post(action=action, request_id=key)[0], acceptance)
                deadline = monotonic() + EXECUTOR.TARGET_READBACK + 1
                code, receipt = self.receipt(key)
                while receipt["outcome"] == "running" and monotonic() < deadline:
                    sleep(0.01)
                    code, receipt = self.receipt(key)
                self.assertEqual((code, receipt["outcome"]), (200, "confirmed"))
                self.assertIs(receipt["observed"], paused)

        self.assertEqual([effect for effect in self.tv.effects if "media_session dispatch" in effect],
                         ["cmd media_session dispatch pause", "cmd media_session dispatch play"])

    def test_target_receipt_is_private_and_bound_to_the_id_and_boolean(self):
        self.executor.refresh()
        key = "a" * 32
        self.assertIn(self.receipt(key, authorized=False)[0], (401, 403))
        code, proof = self.post(action="mute-set", muted=False, request_id=key)
        self.assertEqual((code, proof["outcome"], proof["observed"]), (200, "confirmed", False))
        self.assertEqual(self.receipt(key), (200, proof))
        self.assertEqual(self.post(action="mute-set", muted=False, request_id=key), (200, proof))
        self.assertEqual(self.post(action="mute-set", muted=True, request_id=key)[0], 409)
        self.assertEqual(self.post(action="media-play", request_id=key)[0], 409)
        self.assertEqual(self.tv.effects, [])

    def test_board_mismatch_at_admission_never_accepts_a_key(self):
        self.tv.playback = 3
        self.executor.refresh()
        self.tv.board = ("wrong", "fixture-name", "fixture-board")
        key = "d" * 32
        code, result = self.post(action="media-pause", request_id=key)
        self.assertEqual((code, result["outcome"], result["reserved"]), (502, "unconfirmed", False))
        self.assertEqual(self.receipt(key), (200, result))
        self.assertEqual(self.tv.effects, [])

    def test_short_read_before_admission_recovers_without_extra_dispatch(self):
        self.tv.playback = 2
        self.executor.refresh()
        shell = self.tv.shell
        for index, action in enumerate(("media-pause", "media-play")):
            with self.subTest(action=action):
                attempts = []

                def short_once(command, *, timeout):
                    if command.startswith("getprop "):
                        attempts.append(timeout)
                        if len(attempts) == 1:
                            return "\n".join((*self.tv.board, "Sessions Stack - have 1 sessions:"))
                    return shell(command, timeout=timeout)

                key = f"{index + 100:032x}"
                with patch.object(self.tv, "shell", side_effect=short_once):
                    code, payload = self.post(action=action, request_id=key)
                self.assertEqual(code, 200 if action == "media-pause" else 202)
                self.assertEqual(len(attempts), 2)
                self.assertLessEqual(attempts[1], EXECUTOR.TARGET_PREFLIGHT)
                deadline = monotonic() + 2
                while self.receipt(key)[1]["outcome"] == "running" and monotonic() < deadline:
                    sleep(0.01)
                self.assertEqual(self.receipt(key)[1]["outcome"], "confirmed")
                self.post(action=action, request_id=key)
                self.assertEqual(self.tv.effects, [] if action == "media-pause" else ["cmd media_session dispatch play"])

    def test_unreadable_admission_has_sanitized_reason_and_no_key(self):
        self.tv.playback = 2
        self.executor.refresh()
        valid = media_stack(session_record("fixture.player", "movie", 1))

        def timeout_error():
            try:
                raise TimeoutExpired("private host", 1.2)
            except TimeoutExpired as cause:
                raise EXECUTOR.ControlError("private diagnostic detail") from cause

        cases = [
            ("board-mismatch", lambda: "wrong\nname\nboard\n" + valid, 1),
            ("board-incomplete", lambda: "one", 2),
            ("snapshot-incomplete", lambda: "\n".join((*self.tv.board, valid.replace("1 sessions", "2 sessions"))), 2),
            ("snapshot-incomplete", lambda: "\n".join((*self.tv.board, valid.split("    state=")[0])), 2),
            ("snapshot-incomplete", lambda: "\n".join((*self.tv.board, valid.replace("state=PlaybackState {state=3, actions=6", "state=PlaybackState {"))), 2),
            ("snapshot-incomplete", lambda: "\n".join((*self.tv.board, valid.replace("fixture.player/movie (userId=0)", "incomplete", 1))), 2),
            ("adb-timeout", timeout_error, 2),
        ]
        for index, (reason, observation, count) in enumerate(cases):
            with self.subTest(reason=reason), patch.object(self.tv, "shell", side_effect=lambda *a, **k: observation()) as read:
                key = f"{index + 200:032x}"
                code, receipt = self.post(action="media-pause", request_id=key)
                self.assertEqual((code, receipt["reserved"], receipt["reason"]), (502, False, reason))
                self.assertEqual(self.receipt(key), (200, receipt))
                self.assertEqual(read.call_count, count)
                self.assertNotIn("private", str(receipt))
                self.assertEqual(self.tv.effects, [])
        with patch.object(EXECUTOR, "TARGET_PREFLIGHT", 0), patch.object(
                self.tv, "shell", side_effect=EXECUTOR.ControlError("private detail")) as read:
            code, receipt = self.post(action="media-pause", request_id="9" * 32)
        self.assertEqual((code, receipt["reason"], read.call_count), (502, "adb-read-error", 1))
        self.assertEqual(self.tv.effects, [])

    def test_real_absence_is_not_retried_or_replaced_by_last_paused_state(self):
        self.tv.playback = 2
        self.executor.refresh()
        output = "\n".join((*self.tv.board, "Media button session is null", "Sessions Stack - have 0 sessions:"))
        with patch.object(self.tv, "shell", return_value=output) as read:
            code, receipt = self.post(action="media-pause", request_id="0" * 32)
        self.assertEqual((code, receipt["outcome"], receipt["reserved"]), (409, "no-media", False))
        self.assertEqual(read.call_count, 1)
        self.assertEqual(self.tv.effects, [])

    def test_slow_read_of_existing_playback_target_needs_no_key(self):
        self.tv.playback = 2
        self.executor.refresh()
        key = "b" * 32
        with patch.object(EXECUTOR, "TARGET_PREFLIGHT", 0):
            code, result = self.post(action="media-pause", request_id=key)
        self.assertEqual((code, result["outcome"], result["observed"]), (200, "confirmed", True))
        self.assertEqual(self.receipt(key), (200, result))
        self.assertEqual(self.tv.effects, [])

    def test_transient_read_error_after_accepted_recovers_without_second_key(self):
        self.tv.playback = 3
        self.executor.refresh()
        shell = self.tv.shell
        failed = False

        def fail_first_readback(command, *, timeout):
            nonlocal failed
            if not failed and self.tv.effects and command.startswith("dumpsys media_session"):
                failed = True
                raise EXECUTOR.ControlError("temporary read timeout")
            return shell(command, timeout=timeout)

        key = "c" * 32
        with patch.object(self.tv, "shell", fail_first_readback):
            self.assertEqual(self.post(action="media-pause", request_id=key)[0], 202)
            until = monotonic() + 2
            while self.receipt(key)[1]["outcome"] == "running" and monotonic() < until:
                sleep(.02)
            result = self.receipt(key)[1]
        self.assertTrue(failed)
        self.assertEqual((result["outcome"], result["observed"]), ("confirmed", True))
        self.assertEqual(self.post(action="media-pause", request_id=key), (200, result))
        self.assertEqual(self.tv.effects, ["cmd media_session dispatch pause"])

    def test_slow_device_check_expires_without_accepting_or_dispatching(self):
        self.executor.refresh()
        key = "1" * 32
        entered, release = Event(), Event()
        def verify_device():
            entered.set()
            release.wait(2)
        self.tv.connect = verify_device
        response = Queue()
        with patch.object(EXECUTOR, "TARGET_PREFLIGHT", 0):
            worker = Thread(target=lambda: response.put(self.post(action="mute-set", muted=True, request_id=key)))
            worker.start()
            try:
                self.assertTrue(entered.wait(1))
                self.assertEqual(self.receipt(key)[1]["outcome"], "checking")
                self.assertEqual(self.post(action="mute-set", muted=True, request_id=key)[1]["outcome"], "checking")
                self.assertEqual(self.post(action="media-play", request_id="2" * 32), (409, {"outcome": "busy"}))
            finally:
                release.set()
                worker.join(2)
        code, result = response.get(timeout=1)
        self.assertEqual((code, result["outcome"], result["reserved"]), (503, "unconfirmed", False))
        self.assertEqual(self.receipt(key), (200, result))
        self.assertEqual(self.tv.effects, [])

    def test_bounded_receipts_do_not_reexecute_an_evicted_id(self):
        self.executor.refresh()
        with patch.object(EXECUTOR, "MAX_TARGET_RECEIPTS", 2):
            for n in range(3):
                self.assertEqual(self.post(action="mute-set", muted=False, request_id=f"{n:032x}")[0], 200)
            self.assertEqual(len(self.executor.target_receipts), 2)
            self.assertEqual(self.receipt("0" * 32)[0], 404)
            self.assertEqual(self.post(action="mute-set", muted=True, request_id="0" * 32)[0], 409)
            self.assertEqual(self.tv.effects, [])

    def test_receipt_readback_publishes_actual_stream_level_together_with_mute(self):
        self.executor.refresh()
        shell = self.tv.shell
        def hardware_volume(command, *, timeout):
            output = shell(command, timeout=timeout)
            if command.startswith("dumpsys audio") and self.tv.muted:
                return output.replace("streamVolume:5", "streamVolume:2")
            return output
        self.tv.shell = hardware_volume
        key = "d" * 32
        self.assertEqual(self.post(action="mute-set", muted=True, request_id=key)[0], 202)
        until = monotonic() + 1
        while self.receipt(key)[1]["outcome"] == "running" and monotonic() < until:
            sleep(.01)
        self.assertIs(self.receipt(key)[1]["observed"], True)
        state = self.executor.status()
        self.assertEqual((state["muted"], state["volume"]), (True, 2))
        self.executor.audio_observed_at -= EXECUTOR.STATE_TTL
        self.assertEqual(self.post(action="screen-on")[0], 200)
        state = self.executor.status()
        self.assertEqual((state["muted"], state["volume"]), (None, None))

    def test_native_mute_and_volume_over_http(self):
        for target in (True, False):
            with self.subTest(muted=target):
                status, result = self.post(action="mute-set", muted=target)
                self.assertEqual(status, 200)
                self.assertIs(result["audio"]["muted"], target)
        for percent, relative, level in [(50, False, 17), (-10, True, 14), (10, True, 17)]:
            with self.subTest(percent=percent, relative=relative):
                status, result = self.post(action="volume-percent", percent=percent, relative=relative)
                self.assertEqual(status, 200)
                self.assertEqual(result["audio"]["volume"], level)

    def test_media_over_http_confirms_targets_without_double_dispatch(self):
        self.assertEqual(self.post(action="media-play"), (409, {"outcome": "no-media"}))
        with self.executor.command_lock:
            self.assertEqual(self.post(action="media-pause"), (409, {"outcome": "busy"}))
        self.tv.playback = 3
        for action, target in [("media-pause", True), ("media-pause", True), ("media-play", False), ("media-play", False)]:
            self.assertEqual(self.post(action=action), (200, {"outcome": "confirmed", "mediaPaused": target}))
        self.assertEqual(self.tv.effects, ["cmd media_session dispatch pause", "cmd media_session dispatch play"])

    def test_unsupported_player_and_uncertain_readback_do_not_repeat(self):
        self.tv.playback = 3
        with patch.object(self.tv, "shell", return_value=media_stack(session_record("fixture.player", "movie", 100, actions=0))):
            self.assertEqual(self.post(action="media-pause"), (409, {"outcome": "unsupported"}))
            self.assertEqual(self.post(action="media-play"), (409, {"outcome": "unsupported"}))
            self.assertIsNone(self.executor.media_paused)
        shell = self.tv.shell
        def disconnected_after_key(command, *, timeout):
            if command.startswith("dumpsys media_session") and self.tv.effects:
                raise EXECUTOR.DeviceUnavailable("fixture offline")
            return shell(command, timeout=timeout)
        with patch.object(self.tv, "shell", disconnected_after_key):
            self.assertEqual(self.post(action="media-pause"), (502, {"outcome": "unconfirmed"}))
        self.assertEqual(self.tv.effects, ["cmd media_session dispatch pause"])

    def test_pinned_playback_readback_waits_through_transient_snapshots_once(self):
        for action, target, initial in (("media-pause", True, 3), ("media-play", False, 2)):
            with self.subTest(action=action):
                self.tv.effects.clear()
                self.tv.playback = initial
                shell = self.tv.shell
                observations = iter((
                    "Media button session is null\nSessions Stack - have 0 sessions:\n",
                    media_stack(session_record("fixture.player", "movie", 100, state=6)),
                    media_stack(session_record("fixture.player", "movie", 100, state=2 if target else 3, actions=0))
                    .replace("fixture.player/movie (userId=0)\n", "null\n", 1),
                ))

                def momentarily_missing(command, *, timeout):
                    if command.startswith("dumpsys media_session") and self.tv.effects:
                        return next(observations)
                    return shell(command, timeout=timeout)

                with patch.object(self.tv, "shell", momentarily_missing):
                    self.assertEqual(self.post(action=action), (200, {"outcome": "confirmed", "mediaPaused": target}))
                self.assertEqual(self.tv.effects, ["cmd media_session dispatch " + action.removeprefix("media-")])

    def test_replaced_playback_session_cannot_confirm_the_previous_one(self):
        self.tv.playback = 3
        shell = self.tv.shell
        replacement_reads = 0

        def replaced(command, *, timeout):
            nonlocal replacement_reads
            if command.startswith("dumpsys media_session") and self.tv.effects:
                replacement_reads += 1
                return media_stack(session_record("fixture.player", "movie", 999, state=2))
            return shell(command, timeout=timeout)

        with patch.object(self.tv, "shell", replaced):
            self.assertEqual(self.post(action="media-pause"), (502, {"outcome": "unconfirmed"}))
        self.assertEqual(replacement_reads, 1)
        self.assertEqual(self.tv.effects, ["cmd media_session dispatch pause"])

    def test_invalid_types_ranges_and_extra_fields_do_not_touch_tv(self):
        for payload in [
            {"action": "mute-set", "muted": 1},
            {"action": "mute-set", "muted": "false"},
            {"action": "mute-set", "muted": False, "app": "youtube"},
            {"action": "volume-percent", "percent": True, "relative": False},
            {"action": "volume-percent", "percent": 5.0, "relative": False},
            {"action": "volume-percent", "percent": 5, "relative": "false"},
            {"action": "volume-percent", "percent": -1, "relative": False},
            {"action": "volume-percent", "percent": 5, "relative": True, "volume": 5},
            {"action": "volume-steps", "steps": [1, True]},
            {"action": "volume-steps", "steps": []},
            {"action": "volume-steps", "steps": [1] * 17},
            {"action": "volume-steps", "steps": [101]},
            {"action": "volume-steps", "steps": [-1], "relative": True},
            {"action": "media-play", "url": "https://example.invalid/"},
            {"action": "media-pause", "app": "youtube"},
        ]:
            with self.subTest(payload=payload):
                self.assertEqual(self.post(**payload), (400, {"outcome": "invalid"}))
        self.assertEqual(self.tv.effects, [])

    def test_volume_bursts_over_http_use_order_rounding_and_both_limits(self):
        # STREAM_MUSIC spans 2..32. A 1% press must still move one physical step.
        for start, steps, expected in [(5, [1, 1, 1, 1], 9), (9, [-1, -1, -1, -1], 5),
                                       (5, [1, -1, 1, -1], 5), (32, [1, 1, -1], 31),
                                       (2, [-1, 1], 3), (6, [10, -1, 3], 9)]:
            with self.subTest(start=start, steps=steps):
                self.tv.volume = start
                self.tv.effects.clear()
                code, result = self.post(action="volume-steps", steps=steps)
                self.assertEqual((code, result["outcome"], result["audio"]["volume"], self.tv.volume),
                                 (200, "confirmed", expected, expected))
                self.assertEqual(len(self.tv.effects), int(start != expected))

    def test_lost_readback_after_batch_write_does_not_repeat_the_write(self):
        shell = self.tv.shell
        def lose_audio_after_set(command, *, timeout):
            output = shell(command, timeout=timeout)
            if command.startswith("cmd media_session volume"):
                self.tv.audio_unavailable = True
            return output
        self.tv.shell = lose_audio_after_set
        self.assertEqual(self.post(action="volume-steps", steps=[1, 1]), (502, {"outcome": "unconfirmed"}))
        self.assertEqual(self.tv.volume, 7)
        self.assertEqual(len(self.tv.effects), 1)


    def status(self):
        return self.request(Request(f"http://127.0.0.1:{self.server.server_port}/v1/tv/status",
                                    headers={"Authorization": "Bearer " + self.token}))[1]

    def test_native_youtube_preserves_current_app_after_blanking_and_on_repeat(self):
        self.tv.focus = "com.google.android.youtube.tv/MainActivity"
        self.assertEqual(self.tv.screen, "off")
        for _ in range(2):
            code, result = self.post(action="youtube-start")
            self.assertEqual((code, result["outcome"], self.tv.screen), (200, "app-open", "on"))
            self.assertFalse(result["playbackConfirmed"])
        self.assertEqual(self.tv.effects, ["screen-on", "screen-on"])

    def test_native_youtube_confirms_late_focus_after_lost_launch_reply(self):
        shell = self.tv.shell
        focus = iter(["mCurrentFocus=Window{1 u0 fixture.home/Home}", "mCurrentFocus=null",
                      "mCurrentFocus=Window{2 u0 com.google.android.youtube.tv/MainActivity}"])

        def transitioning(command, *, timeout):
            if command.startswith("dumpsys window"):
                return next(focus)
            result = shell(command, timeout=timeout)
            if command.startswith("am start"):
                raise EXECUTOR.ControlError("lost reply after dispatch")
            return result

        self.tv.shell = transitioning
        code, result = self.post(action="youtube-start")
        self.assertEqual((code, result["outcome"]), (200, "app-open"))
        self.assertEqual(sum(cmd.startswith("am start") for cmd in self.tv.effects), 1)

    def test_native_youtube_requires_exact_observed_focus_even_if_android_accepts(self):
        shell = self.tv.shell

        def wrong_app(command, *, timeout):
            if command.startswith("dumpsys window"):
                return "mCurrentFocus=Window{abc u0 com.google.android.youtube.tv.other/MainActivity}"
            return shell(command, timeout=timeout)

        self.tv.shell = wrong_app
        self.assertEqual(self.post(action="youtube-start"), (502, {"outcome": "unconfirmed"}))
        self.assertEqual(sum(cmd.startswith("am start") for cmd in self.tv.effects), 1)

    def test_native_youtube_requires_verified_screen_before_using_focus(self):
        self.tv.focus = "com.google.android.youtube.tv/MainActivity"
        with patch.object(self.tv, "snapshot", return_value={"screen": "off", "wakefulness": "Awake"}):
            self.assertEqual(self.post(action="youtube-start"), (502, {"outcome": "unconfirmed"}))
        self.assertEqual(self.tv.effects, [])

    def test_phone_link_still_dispatches_while_youtube_is_focused(self):
        self.tv.focus = "com.google.android.youtube.tv/MainActivity"
        code, result = self.post(action="open-link", app="youtube", url="https://youtu.be/0123456789A")
        self.assertEqual((code, result["outcome"], result["linkRequested"]), (200, "app-open", True))
        self.assertEqual(sum("android.intent.action.VIEW" in cmd for cmd in self.tv.effects), 1)

    def test_native_vpn_http_reserves_executor_before_returning_and_reports_late(self):
        self.executor.publish({"availability": "online", "vpn": False}, perf_counter())
        release = Event()
        connect_happ = self.executor.connect_happ

        def delayed_connect():
            assert release.wait(5)
            return connect_happ()

        self.executor.connect_happ = delayed_connect
        try:
            request_id = "a" * 32
            started = monotonic()
            self.assertEqual(self.post(action="vpn-start", request_id=request_id),
                             (202, {"outcome": "accepted", "requestId": request_id}))
            self.assertLess(monotonic() - started, 1)
            self.assertFalse(self.status()["vpn"])
            self.assertEqual(self.status()["nativeVpn"]["outcome"], "running")
            self.assertEqual(self.post(action="vpn-start", request_id="b" * 32), (409, {"outcome": "busy"}))
            self.assertEqual(self.post(action="screen-on"), (409, {"outcome": "busy"}))
            release.set()
            deadline = monotonic() + 2
            while self.status()["nativeVpn"]["outcome"] == "running" and monotonic() < deadline:
                sleep(.01)
            self.assertEqual(self.status()["nativeVpn"], {"requestId": request_id, "outcome": "confirmed"})
            self.assertTrue(self.status()["vpn"])
            self.assertEqual(self.post(action="vpn-start", request_id=request_id), (409, {"outcome": "busy"}))
            self.assertEqual(sum("happ://connect_without_ui" in effect for effect in self.tv.effects), 1)
        finally:
            release.set()

    def test_stalled_vpn_poll_inside_one_windows_tick_cannot_undo_newer_observation(self):
        # Simulate the coarse clock on the installed Windows Python. A full poll
        # has already read False when the separate command observes a connection.
        one_tick = SimpleNamespace(monotonic=lambda: 400.0, sleep=sleep, perf_counter=perf_counter)
        captured, release = Event(), Event()
        original_snapshot = self.tv.snapshot

        def stalled_snapshot(action=None, payload=None):
            snapshot = original_snapshot(action, payload)
            captured.set()
            release.wait(5)
            return snapshot

        with patch.object(EXECUTOR, "time", one_tick):
            self.executor.refresh()
            with patch.object(self.tv, "snapshot", stalled_snapshot):
                poll = Thread(target=self.executor.refresh)
                poll.start()
                try:
                    self.assertTrue(captured.wait(2))
                    self.assertEqual(self.post(action="vpn-connect"), (200, {"outcome": "vpn-connected"}))
                finally:
                    release.set()
                    poll.join(2)
                self.assertFalse(poll.is_alive())
            self.assertIs(self.status()["vpn"], True)
            self.tv.vpn = False
            self.executor.refresh()
            self.assertIs(self.status()["vpn"], False)

    def test_native_vpn_survives_partial_commands_until_android_reports_disconnection(self):
        self.executor.refresh()
        self.assertIs(self.status()["vpn"], False)
        earlier_poll = perf_counter()
        request_id = "a" * 32
        self.assertEqual(self.post(action="vpn-start", request_id=request_id),
                         (202, {"outcome": "accepted", "requestId": request_id}))
        deadline = monotonic() + 2
        while self.status()["nativeVpn"]["outcome"] == "running" and monotonic() < deadline:
            sleep(.01)
        self.assertEqual(self.status()["nativeVpn"], {"requestId": request_id, "outcome": "confirmed"})
        self.executor.publish({"availability": "online", "vpn": False}, earlier_poll)
        self.assertIs(self.status()["vpn"], True)

        for payload in [
            {"action": "screen-on"}, {"action": "mute-set", "muted": True},
            {"action": "volume-percent", "percent": 50, "relative": False}, {"action": "youtube-start"},
        ]:
            with self.subTest(payload=payload):
                self.assertEqual(self.post(**payload)[0], 200)
                self.assertIs(self.tv.vpn, True)
                self.assertIs(self.status()["vpn"], True)

        self.tv.vpn = False
        self.executor.refresh()
        self.assertIs(self.status()["vpn"], False)
        self.assertEqual(sum("happ://connect_without_ui" in effect for effect in self.tv.effects), 1)

    def test_screen_confirmation_does_not_extend_vpn_freshness_or_hide_new_poll(self):
        # The monitor started a fresh read before an unrelated screen command.
        self.executor.publish({"availability": "online", "vpn": True}, perf_counter() - 20)
        poll_started = perf_counter()
        self.assertEqual(self.post(action="screen-on")[0], 200)
        self.assertEqual(self.status()["availability"], "online")
        self.assertIsNone(self.status().get("vpn"))
        self.executor.publish({"availability": "online", "vpn": False}, poll_started)
        self.assertIs(self.status()["vpn"], False)
        self.assertEqual(self.status()["screen"], "on")

    def test_native_vpn_does_not_acknowledge_unavailable_executor(self):
        self.assertEqual(self.post(action="vpn-start", request_id="a" * 32), (503, {"outcome": "offline"}))
        self.assertEqual(self.tv.effects, [])


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Pass the path of the patched scripts/tv_executor.py")
    EXECUTOR = load_executor(sys.argv.pop())
    unittest.main()
