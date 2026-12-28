"""Samsung-only Happ Proxy recovery for the two Panel Agent music checks.

The recurring task owns no panel credentials. No provider requests other than
unauthenticated, certificate-verified HTTPS through the fixed loopback proxy.
"""
from __future__ import annotations

import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import socket
import sqlite3
import ssl
import subprocess
import sys
import time
from contextlib import contextmanager

HERE = Path(__file__).resolve().parent
PORT = 10809
LOOPBACK = "127.0.0.1"
APP = Path(r"C:\Program Files\FlyFrogLLC\Happ\Happ.exe")
PREFS = r"Software\Happ\OrganizationDefaults\Preferences"
LAUNCHER = "Panel-Happ-Start-20261228"
COOLDOWN = 1800
MAX_TRIES = 3
CHECKS = ("youtube-music-library", "youtube-music-oauth")
OK = ("ready", "connected")
AUTH = {"auth_required", "wrong_channel", "not_configured", "recovering"}
NETWORK = {"proxy_unavailable", "unavailable"}
KEY = re.compile(r"[a-f0-9]{24}")
READY_PATH = "/health/ready"


class Guard(Exception):
    """Fixed status only. Do not copy upstream messages into status."""


def need(condition, reason):
    if not condition:
        raise Guard(reason)


def digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def panel_get(path):
    client = http.client.HTTPConnection(LOOPBACK, 8787, timeout=5)
    try:
        client.request("GET", path, headers={"Cache-Control": "no-cache"})
        response = client.getresponse()
        need(response.status == 200, "panel_unavailable")
        return json.loads(response.read(4_000_000))
    finally:
        client.close()


def panel():
    ready = panel_get(READY_PATH)
    need(ready.get("ok") is True and ready.get("mode") == "production", "panel_not_ready")
    snapshot = panel_get("/api/v1/snapshot")
    need(snapshot.get("mode") == "production", "not_production")
    items = [s for s in snapshot["services"] if s.get("id") in CHECKS]
    states = {s["id"]: s["data"]["connection"] for s in items}
    need(len(items) == len(states) == 2, "missing_checks")
    return tuple(states[k] for k in CHECKS)


def tunnel(host, path, status):
    # HTTPSConnection wraps the CONNECT tunnel using the target hostname for TLS.
    client = http.client.HTTPSConnection(LOOPBACK, PORT, timeout=6, context=ssl.create_default_context())
    client.set_tunnel(host, 443)
    try:
        client.connect()
        need(client.sock.getpeername() == (LOOPBACK, PORT), "foreign_peer")
        client.request("GET", path, headers={"Host": host, "Connection": "close"})
        return client.getresponse().status == status
    except (OSError, http.client.HTTPException):
        return False
    finally:
        client.close()


def https_ok():
    return (runtime()["port"]
            and tunnel("music.youtube.com", "/generate_204", 204)
            and tunnel("www.googleapis.com", "/discovery/v1/apis/youtube/v3/rest", 200))


def rank(fresh, excluded):
    # No cached measurements and no latency without an unambiguous row.
    return sorted((ms, key) for key, ms in fresh.items()
                  if KEY.fullmatch(key) and key not in excluded
                  and type(ms) is int and 0 < ms <= 5000)[:MAX_TRIES]


def command(args, timeout=15):
    result = subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True,
                            timeout=timeout, creationflags=subprocess.CREATE_NO_WINDOW)
    need(result.returncode == 0, "native_check_failed")
    return result.stdout.decode("ascii").strip()


def powershell(*args, timeout=15):
    return command([str(Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"),
                    "-NoLogo", "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden", *args], timeout)


def subscription():
    path = Path(os.environ["LOCALAPPDATA"]) / "Happ/subs.db"
    db = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=2)
    try:
        count, stamp = db.execute("SELECT COUNT(*),MAX(updated_at) FROM subscriptions").fetchone()
        need(count == 1 and isinstance(stamp, str), "ambiguous_subscription")
        return stamp
    finally:
        db.close()


def updated_marker(tail):
    # Happ prefixes a successful update with an opaque nonnumeric local ID.
    # Only the completion of the last started operation counts.
    _, started, last = tail.lower().rpartition(b"starting update")
    return bool(started and re.search(rb"(?m)^\[[^\r\n\]]+\] subscription #[^\s]{1,100} updated\b", last))


