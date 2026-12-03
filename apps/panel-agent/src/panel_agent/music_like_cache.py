"""Small, optional runtime cache. Only verified provider accounts own entries."""
from __future__ import annotations

import hashlib
import json
import sqlite3
from collections import OrderedDict
from datetime import datetime
from pathlib import Path

from .music_matching import Candidate, Track, VIDEO_ID

RATING_TTL = 45
FAILURE_TTL = 20
MATCH_TTL = 24 * 3600
CHOICE_TTL = 7 * MATCH_TTL
NEGATIVE_TTL = 300
VERIFIED_TTL = 3600
MAX_ENTRIES = 1000
MAX_VALUE = 12 * 1024


def digest(*values) -> str:
    return hashlib.sha256(json.dumps(values, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


def track_key(track: Track) -> str:
    return digest("station-yandex", track.source_id, track.title, track.artist, track.album, track.duration)


def encode_candidate(item: Candidate) -> list:
    return [item.video_id, item.title, list(item.artists), item.album, item.duration]


def decode_candidate(row) -> Candidate:
    video, title, artists, album, duration = row
    if not (isinstance(video, str) and VIDEO_ID.fullmatch(video) and isinstance(title, str)
            and 0 < len(title) <= 512 and isinstance(artists, list) and len(artists) <= 30
            and all(isinstance(s, str) and len(s) <= 512 for s in artists)
            and (album is None or isinstance(album, str) and len(album) <= 512)
            and (duration is None or type(duration) is int and duration >= 0)):
        raise ValueError("Invalid cached recording")
    return Candidate(video, title, tuple(artists), album, duration)


class LikeCache:
    def __init__(self, path: Path | None, clock):
        self.clock = clock
        self.memory = {p: OrderedDict() for p in ("yandex", "youtube")}
        self.db = None
        if path is not None:
            try:
                path.parent.mkdir(parents=True, exist_ok=True)
                # Refuse unexpectedly large or unrelated files. The cache is disposable.
                if path.exists() and path.stat().st_size > 32 * 1024 * 1024:
                    return
                self.db = sqlite3.connect(path, timeout=0.1)
                self.db.execute("PRAGMA max_page_count=8192")
                self.db.execute("""CREATE TABLE IF NOT EXISTS likes_v1
                    (provider TEXT, key TEXT, observed REAL, expires REAL, value TEXT,
                     PRIMARY KEY(provider,key))""")
            except (OSError, sqlite3.Error):
                self.close()

    def close(self):
        if self.db is not None:
            self.db.close()
            self.db = None

    def clear_provider(self, provider):
        self.memory[provider].clear()
        if self.db is not None:
            try:
                with self.db:
                    self.db.execute("DELETE FROM likes_v1 WHERE provider=?", (provider,))
            except sqlite3.Error:
                self.close()

    def _remember(self, provider, key, row):
        entries = self.memory[provider]
        entries[key] = row
        entries.move_to_end(key)
        if len(entries) > MAX_ENTRIES:
            entries.popitem(last=False)

    def get(self, provider, account, kind, identity):
        key = digest(account, kind, identity)
        row = self.memory[provider].get(key)
        if row is None and self.db is not None:
            try:
                row = self.db.execute("SELECT observed,expires,value FROM likes_v1 WHERE provider=? AND key=?",
                                      (provider, key)).fetchone()
            except sqlite3.Error:
                self.close()
        if row is None:
            return None
        try:
            observed, expires, value = row
            now = self.clock()
            if not (observed <= now.timestamp() < expires <= observed + CHOICE_TTL) or len(value) > MAX_VALUE:
                return None
            parsed = json.loads(value)
            self._remember(provider, key, row)
            return parsed, datetime.fromtimestamp(observed, tz=now.tzinfo).isoformat()
        except (ValueError, TypeError, OSError, OverflowError):
            return None

    def put(self, provider, account, kind, identity, value, ttl, *, observed=None):
        stamp = observed or self.clock()
        when = stamp.timestamp()
        key = digest(account, kind, identity)
        data = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
        if len(data.encode()) <= MAX_VALUE:
            row = (when, when + ttl, data)
            self._remember(provider, key, row)
            if self.db is not None:
                try:
                    with self.db:
                        self.db.execute("DELETE FROM likes_v1 WHERE expires<=?", (when,))
                        self.db.execute("INSERT OR REPLACE INTO likes_v1 VALUES (?,?,?,?,?)", (provider, key, *row))
                        self.db.execute("""DELETE FROM likes_v1 WHERE rowid IN (SELECT rowid FROM likes_v1
                            WHERE provider=? ORDER BY observed DESC,rowid DESC LIMIT -1 OFFSET ?)""",
                                        (provider, MAX_ENTRIES))
                except sqlite3.Error:
                    self.close()
        return value, stamp.isoformat()
