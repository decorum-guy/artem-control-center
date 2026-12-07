"""Authenticated receipts for the installed Samsung updater's scheduled worker."""
from __future__ import annotations

from contextlib import contextmanager
import hmac
import os
from pathlib import Path
import sqlite3
import time

from fastapi import APIRouter, Depends, Header, HTTPException, Path as ApiPath
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

API_PATH = "/api/v1/system/samsung-update"
ID_PATTERN = r"^samsung-[0-9a-f]{40}$"
SHA_PATTERN = r"^[0-9a-f]{40}$"
RECEIPT_COLUMNS = "request_id AS requestId, revision, status, reason, updated AS updatedAt"
OBSERVATION_MAX_AGE = 600
VERIFIED_ATTEMPTS = {"deployed", "up_to_date"}
FAILED_ATTEMPT_RECEIPTS = {
    "rolled_back": ("rollback", "deployment_not_completed"),
    "failed_healthy": ("rejected", "deployment_not_completed"),
    "failed": ("rejected", "revision_already_attempted"),
    "uncertain": ("unknown", "operator_recovery_required"),
}


class InstallRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    requestId: str = Field(pattern=ID_PATTERN)
    revision: str = Field(pattern=SHA_PATTERN)


@contextmanager
def _connect(path: Path, *, write: bool = False):
    connection = None
    try:
        # Only the scheduled worker creates the protected database and schema.
        connection = sqlite3.connect(path.as_uri() + ("?mode=rw" if write else "?mode=ro"), uri=True, timeout=1)
        connection.row_factory = sqlite3.Row
        if write:
            connection.execute("BEGIN IMMEDIATE")
        with connection:
            yield connection
    except sqlite3.Error:
        raise HTTPException(503, "samsung_update_worker_unavailable") from None
    finally:
        if connection is not None:
            connection.close()


def _receipt(db, request_id):
    row = db.execute("SELECT " + RECEIPT_COLUMNS + " FROM panel_requests WHERE request_id=?", (request_id,)).fetchone()
    return dict(row) if row is not None else None


def _candidate(db, served_revision):
    row = db.execute(
        "SELECT c.revision, c.observed, a.status AS attempt_status, s.installed_revision, "
        "s.status AS target_status, s.updated AS target_updated "
        "FROM ci_observations c JOIN targets s ON s.id=c.target AND s.revision=c.revision "
        "LEFT JOIN attempts a ON a.target=s.id AND a.revision=c.revision "
        "WHERE c.target='panel' AND c.status='green' AND s.status NOT IN ('disabled', 'uncertain', 'blocked')"
    ).fetchone()
    if row is None:
        return None
    observed = row["observed"]
    if row["attempt_status"] in VERIFIED_ATTEMPTS:
        if row["installed_revision"] != row["revision"] or (
            served_revision is not None and served_revision != row["revision"]
        ):
            return None
        # A successful revision is never sent back to the installer. The worker
        # refreshes last_verified only after observing that SHA on current main.
        if row["target_status"] == "last_verified":
            observed = row["target_updated"]
    if not 0 <= time.time() - observed <= OBSERVATION_MAX_AGE:
        return None
    return dict(row, observed=observed)


def build_samsung_update_router(path: Path, token: str, *, served_revision: str | None = None) -> APIRouter:
    token_bytes = token.encode("ascii")

    def require_token(authorization: str = Header(default="")):
        received = authorization.encode("UTF-8")
        if not hmac.compare_digest(received, b"Bearer " + token_bytes):
            raise HTTPException(401, "samsung_update_unauthorized", headers={"WWW-Authenticate": "Bearer"})

    router = APIRouter(prefix=API_PATH, include_in_schema=False, dependencies=[Depends(require_token)])

    @router.get("/release")
    def release():
        with _connect(path) as db:
            row = _candidate(db, served_revision)
            result = {"status": "unavailable"}
            if row is not None and row["attempt_status"] not in FAILED_ATTEMPT_RECEIPTS:
                result = {
                    "status": "green", "revision": row["revision"], "requestId": "samsung-" + row["revision"],
                    "observedAt": row["observed"], "installedRevision": row["installed_revision"],
                }
            return JSONResponse(result, headers={"Cache-Control": "no-store"})

    @router.post("/requests")
    def request_install(request: InstallRequest):
        if request.requestId != "samsung-" + request.revision:
            raise HTTPException(409, "samsung_update_request_revision_mismatch")
        with _connect(path, write=True) as db:
            receipt = _receipt(db, request.requestId)
            if receipt is None:
                attempt = db.execute(
                    "SELECT status, updated FROM attempts WHERE target='panel' AND revision=?",
                    (request.revision,),
                ).fetchone()
                if attempt is not None and attempt["status"] in FAILED_ATTEMPT_RECEIPTS:
                    # Preserve the recorded result even after the green observation expires.
                    status, reason = FAILED_ATTEMPT_RECEIPTS[attempt["status"]]
                    updated = attempt["updated"]
                else:
                    row = _candidate(db, served_revision)
                    if row is None or row["revision"] != request.revision:
                        raise HTTPException(409, "samsung_release_not_current_or_green")
                    status, reason, updated = "accepted", "", time.time()
                    if row["attempt_status"] in VERIFIED_ATTEMPTS:
                        status = "installed"
                    elif row["attempt_status"] == "deploying":
                        status = "running"
                db.execute(
                    "INSERT INTO panel_requests VALUES (?, ?, ?, ?, ?)",
                    (request.requestId, request.revision, status, reason, updated),
                )
                receipt = _receipt(db, request.requestId)
        return JSONResponse(receipt, status_code=202 if receipt["status"] in {"accepted", "running"} else 200,
                            headers={"Cache-Control": "no-store"})

    @router.get("/requests/{request_id}")
    def request_receipt(request_id: str = ApiPath(pattern=ID_PATTERN)):
        with _connect(path) as db:
            receipt = _receipt(db, request_id)
        return JSONResponse(receipt or {
            "requestId": request_id, "revision": request_id.removeprefix("samsung-"),
            "status": "unknown", "reason": "no_receipt",
        }, headers={"Cache-Control": "no-store"})

    return router


def add_samsung_update_routes(app):
    token_file = os.environ.get("PANEL_SAMSUNG_UPDATE_TOKEN_FILE")
    if os.name != "nt" or not token_file:
        return
    token_path = Path(token_file)
    if not token_path.is_absolute():
        raise ValueError("Samsung update token file must be absolute")
    with token_path.open(encoding="ascii") as stream:
        token = stream.read(513).strip()
    if not 32 <= len(token) <= 512 or any(char.isspace() for char in token):
        raise ValueError("Samsung update token file is invalid")
    db = Path(os.environ["LOCALAPPDATA"]) / "ArtemControlCenterAutoDeploy" / "state.sqlite3"
    app.include_router(build_samsung_update_router(db, token, served_revision=os.environ.get("PANEL_AGENT_BUILD_REVISION", "")))
