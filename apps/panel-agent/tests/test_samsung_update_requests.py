import importlib.util
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from panel_agent.samsung_update_requests import API_PATH, build_samsung_update_router

module_file = Path(__file__).resolve().parents[3] / "scripts" / "auto-deploy" / "auto_deploy.py"
spec = importlib.util.spec_from_file_location("worker_under_test", module_file)
worker = importlib.util.module_from_spec(spec)
spec.loader.exec_module(worker)

SHA = "a" * 40
NEXT = "b" * 40
REQUEST = {"revision": SHA, "requestId": "samsung-" + SHA}
TOKEN = "fixture-" + "x" * 40
CONFIG = {"targets": [{"id": "panel", "enabled": True}]}


def client(path, served_revision=SHA):
    app = FastAPI()
    app.include_router(build_samsung_update_router(path, TOKEN, served_revision=served_revision))
    return TestClient(app, headers={"Authorization": "Bearer " + TOKEN})


def queue_test_candidate(state):
    state.set("panel", SHA, "waiting")
    state.record_ci("panel", SHA, "green", [])


def request_install(api, body=None):
    return api.post(API_PATH + "/requests", json=REQUEST if body is None else body)


def receipt(api):
    return api.get(API_PATH + "/requests/" + REQUEST["requestId"]).json()


class GitHub:
    def __init__(self, *, main=SHA, final=SHA, ci_error=None):
        self.heads = iter((main, final))
        self.ci_error = ci_error

    def main(self, _target):
        return next(self.heads)

    def green(self, _target, revision):
        if self.ci_error:
            raise worker.Blocked(self.ci_error, [])
        assert revision in (SHA, NEXT)
        return []


def test_api_acceptance_preserves_exact_target_and_durable_id(tmp_path):
    state = worker.State(tmp_path)
    api = client(state.path)
    queue_test_candidate(state)
    assert api.get(API_PATH + "/release").json()["requestId"] == REQUEST["requestId"]
    assert request_install(api, dict(REQUEST, target="other")).status_code == 422
    assert request_install(api, dict(REQUEST, revision=NEXT)).status_code == 409
    assert api.post(API_PATH + "/requests", headers={"Authorization": "Bearer wrong"}, json=REQUEST).status_code == 401
    first = request_install(api)
    assert first.status_code == 202
    # Ignore the response and restart the API process. Read the same request ID.
    assert receipt(client(state.path)) == first.json()
    assert request_install(client(state.path)).json() == first.json()

    os_calls = []

    def deploy(target, sha, _state_root):
        os_calls.append((target["id"], sha))
        assert receipt(api)["status"] == "running"
        return {"status": "deployed", "revision": sha}

    worker.reconcile(CONFIG, state, GitHub(), deploy)
    worker.reconcile(CONFIG, worker.State(tmp_path), GitHub(), deploy)
    assert os_calls == [("panel", SHA)]
    assert receipt(api)["status"] == "installed"


def test_current_installed_release_survives_old_ci_observation(tmp_path):
    state = worker.State(tmp_path)
    worker.reconcile(CONFIG, state, GitHub(), lambda *_: {"status": "deployed", "revision": SHA})
    with state.connect() as db:
        db.execute("UPDATE ci_observations SET observed=0")
    worker.reconcile(CONFIG, state, GitHub(), lambda *_: pytest.fail("Repeated install"))

    wrong_build = client(state.path, served_revision=NEXT)
    assert wrong_build.get(API_PATH + "/release").json() == {"status": "unavailable"}
    assert request_install(wrong_build).status_code == 409

    api = client(state.path)
    release = api.get(API_PATH + "/release").json()
    assert release["status"] == "green"
    assert release["revision"] == release["installedRevision"] == SHA
    response = request_install(api)
    assert response.status_code == 200
    assert response.json()["status"] == "installed"
    assert receipt(api) == response.json()
    with state.connect() as db:
        db.execute("UPDATE targets SET updated=0 WHERE id='panel'")
    assert api.get(API_PATH + "/release").json() == {"status": "unavailable"}
    assert receipt(api) == response.json()