def profile():
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, PREFS) as prefs:
        with winreg.OpenKey(prefs, "AdvancedSettings") as flags:
            need(str(winreg.QueryValueEx(flags, "tun")[0]).lower() == "false"
                 and str(winreg.QueryValueEx(flags, "systemProxy")[0]).lower() == "true", "mode_changed")
        sub, guid, name = (winreg.QueryValueEx(prefs, k)[0] for k in
                           ("lastSubscription", "lastServerGuid", "lastServerName"))
    need(type(sub) is int and sub > 0 and all(isinstance(v, str) and v for v in (guid, name)), "profile_missing")
    sub = str(sub)
    return digest(sub), digest(sub + "|" + guid), bool(re.search(r"лучшая\s+локация|best location", name, re.I))


def runtime():
    # Bound to exactly one interactive Happ and its own loopback Xray child.
    return json.loads(powershell("-Command", r"""
$ErrorActionPreference='Stop'
$ProgressPreference='SilentlyContinue'
$app='C:\Program Files\FlyFrogLLC\Happ'
if((Get-Item "$app\Happ.exe").VersionInfo.FileVersion -ne '4.8.3.640'){exit 2}
$h=@(Get-Process -Name Happ -ErrorAction SilentlyContinue)
if($h.Count -gt 1 -or ($h.Count -and ($h[0].Path -ine "$app\Happ.exe" -or $h[0].SessionId -ne (Get-Process -Id $PID).SessionId))){exit 3}
$l=@(Get-NetTCPConnection -State Listen |Where-Object LocalPort -eq 10809)
if($l.Count){
 if(!$h.Count -or $l.Count -ne 1 -or $l[0].LocalAddress -ne '127.0.0.1'){exit 4}
 $c=Get-CimInstance Win32_Process -Filter "ProcessId=$($l[0].OwningProcess)"
 if($c.ExecutablePath -ine "$app\core\xray.exe" -or $c.ParentProcessId -ne $h[0].Id){exit 5}
}
$core=@(Get-Process -Name xray -ErrorAction SilentlyContinue|Where-Object Path -eq "$app\core\xray.exe")
@{client=($h.Count -eq 1);port=($l.Count -eq 1);core=($core.Count -gt 0)} | ConvertTo-Json -Compress
"""))


def ui(action, expected="none", target="none"):
    args = ["-File", str(HERE / "happ-ui.ps1"), "-Action", action, "-Expected", expected, "-Target", target]
    raw = powershell(*args, timeout=55 if action == "Ping" else 20)
    return json.loads(raw) if raw else {}


def listening():
    with socket.socket() as sock:
        sock.settimeout(1)
        return sock.connect_ex((LOOPBACK, PORT)) == 0


def main_window_class(name):
    # Win32 exposes the Qt platform window. UI Automation exposes its QML root.
    return bool(re.fullmatch(r"Qt6\d+QWindowIcon|Main_QMLTYPE_\d+", name))


