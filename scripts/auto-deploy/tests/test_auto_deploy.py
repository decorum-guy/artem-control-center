"""Synthetic GitHub/adapter tests. No live GitHub writes or device commands."""
import copy
import hashlib
import hmac
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
import threading
from unittest.mock import patch

MODULE = Path(__file__).resolve().parents[1] / "auto_deploy.py"
spec = importlib.util.spec_from_file_location("auto_deploy", MODULE)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
SHA = "a" * 40
NEXT = "b" * 40
REPO = "decorum-guy/artem-control-center"
RID = 1315596034
TARGET = {"id": "panel", "enabled": True, "repository": REPO, "repository_id": RID,
          "required_workflows": {"ci.yml": ["Linux", "Windows"]}}


class API(m.GitHub):
    def __init__(self):
        self.public_state = None
        self.calls = []
        self.run = {"id": 12, "run_number": 7, "run_attempt": 2, "event": "push", "path": ".github/workflows/ci.yml",
                    "head_branch": "main", "head_sha": SHA, "status": "completed", "conclusion": "success",
                    "repository": {"id": RID}, "head_repository": {"id": RID}}
        self.runs = [self.run]
        self.jobs = [
            {"name": name, "status": "completed", "conclusion": "success", "head_sha": SHA,
             "id": job_id, "run_id": 12, "run_attempt": 2}
            for job_id, name in enumerate(("Linux", "Windows"), start=101)
        ]
        self.main_sha = SHA
        self.repo_id = RID
        self.job_pages = None

    def get(self, path):
        self.calls.append(path)
        if path.endswith("/branches/main"):
            return {"commit": {"sha": self.main_sha}}
        if "/actions/runs?" in path:
            return {"total_count": len(self.runs), "workflow_runs": copy.deepcopy(self.runs)}
        if "/jobs?" in path:
            if self.job_pages:
                return self.job_pages[int(path.rsplit("=", 1)[1]) - 1]
            return {"total_count": len(self.jobs), "jobs": copy.deepcopy(self.jobs)}
        return {"id": self.repo_id, "full_name": REPO, "default_branch": "main", "archived": False, "disabled": False}


class PublicGitHubTests(unittest.TestCase):
    def test_real_config_parses_authenticated_and_public_modes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            example = {"schemaVersion": 1, "state_directory": str(root),
                       "targets": [dict(TARGET, checkout=str(root), adapter=str(root / "adapter"))]}
            path = root / "config.json"
            for token in (None, str(root / "token")):
                path.write_text(json.dumps(dict(example, github_token_file=token)), encoding="utf-8")
                self.assertEqual(m.load_config(path)["github_token_file"], token)
            path.write_text(json.dumps(example), encoding="utf-8")
            with self.assertRaisesRegex(m.Blocked, "invalid_config"):
                m.load_config(path)

    def test_public_budget_survives_process_and_recovers_after_window(self):
        with tempfile.TemporaryDirectory() as root:
            with patch.object(m.time, "time", return_value=3600):
                state = m.State(root)
                self.assertTrue(state.reserve_public_poll(1))
                self.assertFalse(m.State(root).reserve_public_poll(1))
                for _ in range(m.PUBLIC_API_BUDGET):
                    self.assertTrue(state.reserve_public_request())
                self.assertFalse(m.State(root).reserve_public_request())
            with patch.object(m.time, "time", return_value=7201):
                self.assertTrue(state.reserve_public_poll(1))
                self.assertTrue(state.reserve_public_request())

    def test_partial_budget_waits_without_consuming_the_next_complete_pass(self):
        with tempfile.TemporaryDirectory() as root:
            state = m.State(root)
            with patch.object(m.time, "time", return_value=3600):
                for _ in range(6):
                    self.assertTrue(state.reserve_public_request())
            with patch.object(m.time, "time", return_value=4000):
                for _ in range(m.PUBLIC_API_BUDGET - 6):
                    self.assertTrue(state.reserve_public_request())

            api = API()
            api.public_state = state
            fixture_response = api.get

            def public_get(path):
                if not state.reserve_public_request():
                    raise m.Blocked("github_public_rate_limited")
                return dict(fixture_response(path), private=False)

            api.get = public_get
            calls = []
            def deploy(target, revision, directory):
                calls.append(revision)
                return {"status": "deployed", "revision": revision}

            config = {"targets": [TARGET]}
            with patch.object(m.time, "time", return_value=7201):
                m.reconcile(config, state, api, deploy)
                self.assertEqual(api.calls, [])
                self.assertEqual(calls, [])
                self.assertEqual(state.get("panel")["reason"], "github_public_rate_limited")
            with patch.object(m.time, "time", return_value=7601):
                m.reconcile(config, state, api, deploy)
                self.assertEqual(calls, [SHA])
                self.assertEqual(len(api.calls), 7)
                self.assertEqual(state.get("panel")["status"], "deployed")

    def test_public_mode_sends_no_token_and_rejects_private_repository(self):
        with tempfile.TemporaryDirectory() as root:
            client = m.GitHub(None, m.State(root))
            with patch.object(client.opener, "open") as opened:
                response = opened.return_value.__enter__.return_value
                response.read.return_value = json.dumps({
                    "id": RID, "full_name": REPO, "default_branch": "main", "private": True,
                }).encode()
                with self.assertRaisesRegex(m.Blocked, "github_token_required"):
                    client.main(TARGET)
                request = opened.call_args.args[0]
                self.assertFalse(request.has_header("Authorization"))
                self.assertEqual(request.get_header("Cache-control"), "no-cache")


