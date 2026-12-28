"""Run with python -B -m unittest discover -s scripts/windows/happ-music."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import watch as w

BAD = ("proxy_unavailable", "proxy_unavailable")
KEYS = [s * 24 for s in "abcde"]


def noop(*args):
    pass


class Fake:
    subscription = "only-one"
    best = True
    identity = "best"

    def __init__(self):
        self.events = []
        self.rows = ["best", *KEYS]
        self.pings = dict(zip(KEYS, [100, 4, 35, 18, 123]))
        self.missing = False

    def launch(self):
        self.events.append("start")
        return self.missing, self.missing

    def inspect(self):
        return {"keys": self.rows, "best": self.best}

    def disconnect(self):
        self.events.append("disconnect")

    def refresh(self):
        self.events.append("refresh")

    def connect(self):
        self.events.append("connect")
        return True

    def select(self, key):
        self.events.append(key)
        self.best = key == "best"
        self.identity = key

    def ping(self):
        self.events.append("ping")
        return self.pings

    def guard(self):
        pass

    def prepare_return(self):
        pass


class Recovery(unittest.TestCase):
    def test_native_window_class_is_not_the_qml_class(self):
        self.assertTrue(w.main_window_class("Qt6112QWindowIcon"))
        self.assertTrue(w.main_window_class("Main_QMLTYPE_26"))
        self.assertFalse(w.main_window_class("Qt6112QTrayIconMessageWindow"))
        self.assertFalse(w.main_window_class("Chrome_WidgetWin_1"))

    def test_subscription_marker_matches_only_newest_operation(self):
        begin = b"[now] Subscription #alpha-num_1 starting update\n"
        end = b"[now] Subscription #alpha-num_1 updated after request\n"
        self.assertTrue(w.updated_marker(begin + end))
        self.assertFalse(w.updated_marker(end))
        self.assertFalse(w.updated_marker(begin + end + begin + b"[now] update failed\n"))
        self.assertFalse(w.updated_marker(begin + b"[now] UPDATED\n"))

    def test_account_changed_while_https_failed(self):
        result = w.verify_route(Fake(), noop, lambda: False, lambda: ("wrong_channel", "unavailable"))
        self.assertEqual(result, "account")

    def setUp(self):
        self.backend = Fake()
        self.state = {}

    def simulate(self, answers):
        def verify(backend):
            self.assertTrue(backend.connect())
            return next(results)
        results = iter(answers)
        w.recover(self.backend, self.state, noop, verify=verify, sleep=noop)

    def test_best_wins_no_rotation(self):
        self.simulate(["verified"])
        self.assertEqual(self.backend.events, ["start", "disconnect", "refresh", "connect"])
        self.assertNotIn("undo", self.state)

    def test_cold_start_uses_one_refresh(self):
        self.backend.missing = True
        self.simulate(["verified"])
        self.assertNotIn("refresh", self.backend.events)

    def test_best_fails_fastest_fails_second_succeeds(self):
        self.simulate(["network", "network", "verified"])
        self.assertEqual([x for x in self.backend.events if x in KEYS], [KEYS[1], KEYS[3]])
        self.assertEqual(self.backend.identity, KEYS[3])
        self.assertEqual(self.state["result"], "verified_alternative")

    def test_three_then_restore(self):
        self.simulate(["network"] * 4)
        self.assertEqual([x for x in self.backend.events if x in KEYS], [KEYS[1], KEYS[3], KEYS[2]])
        self.assertEqual(self.backend.events[-2:], ["best", "connect"])
        self.assertEqual(self.state["result"], "original_restored")
        self.assertNotIn("undo", self.state)

    def test_original_can_be_previous_managed_alternative(self):
        self.backend.select(KEYS[1])
        self.state.update(managed=KEYS[1], selected=KEYS[1])
        self.simulate(["network"] * 4)
        self.assertEqual(self.backend.events[-2:], [KEYS[1], "connect"])

    def test_never_uses_unmeasured_or_malformed_rows(self):
        self.backend.pings = {"best": 1, "bad": 1, KEYS[0]: 0, KEYS[1]: True,
                              KEYS[2]: -1, KEYS[3]: "7", KEYS[4]: 10000}
        self.simulate(["network"])
        self.assertTrue(self.backend.best)
        self.assertFalse(set(KEYS).intersection(self.backend.events))

    def test_login_or_slow_panel_is_not_server_failure(self):
        for result in ("account", "panel_pending"):
            self.simulate([result])
            self.assertNotIn("ping", self.backend.events)
            self.assertEqual(self.state["result"], result)

    def test_login_on_alternative_stops_and_returns(self):
        self.simulate(["network", "account"])
        self.assertTrue(self.backend.best)
        self.assertEqual(sum(ev in KEYS for ev in self.backend.events), 1)

    def test_unmanaged_location_untouched(self):
        self.backend.select(KEYS[0])
        with self.assertRaises(w.Guard):
            self.simulate([])
        self.assertEqual(self.backend.events, [KEYS[0]])

    def test_refresh_failure_reconnects_without_rotating(self):
        with patch.object(self.backend, "refresh", side_effect=w.Guard("refresh_unconfirmed")):
            with self.assertRaises(w.Guard):
                self.simulate([])
        self.assertEqual(self.backend.events[-1], "connect")
        self.assertNotIn("ping", self.backend.events)

    def test_interrupted_cycle_only_restores(self):
        self.backend.select(KEYS[3])
        state = {"undo": {"subscription": "only-one", "identity": "best", "key": "best"}, "trying": KEYS[3]}
        w.tick(state, noop, 100, factory=lambda: self.backend)
        self.assertEqual(self.backend.events[-2:], ["best", "connect"])

    def test_manual_intervention_stops_restore(self):
        self.backend.select(KEYS[0])
        state = {"undo": {"subscription": "only-one", "identity": "best", "key": "best"}, "trying": KEYS[2]}
        with self.assertRaises(w.Guard):
            w.tick(state, noop, 100, factory=lambda: self.backend)
        self.assertEqual(self.backend.events, [KEYS[0]])

    def test_must_wait_for_both_panel_checks_after_tls(self):
        states = iter([BAD, ("ready", "proxy_unavailable"), w.OK])
        probes = iter([False, True, True, True])
        sleeps = []
        result = w.verify_route(self.backend, sleeps.append, lambda: next(probes), lambda: next(states))
        self.assertEqual(result, "verified")
        self.assertEqual(sleeps, [5, 5, 5, 10, 10, 10])

    def test_healthy_tls_never_rotates_on_stale_panel(self):
        self.assertEqual(w.verify_route(self.backend, noop, lambda: True, lambda: BAD), "panel_pending")

    def test_port_alone_is_not_success(self):
        self.assertEqual(w.verify_route(self.backend, noop, lambda: False, lambda: w.OK), "network")

    def test_tunnel_pinned_no_direct_fallback(self):
        with patch("watch.http.client.HTTPSConnection") as ctor:
            conn = ctor.return_value
            conn.connect.side_effect = TimeoutError()
            self.assertFalse(w.tunnel("music.youtube.com", "/generate_204", 204))
            self.assertEqual(ctor.call_count, 1)
            self.assertEqual(ctor.call_args.args, ("127.0.0.1", 10809))
            conn.set_tunnel.assert_called_once_with("music.youtube.com", 443)
            conn.request.assert_not_called()


class Watch(unittest.TestCase):
    def setUp(self):
        self.state = {}
        self.cycles = []

    def step(self, now, states=BAD, up=False, ok=False):
        w.tick(self.state, noop, now, read=lambda: states, port=lambda: up,
               probe=lambda: ok, factory=Fake, run=lambda *a: self.cycles.append(now))

    def test_sustained_only_no_duplicates_cooldown_and_budget(self):
        for now in range(0, 14400, 60):
            self.step(now)
            self.step(now)
        self.assertEqual(len(self.cycles), 3)
        self.assertEqual(self.cycles[0], 120)
        self.assertGreaterEqual(self.cycles[1] - self.cycles[0], w.COOLDOWN)

    def test_flap_and_sleep_and_auth_clear_evidence(self):
        self.step(0)
        self.step(60)
        self.step(120, w.OK, True, True)
        self.step(180)
        self.step(240)
        self.step(300, ("auth_required", "proxy_unavailable"))
        self.step(360)
        self.step(900)
        self.step(960)
        self.assertEqual(self.cycles, [])

    def test_recovered_before_dispatch(self):
        self.step(0)
        self.step(60)
        reads = iter([BAD, w.OK])
        w.tick(self.state, noop, 120, read=lambda: next(reads), port=lambda: False, factory=Fake,
               run=lambda *a: self.fail("unexpected recovery"))

    def test_healthy_proxy_and_pending_panel_never_switch(self):
        for t in range(0, 600, 60):
            self.step(t, up=True, ok=True)
        self.assertEqual(self.cycles, [])

    @unittest.skipUnless(sys.platform == "win32", "Windows worker lock")
    def test_exclusive_windows_lock(self):
        with tempfile.TemporaryDirectory() as tmp:
            with w.exclusive(Path(tmp)) as first, w.exclusive(Path(tmp)) as second:
                self.assertTrue(first)
                self.assertFalse(second)
            with w.exclusive(Path(tmp)) as next_owner:
                self.assertTrue(next_owner)


if __name__ == "__main__":
    unittest.main()