def keep_behind_panel(seconds):
    """Only during a new --autostart: keep this application's main window below the kiosk."""
    import ctypes
    from ctypes import wintypes as w
    user = ctypes.WinDLL("user32")
    user.SetWindowPos.argtypes = [w.HWND, w.HWND, ctypes.c_int, ctypes.c_int,
                                  ctypes.c_int, ctypes.c_int, w.UINT]
    user.GetWindowThreadProcessId.argtypes = [w.HWND, ctypes.POINTER(w.DWORD)]
    user.GetClassNameW.argtypes = [w.HWND, w.LPWSTR, ctypes.c_int]
    user.GetWindowRect.argtypes = [w.HWND, ctypes.POINTER(w.RECT)]
    user.GetWindow.argtypes = [w.HWND, w.UINT]
    user.GetWindow.restype = w.HWND
    callback = ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    owner = int(powershell("-Command", r"""
        $ErrorActionPreference='Stop'
        for($i=0;$i -lt 100;$i++){
          $p=@(Get-Process -Name Happ -ErrorAction SilentlyContinue)
          if($p.Count -gt 0){
            if($p.Count -ne 1 -or $p[0].Path -ine 'C:\Program Files\FlyFrogLLC\Happ\Happ.exe' -or
               $p[0].SessionId -ne (Get-Process -Id $PID).SessionId){exit 2}
            $p[0].Id
            exit 0
          }
          Start-Sleep -Milliseconds 100
        }
        exit 3
    """))

    @callback
    def background(window, unused):
        pid = w.DWORD()
        user.GetWindowThreadProcessId(window, ctypes.byref(pid))
        if pid.value == owner:
            name = ctypes.create_unicode_buffer(100)
            user.GetClassNameW(window, name, 100)
            rect = w.RECT()
            if (main_window_class(name.value) and not user.GetWindow(window, 4)
                    and user.GetWindowRect(window, ctypes.byref(rect))
                    and rect.right-rect.left >= 900 and rect.bottom-rect.top >= 500):
                # HWND_BOTTOM, SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE.
                user.SetWindowPos(window, 1, 0, 0, 0, 0, 0x13)
        return True

    until = time.monotonic() + seconds
    while time.monotonic() < until:
        user.EnumWindows(background, 0)
        time.sleep(.15)


def wait_for(predicate, seconds):
    end = time.monotonic() + seconds
    while True:
        if predicate():
            return True
        if time.monotonic() >= end:
            return False
        time.sleep(1)


class Happ:
    def __init__(self):
        self.subscription, self.identity, self.best = profile()
        scope = HERE / "subscription.sha256"
        if scope.exists():
            need(scope.read_text(encoding="ascii") == self.subscription, "other_subscription")
        else:
            need(sys.argv[1:] == ["--inspect"], "inspection_required")
        self.stamp = subscription()
        self.started_at = time.time()
        self.log = Path(os.environ["LOCALAPPDATA"]) / "Happ/logs/subscription_log.txt"
        self.old_size = self.log.stat().st_size if self.log.exists() else 0

    def guard(self):
        need(not (HERE / "pause").exists(), "paused")
        need(profile()[:2] == (self.subscription, self.identity), "selection_changed")
        need(subscription() == self.stamp, "subscription_changed")

    def via(self, operation):
        self.guard()
        need(operation in ("connect", "disconnect"), "invalid_action")
        need(runtime()["client"], "client_missing")
        info = subprocess.STARTUPINFO()
        info.dwFlags = subprocess.STARTF_USESHOWWINDOW
        info.wShowWindow = subprocess.SW_HIDE
        result = subprocess.run([str(APP), "happ://" + operation], cwd=APP.parent,
                                startupinfo=info, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, timeout=12)
        need(result.returncode == 0, "handoff_failed")

    def disconnect(self):
        self.guard()
        status = runtime()
        if status["port"] or status["core"]:
            self.via("disconnect")
            need(wait_for(lambda: not listening() and not runtime()["core"], 15), "still_connected")
            time.sleep(2)

    def launch(self):
        self.guard()
        missing = not runtime()["client"]
        if missing:
            # Recheck the demand-only action, including its principal, before use.
            powershell("-File", str(HERE / "install.ps1"), "-Mode", "StartClient")
            keep_behind_panel(10)
            need(runtime()["client"], "client_missing")
        need(profile()[:2] == (self.subscription, self.identity), "selection_changed")
        # A new client may have refreshed automatically while disconnected.
        refreshed = self.updated()
        if refreshed:
            self.stamp = subscription()
        return missing, refreshed

    def updated(self):
        if subscription() == self.stamp:
            return False
        if not self.log.is_file() or self.log.stat().st_mtime < self.started_at - 1:
            return False
        size = self.log.stat().st_size
        with self.log.open("rb") as stream:
            stream.seek(max(self.old_size if size >= self.old_size else 0, size-8192))
            return updated_marker(stream.read(8192))

    def refresh(self):
        # --autostart can already have completed the pending subscription refresh.
        if not self.updated():
            self.guard()
            ui("Refresh", self.identity)
        need(wait_for(self.updated, 35), "refresh_unconfirmed")
        self.stamp = subscription()
        time.sleep(2)
        self.guard()

    def select(self, key):
        self.disconnect()
        self.guard()
        previous = self.identity
        ui("Select", previous, key)
        need(wait_for(lambda: profile()[1] != previous, 8), "selection_unconfirmed")
        sub, self.identity, self.best = profile()
        need(sub == self.subscription and self.best == (key == "best"), "unexpected_selection")
        self.guard()

    def connect(self):
        self.guard()
        if not runtime()["port"]:
            self.via("connect")
            if not wait_for(listening, 20):
                return False
        self.guard()
        return runtime()["port"]

    def ping(self):
        self.guard()
        need(self.best, "not_best")
        result = ui("Ping", self.identity)
        self.guard()
        return result["fresh"]

    def inspect(self):
        return ui("Inspect", self.identity)

    def prepare_return(self):
        # A failed refresh can still change the local DB timestamp. Only the
        # original subscription and an unchanged, known selection may resume.
        need(profile()[:2] == (self.subscription, self.identity), "selection_changed")
        self.stamp = subscription()