class GateTests(unittest.TestCase):
    def setUp(self):
        self.api = API()

    def test_exact_main_green_job_receipt(self):
        self.assertEqual(self.api.main(TARGET), SHA)
        receipt, = self.api.green(TARGET, SHA)
        self.assertEqual((receipt["workflow"], receipt["run_id"], receipt["attempt"]), ("ci.yml", 12, 2))
        self.assertEqual([job["job_id"] for job in receipt["jobs"]], [101, 102])
        self.assertTrue(any("attempts/2/jobs" in c for c in self.api.calls))

    def test_repository_numeric_identity_pinned(self):
        self.api.repo_id = 2
        with self.assertRaisesRegex(m.Blocked, "identity_mismatch"):
            self.api.main(TARGET)

    def test_pr_branch_and_other_sha_success_never_count(self):
        for key, value in [("event", "pull_request"), ("head_branch", "main-other"), ("head_sha", NEXT), ("path", ".github/workflows/fake.yml")]:
            with self.subTest(key=key):
                api = API()
                api.run[key] = value
                with self.assertRaisesRegex(m.Blocked, "ci_missing"):
                    api.green(TARGET, SHA)

    def test_newer_failure_beats_old_green(self):
        newest = dict(self.api.run, id=13, run_number=8, conclusion="failure")
        self.api.runs.append(newest)
        with self.assertRaisesRegex(m.Blocked, "ci_not_green"):
            self.api.green(TARGET, SHA)

    def test_newer_queued_attempt_beats_old_green(self):
        self.api.runs.append(dict(self.api.run, run_attempt=3, status="queued", conclusion=None))
        with self.assertRaisesRegex(m.Blocked, "ci_not_green"):
            self.api.green(TARGET, SHA)

    def test_missing_skipped_wrong_sha_and_duplicate_jobs_fail_closed(self):
        for jobs, reason in [
            (self.api.jobs[:1], "ci_jobs_missing"),
            ([self.api.jobs[0], dict(self.api.jobs[1], conclusion="skipped")], "ci_jobs_not_green"),
            ([self.api.jobs[0], dict(self.api.jobs[1], head_sha=NEXT)], "ci_jobs_not_green"),
            ([self.api.jobs[0], dict(self.api.jobs[1], run_attempt=1)], "ci_jobs_not_green"),
            (self.api.jobs + [self.api.jobs[0]], "ci_jobs_missing"),
        ]:
            with self.subTest(reason=reason):
                api = API()
                api.jobs = jobs
                with self.assertRaisesRegex(m.Blocked, reason):
                    api.green(TARGET, SHA)

    def test_all_jobs_must_pass_even_if_not_in_required_names(self):
        self.api.jobs.append(dict(self.api.jobs[0], id=103, name="New security gate", conclusion="failure"))
        with self.assertRaisesRegex(m.Blocked, "ci_jobs_not_green"):
            self.api.green(TARGET, SHA)

    def test_newer_run_started_after_receipt_check_blocks_final_validation(self):
        original = self.api.get
        calls = 0
        def get(path):
            nonlocal calls
            if "/actions/runs?" in path:
                calls += 1
                if calls == 2:
                    self.api.runs.append(dict(self.api.run, id=13, run_number=8, status="queued", conclusion=None))
            return original(path)
        self.api.get = get
        with self.assertRaisesRegex(m.Blocked, "ci_changed"):
            self.api.green(TARGET, SHA)

    def test_jobs_follow_pagination(self):
        self.api.job_pages = [{"total_count": 2, "jobs": self.api.jobs[:1]}, {"total_count": 2, "jobs": self.api.jobs[1:]}]
        self.api.green(TARGET, SHA)
        self.assertTrue(any("page=2" in c for c in self.api.calls))

    def test_rerun_started_while_reading_jobs_blocks(self):
        original = self.api.get

        def get(path):
            result = original(path)
            if "/jobs?" in path:
                self.api.runs[0] = dict(self.api.run, run_attempt=3, status="in_progress", conclusion=None)
            return result

        self.api.get = get
        with self.assertRaisesRegex(m.Blocked, "ci_changed") as caught:
            self.api.green(TARGET, SHA)
        self.assertEqual(caught.exception.runs[0]["attempt"], 3)

    def test_multiple_workflows_share_two_snapshots_and_persist_ci_evidence(self):
        target = dict(TARGET, required_workflows={"ci.yml": ["Linux", "Windows"], "runtime.yml": ["Runtime"]})
        self.api.runs.append(dict(self.api.run, id=22, path=".github/workflows/runtime.yml", status="queued", conclusion=None))
        with tempfile.TemporaryDirectory() as root:
            state = m.State(root)
            m.reconcile({"targets": [target]}, state, self.api, lambda *_: self.fail("queued CI cannot dispatch"))
            saved, = m.State(root).ci_status()
            self.assertEqual((saved["status"], saved["revision"]), ("ci_not_green", SHA))
            self.assertEqual([item["run_id"] for item in saved["runs"]], [12, 22])
            self.assertEqual(sum("/actions/runs?" in path for path in self.api.calls), 1)


