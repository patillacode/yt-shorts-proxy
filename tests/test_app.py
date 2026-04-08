import sqlite3
import time

import pytest

import cache


@pytest.fixture
def tmp_db(monkeypatch, tmp_path):
    db = str(tmp_path / "cache.db")
    monkeypatch.setattr(cache, "DB_PATH", db)
    cache.init_db()
    return db


# ─── Video cache ────────────────────────────────────────────────────────────────

def test_video_cache_miss(tmp_db):
    assert cache.get_cached_video("abc123") is None


def test_video_cache_hit_true(tmp_db):
    cache.cache_video("abc123", True)
    assert cache.get_cached_video("abc123") is True


def test_video_cache_hit_false(tmp_db):
    cache.cache_video("xyz789", False)
    assert cache.get_cached_video("xyz789") is False


def test_video_cache_is_permanent(tmp_db):
    cache.cache_video("abc123", True)
    conn = sqlite3.connect(tmp_db)
    conn.execute("UPDATE videos SET cached_at = 0 WHERE id = 'abc123'")
    conn.commit()
    conn.close()
    assert cache.get_cached_video("abc123") is True


# ─── Channel cache ──────────────────────────────────────────────────────────────

def test_channel_cache_miss(tmp_db):
    assert cache.get_cached_channel("mkbhd") is None


def test_channel_cache_hit(tmp_db):
    cache.cache_channel("mkbhd", "UCBcRF18a7Qf58cCRy5xuWwQ")
    assert cache.get_cached_channel("mkbhd") == "UCBcRF18a7Qf58cCRy5xuWwQ"


def test_channel_cache_expired(tmp_db):
    cache.cache_channel("mkbhd", "UCBcRF18a7Qf58cCRy5xuWwQ")
    conn = sqlite3.connect(tmp_db)
    conn.execute(
        "UPDATE channels SET cached_at = ? WHERE handle = 'mkbhd'",
        (int(time.time()) - 90000,),  # 25 hours ago
    )
    conn.commit()
    conn.close()
    assert cache.get_cached_channel("mkbhd") is None