def verify_route(backend, sleep=time.sleep, probe=https_ok, read=panel):
    """The socket can start long before TLS. Never fail over on account state."""
    if not backend.connect():
        return "network"
    good = 0
    for _ in range(4):
        sleep(5)
        backend.guard()
        if probe():
            good += 1
            if good >= 2:
                break
        else:
            good = 0
    if not good:
        return "account" if AUTH.intersection(read()) else "network"
    # The panel performs its own two authenticated reads every 300 seconds.
    # A missing snapshot, slow verification, or login problem is not a bad server.
    for _ in range(36):
        sleep(10)
        backend.guard()
        states = read()
        if AUTH.intersection(states):
            return "account"
        if states == OK:
            if probe():
                return "verified"
    if probe():
        return "panel_pending"
    sleep(8)
    return "panel_pending" if probe() else "network"


def checkpoint(state, save, stage):
    state["result"] = stage
    save(state)


def restore(backend, state, save):
    original = state["undo"]
    backend.prepare_return()
    if backend.identity != original["identity"]:
        need(backend.subscription == original["subscription"], "subscription_changed")
        need(backend.identity == state.get("trying"), "selection_changed")
        backend.select(original["key"])
    need(backend.identity == original["identity"], "restore_unconfirmed")
    up = backend.connect()
    state.pop("undo", None)
    state.pop("trying", None)
    checkpoint(state, save, "original_restored" if up else "original_selected_offline")


def recover(backend, state, save, verify=verify_route, sleep=time.sleep):
    origin = "best" if backend.best else state.get("selected")
    need(backend.best or (state.get("managed") == backend.identity and KEY.fullmatch(origin or "")),
         "manual_profile")
    missing, refreshed = backend.launch()
    if not (missing and backend.best):
        frame = backend.inspect()
        need(origin in frame["keys"] and frame["best"] == backend.best, "unknown_selection")
    state["undo"] = {"key": origin, "identity": backend.identity, "subscription": backend.subscription}
    checkpoint(state, save, "recovering")
    try:
        backend.disconnect()
        if not refreshed:
            backend.refresh()
        if origin != "best":
            need(origin in backend.inspect()["keys"], "no_rollback_row")
            backend.select("best")
            state["trying"] = backend.identity
        checkpoint(state, save, "best_check")
        outcome = verify(backend)
        if outcome != "network":
            if origin != "best" and outcome != "verified":
                return
            state.pop("undo")
            state.pop("trying", None)
            state.pop("managed", None)
            state.pop("selected", None)
            checkpoint(state, save, outcome)
            return
        backend.disconnect()
        ranked = rank(backend.ping(), {origin})
        for _, key in ranked:
            sleep(15)
            backend.guard()
            layout = backend.inspect()
            need(origin in layout["keys"], "no_rollback_row")
            if key not in layout["keys"]:
                continue
            backend.select(key)
            state["trying"] = backend.identity
            checkpoint(state, save, "candidate_check")
            outcome = verify(backend)
            if outcome == "verified":
                state.update(managed=backend.identity, selected=key)
                state.pop("undo")
                state.pop("trying", None)
                checkpoint(state, save, "verified_alternative")
                return
            if outcome != "network":
                break
            backend.disconnect()
    finally:
        if "undo" in state:
            restore(backend, state, save)