class StubGitHub:
    def __init__(self):
        self.sha = SHA
        self.head_calls = 0
        self.gate_error = None
        self.change_before_dispatch = False
        self.gate_calls = 0

    def main(self, target):
        self.head_calls += 1
        if self.change_before_dispatch and self.head_calls > 1:
            return NEXT
        return self.sha

    def green(self, target, sha):
        self.gate_calls += 1
        if self.gate_error:
            raise m.Blocked(self.gate_error)
        return []


class StateConnectionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

    def assert_connection_closed(self, connection):
        # Keep the actual connection alive: closure must not depend on its
        # destructor, cyclic garbage collection, or directory-cleanup retries.
        with self.assertRaisesRegex(m.sqlite3.ProgrammingError, "closed"):
            connection.execute("SELECT 1")

    def test_success_commits_and_closes_retained_connection(self):
        state = m.State(self.temp.name)
        with state.connect() as connection:
            connection.execute("INSERT INTO deliveries VALUES (?, ?)", ("committed", 1))
        self.assert_connection_closed(connection)
        with state.connect() as reader:
            self.assertEqual(reader.execute("SELECT id FROM deliveries").fetchone()["id"], "committed")
        self.assert_connection_closed(reader)

    def test_exception_rolls_back_and_closes_retained_connection(self):
        state = m.State(self.temp.name)
        with self.assertRaisesRegex(RuntimeError, "synthetic transaction failure"):
            with state.connect() as connection:
                connection.execute("INSERT INTO deliveries VALUES (?, ?)", ("must-rollback", 1))
                raise RuntimeError("synthetic transaction failure")
        self.assert_connection_closed(connection)
        with state.connect() as reader:
            self.assertIsNone(reader.execute("SELECT id FROM deliveries").fetchone())
        self.assert_connection_closed(reader)

    def test_transition_failure_rolls_back_both_writes_and_closes_every_handle(self):
        real_connect = m.sqlite3.connect
        retained = []
        def track_connection(*args, **kwargs):
            connection = real_connect(*args, **kwargs)
            retained.append(connection)
            return connection
        with patch.object(m.sqlite3, "connect", side_effect=track_connection):
            state = m.State(self.temp.name)
            with state.connect() as setup:
                setup.execute("CREATE TRIGGER reject_target BEFORE INSERT ON targets BEGIN SELECT RAISE(ABORT, 'synthetic target failure'); END")
            with self.assertRaisesRegex(m.sqlite3.IntegrityError, "synthetic target failure"):
                state.transition("panel", SHA, "deploying")
            # The attempt insert happened before the failing target insert.
            # Both must roll back, otherwise a later pass could be poisoned.
            self.assertIsNone(state.attempt("panel", SHA))
            self.assertIsNone(state.get("panel"))
        self.assertGreaterEqual(len(retained), 5)
        for connection in retained:
            self.assert_connection_closed(connection)


class ReconcileTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.state = m.State(self.temp.name)
        self.config = {"targets": [copy.deepcopy(TARGET)]}
        self.github = StubGitHub()
        self.dispatches = []
        self.outcome = {"status": "deployed", "revision": SHA}

    def adapter(self, target, sha, directory):
        self.dispatches.append((target["id"], sha))
        return self.outcome

    def run_pass(self):
        return m.reconcile(self.config, self.state, self.github, self.adapter)

    def test_disabled_never_reads_or_dispatches(self):
        self.config["targets"][0]["enabled"] = False
        self.run_pass()
        self.assertEqual(self.github.head_calls, 0)
        self.assertEqual(self.dispatches, [])

    def test_success_persists_installed_revision_and_dedupes_restart(self):
        self.run_pass()
        again = m.State(self.temp.name)
        m.reconcile(self.config, again, self.github, self.adapter)
        self.assertEqual(self.dispatches, [("panel", SHA)])
        self.assertEqual(again.get("panel")["status"], "last_verified")
        self.assertEqual(again.get("panel")["installed_revision"], SHA)

    def test_network_or_ci_wait_retries_before_dispatch(self):
        self.github.gate_error = "github_unavailable"
        self.run_pass()
        self.assertEqual(self.dispatches, [])
        self.github.gate_error = None
        self.run_pass()
        self.assertEqual(len(self.dispatches), 1)

    def test_main_change_during_ci_never_dispatches(self):
        self.github.change_before_dispatch = True
        self.run_pass()
        self.assertEqual(self.dispatches, [])
        self.assertEqual(self.state.get("panel")["reason"], "main_changed_during_check")

    def test_failed_sha_is_not_retried_new_sha_can_after_healthy_rollback(self):
        old = "c" * 40
        self.outcome = {"status": "rolled_back", "revision": old}
        self.run_pass()
        self.run_pass()
        self.assertEqual(len(self.dispatches), 1)
        self.assertEqual(self.state.get("panel")["installed_revision"], old)
        self.github.sha = NEXT
        self.outcome = {"status": "deployed", "revision": NEXT}
        self.run_pass()
        self.assertEqual(len(self.dispatches), 2)

    def test_uncertain_blocks_even_new_head_and_survives_restart(self):
        self.outcome = {"status": "uncertain"}
        self.run_pass()
        self.github.sha = NEXT
        self.state = m.State(self.temp.name)
        self.run_pass()
        self.assertEqual(len(self.dispatches), 1)
        self.assertEqual(self.state.get("panel")["status"], "uncertain")

    def test_process_death_after_durable_intent_never_replays(self):
        self.state.attempt("panel", SHA, "deploying")
        self.state.set("panel", SHA, "deploying")
        self.run_pass()
        self.assertEqual(self.dispatches, [])
        self.assertEqual(self.state.get("panel")["reason"], "operator_recovery_required")

    def test_adapter_exception_is_uncertain_not_retryable(self):
        for exception in [RuntimeError("secret fake token"), m.Blocked("fake")]:
            with self.subTest(exception=type(exception).__name__):
                self.state.set("panel", SHA, "waiting")
                self.state.attempt("panel", SHA, "reset")
                def broken(*args):
                    raise exception
                m.reconcile(self.config, self.state, self.github, broken)
                self.assertEqual(self.state.get("panel")["status"], "uncertain")
                self.assertNotIn("secret", json.dumps(self.state.status()))

    def test_adapter_false_success_with_wrong_revision_blocks(self):
        self.outcome = {"status": "deployed", "revision": NEXT}
        self.run_pass()
        self.assertEqual(self.state.get("panel")["status"], "uncertain")
        self.assertIsNone(self.state.get("panel")["installed_revision"])

    def test_host_lock_excludes_second_worker(self):
        with m.host_lock(self.temp.name):
            with self.assertRaisesRegex(m.Blocked, "worker_busy"):
                self.run_pass()
        self.assertEqual(self.dispatches, [])
        self.run_pass()
        self.assertEqual(len(self.dispatches), 1)

    def test_uncertain_first_target_freezes_whole_host_even_when_disabled(self):
        second = copy.deepcopy(TARGET)
        second["id"] = "home-assistant"
        self.config["targets"].append(second)
        self.outcome = {"status": "uncertain"}
        self.run_pass()
        self.assertEqual(self.dispatches, [("panel", SHA)])
        self.config["targets"][0]["enabled"] = False
        self.github.sha = NEXT
        self.run_pass()
        self.assertEqual(self.dispatches, [("panel", SHA)])
        self.assertEqual(self.state.get("panel")["status"], "uncertain")
        self.assertIsNone(self.state.get("home-assistant"))

    def test_disabled_or_removed_target_cannot_clear_inflight_host_block(self):
        self.state.set("panel", SHA, "deploying")
        self.config["targets"] = [dict(TARGET, id="home-assistant")]
        self.run_pass()
        self.assertEqual(self.dispatches, [])
        self.assertEqual(self.state.get("panel")["status"], "uncertain")

    def test_preflight_deferred_can_retry_but_does_not_dispatch_next_target(self):
        self.config["targets"].append(dict(TARGET, id="home-assistant"))
        self.outcome = {"status": "deferred"}
        self.run_pass()
        self.assertEqual(self.dispatches, [("panel", SHA)])
        self.config["targets"] = self.config["targets"][:1]
        self.outcome = {"status": "deployed", "revision": SHA}
        self.run_pass()
        self.assertEqual(self.dispatches, [("panel", SHA), ("panel", SHA)])

    def test_shutdown_finishes_inflight_but_does_not_start_next_target(self):
        self.config["targets"].append(dict(TARGET, id="home-assistant"))
        stop = threading.Event()
        def adapter(target, sha, directory):
            self.dispatches.append((target["id"], sha))
            stop.set()
            return {"status": "deployed", "revision": sha}
        m.reconcile(self.config, self.state, self.github, adapter, should_stop=stop.is_set)
        self.assertEqual(self.dispatches, [("panel", SHA)])
        self.assertEqual(self.state.get("panel")["status"], "deployed")
        self.assertIsNone(self.state.get("home-assistant"))

    def test_shutdown_during_ci_check_never_dispatches(self):
        stop = threading.Event()
        original = self.github.green
        def green(target, sha):
            result = original(target, sha)
            stop.set()
            return result
        self.github.green = green
        m.reconcile(self.config, self.state, self.github, self.adapter, should_stop=stop.is_set)
        self.assertEqual(self.dispatches, [])
        self.assertIsNone(self.state.attempt("panel", SHA))

    def test_new_push_during_dispatch_does_not_cancel_inflight(self):
        def adapter(target, sha, directory):
            self.github.sha = NEXT
            return {"status": "deployed", "revision": sha}
        m.reconcile(self.config, self.state, self.github, adapter)
        self.assertEqual(self.state.get("panel")["installed_revision"], SHA)
        self.outcome = {"status": "deployed", "revision": NEXT}
        self.run_pass()
        self.assertEqual(self.state.get("panel")["installed_revision"], NEXT)