@pytest.mark.parametrize(("github", "reason"), [
    (GitHub(final=NEXT), "main_changed"),
    (GitHub(ci_error="ci_not_green"), "ci_not_green"),
])
def test_request_cannot_bypass_fresh_ci_or_head(tmp_path, github, reason):
    state = worker.State(tmp_path)
    api = client(state.path)
    queue_test_candidate(state)
    assert request_install(api).status_code == 202
    worker.reconcile(CONFIG, state, github, lambda *_: pytest.fail("Unsafe install"))
    assert receipt(api)["status"] == "rejected"
    assert receipt(api)["reason"] == reason


@pytest.mark.parametrize(("adapter_status", "expected"), [
    ("rolled_back", "rollback"),
    ("uncertain", "unknown"),
])
def test_receipt_distinguishes_rollback_from_lost_execution(tmp_path, adapter_status, expected):
    state = worker.State(tmp_path)
    api = client(state.path)
    queue_test_candidate(state)
    assert request_install(api).status_code == 202
    worker.reconcile(CONFIG, state, GitHub(), lambda *_: {"status": adapter_status, "revision": NEXT})
    assert receipt(api)["status"] == expected
    worker.reconcile(CONFIG, worker.State(tmp_path), GitHub(), lambda *_: pytest.fail("Repeated install"))
    assert receipt(api)["status"] == expected


def test_missing_worker_and_missing_receipt_are_distinct(tmp_path):
    api = client(tmp_path / "unknown.sqlite3")
    assert request_install(api).status_code == 503
    assert receipt(api)["detail"] == "samsung_update_worker_unavailable"
    state = worker.State(tmp_path)
    assert receipt(client(state.path))["reason"] == "no_receipt"


@pytest.mark.parametrize(("adapter_status", "expected"), [
    ("rolled_back", "rollback"),
    ("failed_healthy", "rejected"),
])
def test_first_request_reports_an_already_failed_attempt(tmp_path, adapter_status, expected):
    state = worker.State(tmp_path)
    api = client(state.path)
    calls = []

    def deploy(target, sha, _state_root):
        calls.append((target["id"], sha))
        return {"status": adapter_status, "revision": NEXT}

    worker.reconcile(CONFIG, state, GitHub(), deploy)
    # The first POST observes a finished attempt even while the CI observation
    # is still green. Its response can be lost before the client sees it.
    response = request_install(api)
    assert response.status_code == 200
    assert response.json()["status"] == expected
    assert api.get(API_PATH + "/release").json()["status"] == "unavailable"

    restarted = worker.State(tmp_path)
    worker.reconcile(CONFIG, restarted, GitHub(), deploy)
    assert restarted.get("panel")["reason"] == "revision_already_attempted"
    with restarted.connect() as db:
        db.execute("UPDATE ci_observations SET observed=0")
    restarted_api = client(restarted.path)
    assert receipt(restarted_api) == response.json()
    assert request_install(restarted_api).json() == response.json()
    assert calls == [("panel", SHA)]


@pytest.mark.parametrize(("adapter_status", "expected"), [
    ("rolled_back", "rollback"),
    ("failed_healthy", "rejected"),
])
def test_worker_finishes_accepted_receipt_left_by_previous_api(tmp_path, adapter_status, expected):
    state = worker.State(tmp_path)
    worker.reconcile(CONFIG, state, GitHub(), lambda *_: {"status": adapter_status, "revision": NEXT})
    # This is the row written by the previous API after the attempt was done.
    with state.connect() as db:
        db.execute(
            "INSERT INTO panel_requests VALUES (?, ?, 'accepted', '', 0)",
            (REQUEST["requestId"], SHA),
        )

    restarted = worker.State(tmp_path)
    worker.reconcile(CONFIG, restarted, GitHub(), lambda *_: pytest.fail("Repeated install"))
    api = client(restarted.path)
    result = receipt(api)
    assert result["status"] == expected
    assert request_install(api).json() == result
    assert receipt(client(worker.State(tmp_path).path)) == result
    assert restarted.attempt("panel", SHA) == adapter_status


def test_worker_finishes_accepted_request_when_disabled(tmp_path):
    state = worker.State(tmp_path)
    api = client(state.path)
    queue_test_candidate(state)
    assert request_install(api).status_code == 202
    worker.reconcile({"targets": [{"id": "panel", "enabled": False}]},
                     state, GitHub(), lambda *_: pytest.fail("Disabled install"))
    assert receipt(api)["status"] == "rejected"
    assert receipt(api)["reason"] == "update_disabled"
