import os
import sqlite3
import time

DB_PATH = os.environ.get("DB_PATH", "/data/cache.db")


def init_db() -> None:
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS videos (
            id TEXT PRIMARY KEY,
            is_short INTEGER NOT NULL,
            cached_at INTEGER NOT NULL
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS channels (
            handle TEXT PRIMARY KEY,
            channel_id TEXT NOT NULL,
            cached_at INTEGER NOT NULL
        )
    """)
    conn.commit()
    conn.close()


def get_cached_video(video_id: str) -> bool | None:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    row = conn.execute(
        "SELECT is_short FROM videos WHERE id = ?", (video_id,)
    ).fetchone()
    conn.close()
    return bool(row[0]) if row is not None else None


def cache_video(video_id: str, is_short: bool) -> None:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.execute(
        "INSERT OR REPLACE INTO videos (id, is_short, cached_at) VALUES (?, ?, ?)",
        (video_id, int(is_short), int(time.time())),
    )
    conn.commit()
    conn.close()


def get_cached_channel(handle: str) -> str | None:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    row = conn.execute(
        "SELECT channel_id FROM channels WHERE handle = ? AND cached_at > ?",
        (handle, int(time.time()) - 86400),
    ).fetchone()
    conn.close()
    return row[0] if row is not None else None


def cache_channel(handle: str, channel_id: str) -> None:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.execute(
        "INSERT OR REPLACE INTO channels (handle, channel_id, cached_at) VALUES (?, ?, ?)",
        (handle, channel_id, int(time.time())),
    )
    conn.commit()
    conn.close()