def tick(state, save, now, read=panel, port=listening, probe=https_ok, factory=Happ, run=recover):
    if (HERE / "pause").exists():
        return
    if "undo" in state:
        # A previous invocation was interrupted. Only restore an owned selection.
        if now >= state.get("retry_restore", 0):
            state["retry_restore"] = now + COOLDOWN
            checkpoint(state, save, "restore_pending")
            restore(factory(), state, save)
        return
    states = read()
    open_port = port()
    if AUTH.intersection(states):
        reason = "account"
    elif states == OK and open_port:
        reason = "healthy"
    elif not NETWORK.intersection(states):
        reason = "pending"
    elif now < state.get("next", 0):
        state["failed"] = []
        checkpoint(state, save, "cooldown")
        return
    elif open_port and probe():
        reason = "panel_pending"
    else:
        reason = "network"
    if reason != "network":
        state["failed"] = []
        checkpoint(state, save, reason)
        return
    samples = [v for v in state.get("failed", []) if 0 <= now-v <= 240]
    if not samples or now - samples[-1] >= 45:
        samples.append(now)
    state["failed"] = samples[-3:]
    if len(samples) < 3 or now - samples[0] < 105:
        checkpoint(state, save, "observing")
        return
    history = [v for v in state.get("cycles", []) if now-v < 21600]
    if now < state.get("next", 0) or len(history) >= 3:
        checkpoint(state, save, "cooldown")
        return
    backend = factory()
    # Do not let a stale panel error interrupt a newly healthy route.
    again = read()
    if AUTH.intersection(again) or not NETWORK.intersection(again) or (port() and probe()):
        state["failed"] = []
        checkpoint(state, save, "recovered_without_action")
        return
    state.update(cycles=history+[now], next=now+COOLDOWN, failed=[])
    checkpoint(state, save, "reserved")
    started = time.monotonic()
    try:
        run(backend, state, save)
    except Guard as exc:
        state["result"] = str(exc)
        raise
    except Exception:
        state["result"] = "check_failed"
        raise
    finally:
        state["next"] = now + int(time.monotonic()-started) + COOLDOWN
        state["last_cycle"] = state["result"]
        save(state)


@contextmanager
def exclusive(directory):
    import msvcrt
    with (directory / "worker.lock").open("a+b") as handle:
        handle.seek(0)
        try:
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            yield False
            return
        try:
            yield True
        finally:
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)


def save_state(state):
    state["checked"] = int(time.time())
    temporary = HERE / "status.tmp"
    temporary.write_text(json.dumps(state), encoding="ascii")
    for attempt in range(4):
        try:
            temporary.replace(HERE / "status.json")
            return
        except PermissionError:
            if attempt == 3:
                raise
            time.sleep(.08)


def main():
    if sys.argv[1:] == ["--inspect"]:
        report = {}
        try:
            backend = Happ()
            report["best"] = backend.best
            info = runtime()
            report["ownedPort"] = info["port"]
            frame = backend.inspect() if info["client"] else {}
            report.update(rows=frame.get("count"), uiBest=frame.get("best"))
            report.update(https=info["port"] and https_ok(), checks=panel())
            scope = HERE / "subscription.sha256"
            if not scope.exists() and backend.best and report["uiBest"] and report["https"] and report["checks"] == OK:
                with scope.open("x", encoding="ascii") as output:
                    output.write(backend.subscription)
        except Guard as exc:
            report["error"] = str(exc)
        except Exception as exc:
            report["error"] = type(exc).__name__
        (HERE / "acceptance.json").write_text(json.dumps(report), encoding="ascii")
        return
    need(sys.argv[1:] == ["--watch"], "invalid_operation")
    with exclusive(HERE) as acquired:
        if not acquired:
            return
        path = HERE / "status.json"
        state = json.loads(path.read_text(encoding="ascii")) if path.exists() else {}
        try:
            tick(state, save_state, int(time.time()))
        except Guard as exc:
            checkpoint(state, save_state, str(exc))
        except Exception:
            checkpoint(state, save_state, "check_failed")


if __name__ == "__main__":
    main()
