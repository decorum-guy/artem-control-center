#!/usr/bin/python3 -I
"""One native message, one existing TV command. No URL in argv or logs."""
import json
import re
import struct
import subprocess
import sys
from urllib.parse import parse_qs, urlsplit

ORIGIN = "chrome-extension://iceandojgjebepmilohniekeajmhjcpj/"
COMMAND = (
    "/usr/bin/ssh", "-T", "-o", "IdentitiesOnly=yes", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
    "-o", "ConnectTimeout=5", "-o", "ConnectionAttempts=1", "control-panel-pc",
    'curl.exe -q -sS --noproxy "*" --max-time 39 -H "X-Panel-TV: 1" '
    '-H "Content-Type: application/json" --data-binary @- -w "\\n%{http_code}" '
    'http://127.0.0.1:8787/api/tv/command',
)


def valid(url):
    if not isinstance(url, str) or not 1 <= len(url) <= 2048:
        return False
    if not url.isascii() or any(ord(c) <= 32 or ord(c) == 127 or c == "\\" for c in url):
        return False
    try:
        parts = urlsplit(url)
        return bool(parts.scheme in ("https", "http") and parts.hostname
                    and parts.username is None and parts.port != 0)
    except ValueError:
        return False


def youtube_video(url):
    """Translate direct video links to the executor's narrow watch?v=…&t=… contract."""
    parts = urlsplit(url)
    if parts.port not in (None, 443 if parts.scheme == "https" else 80):
        return None
    host = parts.hostname
    query = parse_qs(parts.query)
    if host in {"youtu.be", "www.youtu.be"}:
        video = parts.path[1:].removesuffix("/")
    elif host in {"youtube.com", "www.youtube.com", "m.youtube.com"}:
        if parts.path in ("/watch", "/watch/"):
            ids = query.get("v", [])
            if len(ids) != 1:
                return None
            video = ids[0]
        else:
            match = re.fullmatch(r"/(?:shorts|live|embed)/([^/]+)/?", parts.path)
            if not match:
                return None
            video = match[1]
    else:
        return None
    if not re.fullmatch(r"[a-zA-Z0-9_-]{11}", video):
        return None
    target = "https://www.youtube.com/watch?v=" + video
    offsets = query.get("t") or query.get("start") or parse_qs(parts.fragment).get("t")
    if offsets and re.fullmatch(r"[0-9]{1,7}s?|(?:[0-9]{1,3}h)?(?:[0-9]{1,3}m)?(?:[0-9]{1,3}s)?", offsets[0]):
        target += "&t=" + offsets[0]
    return target


def dispatch(message):
    if not isinstance(message, dict) or set(message) != {"url"} or not valid(message["url"]):
        return "invalid"
    video = youtube_video(message["url"])
    body = {"action": "open-link", "app": "youtube" if video else "browser",
            "url": video or message["url"]}
    try:
        result = subprocess.run(COMMAND, input=json.dumps(body).encode(), capture_output=True, timeout=46)
    except subprocess.TimeoutExpired:
        return "unconfirmed"
    except OSError:
        return "unavailable"
    if result.returncode:
        # A broken connection can also mean the response was lost after dispatch.
        if result.returncode == 7 or any(reason in result.stderr for reason in (
            b"Could not resolve hostname", b"Permission denied", b"connect to host ",
            b"Host key verification failed"
        )):
            return "unavailable"
        return "unconfirmed"
    try:
        raw, code = result.stdout.rsplit(b"\n", 1)
        if code in (b"400", b"422"):
            return "invalid"
        reply = json.loads(raw)
        outcome = reply.get("outcome")
        if outcome in ("offline", "busy", "invalid", "unauthorized"):
            return outcome
        if code == b"200":
            if outcome == "app-open" and reply.get("linkRequested") is True:
                # The installed worker reserves "app-open" for browser-specific advice.
                return "sent" if video else "app-open"
            if outcome == "sent":
                return "sent"
    except (ValueError, AttributeError):
        pass
    return "unconfirmed"


def handle(origin, reader, writer):
    if origin != ORIGIN:
        return
    try:
        length, = struct.unpack("<I", reader.read(4))
        if not 0 < length <= 16384:
            return
        data = reader.read(length)
        if len(data) != length:
            return
        message = json.loads(data)
    except (ValueError, struct.error, RecursionError):
        return
    payload = json.dumps({"status": dispatch(message)}).encode()
    writer.write(struct.pack("<I", len(payload)) + payload)
    writer.flush()


if __name__ == "__main__":
    handle(sys.argv[1] if len(sys.argv) > 1 else "", sys.stdin.buffer, sys.stdout.buffer)