class WorkerLoopTests(unittest.TestCase):
    def test_unexpected_storage_error_does_not_kill_later_reconciliation(self):
        stop = threading.Event()
        class Wake:
            waits = 0
            def wait(self, seconds):
                self.waits += 1
                if self.waits >= 2:
                    stop.set()
            def clear(self):
                pass
        wake = Wake()
        with patch.object(m, "reconcile", side_effect=[RuntimeError("sqlite unavailable"), []]) as reconcile:
            m.worker_loop({}, None, None, wake, stop)
        self.assertEqual(reconcile.call_count, 2)
        self.assertEqual(wake.waits, 2)


class WebhookTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.state = m.State(self.temp.name)
        key = Path(self.temp.name) / "key"
        key.write_text("test-hmac-secret")
        self.config = {"targets": [TARGET], "webhook_secrets": {REPO: str(key)}}
        self.payload = {"repository": {"id": RID, "full_name": REPO}, "ref": "refs/heads/main", "after": SHA}

    def call(self, payload=None, delivery="event-123456", event="push", bad_signature=False):
        body = json.dumps(payload or self.payload).encode()
        signature = hmac.new(b"test-hmac-secret", body, hashlib.sha256).hexdigest()
        headers = {"X-Hub-Signature-256": "sha256=" + ("0" * 64 if bad_signature else signature),
                   "X-GitHub-Delivery": delivery, "X-GitHub-Event": event}
        return m.accept_webhook(headers, body, self.config, self.state)

    def test_signed_hint_deduped_durably(self):
        self.assertTrue(self.call())
        self.state = m.State(self.temp.name)
        self.assertFalse(self.call())
        # The event SHA is not stored as deploy authority.
        self.assertEqual(self.state.status(), [])

    def test_tampered_signature_unknown_repository_and_branch_rejected(self):
        with self.assertRaisesRegex(m.Blocked, "signature"):
            self.call(bad_signature=True)
        for changes in [{"ref": "refs/heads/topic"}, {"repository": {"id": 4, "full_name": REPO}}, {"deleted": True}]:
            with self.subTest(changes=changes):
                with self.assertRaises(m.Blocked):
                    self.call(dict(self.payload, **changes))

    def test_workflow_completion_only_for_push_main(self):
        payload = {"repository": self.payload["repository"], "action": "completed", "workflow_run": {"event": "push", "head_branch": "main", "head_sha": SHA}}
        self.assertTrue(self.call(payload, event="workflow_run"))
        payload["workflow_run"]["event"] = "pull_request"
        with self.assertRaises(m.Blocked):
            self.call(payload, event="workflow_run")

    def test_old_signed_event_is_only_wakeup_not_old_revision_authority(self):
        payload = dict(self.payload, after="c" * 40)
        self.assertTrue(self.call(payload))
        github = StubGitHub()
        dispatched = []
        m.reconcile(self.config, self.state, github, lambda t, s, d: dispatched.append(s) or {"status": "deployed", "revision": s})
        self.assertEqual(dispatched, [SHA])

    def test_invalid_events_and_size(self):
        with self.assertRaisesRegex(m.Blocked, "event_not_allowed"):
            self.call(event="issue_comment")
        with self.assertRaisesRegex(m.Blocked, "payload_too_large"):
            m.accept_webhook({}, b"x" * (m.MAX_BODY + 1), self.config, self.state)


if __name__ == "__main__":
    unittest.main()
