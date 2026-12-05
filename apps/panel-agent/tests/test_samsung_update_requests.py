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


def client(path):
    app = FastAPI()
    app.include_router(build_samsung_update_router(path, TOKEN))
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
