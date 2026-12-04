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

    def legacy_choice(self, channel, track):
        # Old keys are one-way hashes. Only an exact observed track/account
        # can identify a row. Only manual choices used the seven-day interval.
        key = digest(channel, "match", track_key(track))
        row = self.memory["youtube"].get(key)
        if row is None and self.db is not None:
            row = self.db.execute("SELECT observed,expires,value FROM likes_v1 WHERE provider='youtube' AND key=?",
                                  (key,)).fetchone()
        if row and abs(row[1] - row[0] - CHOICE_TTL) < .001:
            try:
                single, options = json.loads(row[2])
                if single and options == []:
                    return decode_candidate(single)
            except (TypeError, ValueError):
                pass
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


class LinkChanged(Exception):
    """Another deliberate choice won the revision check."""


class ManualLinks:
    """Owner's catalogue choices, separate from the evictable account cache."""

    def __init__(self, cache_path):
        self.path = cache_path.with_name("music-manual-links.sqlite3") if cache_path else ":memory:"
        self.connection = None

    def _db(self):
        if self.connection is None:
            db = sqlite3.connect(self.path, timeout=0.25)
            try:
                db.execute("""CREATE TABLE IF NOT EXISTS manual_links (
                    source_provider TEXT NOT NULL, source_id TEXT NOT NULL, revision INTEGER NOT NULL,
                    candidate TEXT, PRIMARY KEY(source_provider,source_id))""")
            except sqlite3.Error:
                db.close()
                raise
            self.connection = db
        return self.connection

    def read(self, source_id):
        row = self._db().execute(
            "SELECT revision,candidate FROM manual_links WHERE source_provider='yandex' AND source_id=?",
            (source_id,)).fetchone()
        if row is None:
            return 0, None
        return row[0], decode_candidate(json.loads(row[1])) if row[1] is not None else None

    def change(self, source_id, revision, candidate):
        if not source_id:
            raise ValueError("Missing source id")
        value = encode_candidate(candidate) if candidate else None
        if value is not None:
            decode_candidate(value)
        db = self._db()
        with db:
            # Start the write transaction before checking the expected version.
            db.execute("BEGIN IMMEDIATE")
            if self.read(source_id)[0] != revision:
                raise LinkChanged
            db.execute("INSERT OR REPLACE INTO manual_links VALUES ('yandex',?,?,?)",
                       (source_id, revision + 1, json.dumps(value, ensure_ascii=False) if value else None))
        return revision + 1

    def close(self):
        if self.connection is not None:
            self.connection.close()
            self.connection = None
