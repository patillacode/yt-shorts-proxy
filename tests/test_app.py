import http.client
import json
import sqlite3
import threading
import time
from unittest.mock import MagicMock

import pytest

import app
import cache
import detect
import notify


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


# ─── detect_short ───────────────────────────────────────────────────────────────

def test_detect_short_returns_true(tmp_db, monkeypatch):
    monkeypatch.setattr(detect, "REQUEST_DELAY", 0.0)
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {"width": 113, "height": 200}
    monkeypatch.setattr(detect._client, "get", lambda url, **kw: mock_resp)
    assert detect.detect_short("abc123") is True


def test_detect_short_returns_false_for_regular_video(tmp_db, monkeypatch):
    monkeypatch.setattr(detect, "REQUEST_DELAY", 0.0)
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {"width": 200, "height": 113}
    monkeypatch.setattr(detect._client, "get", lambda url, **kw: mock_resp)
    assert detect.detect_short("abc123") is False


def test_detect_short_raises_on_error(tmp_db, monkeypatch):
    monkeypatch.setattr(detect, "REQUEST_DELAY", 0.0)
    def raise_error(url, **kw):
        raise Exception("connection refused")
    monkeypatch.setattr(detect._client, "get", raise_error)
    with pytest.raises(Exception, match="connection refused"):
        detect.detect_short("abc123")


def test_detect_short_uses_cache(tmp_db, monkeypatch):
    monkeypatch.setattr(detect, "REQUEST_DELAY", 0.0)
    cache.cache_video("cached_id", True)
    called = []
    def should_not_be_called(url, **kw):
        called.append(True)
    monkeypatch.setattr(detect._client, "get", should_not_be_called)
    assert detect.detect_short("cached_id") is True
    assert called == []


def test_detect_short_caches_result(tmp_db, monkeypatch):
    monkeypatch.setattr(detect, "REQUEST_DELAY", 0.0)
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {"width": 113, "height": 200}
    call_count = []
    def count_calls(url, **kw):
        call_count.append(1)
        return mock_resp
    monkeypatch.setattr(detect._client, "get", count_calls)
    detect.detect_short("new_id")
    detect.detect_short("new_id")
    assert len(call_count) == 1  # second call hit cache


def test_detect_short_returns_false_without_caching_on_non_200(tmp_db, monkeypatch):
    monkeypatch.setattr(detect, "REQUEST_DELAY", 0.0)
    mock_resp = MagicMock()
    mock_resp.status_code = 401
    monkeypatch.setattr(detect._client, "get", lambda url, **kw: mock_resp)
    assert detect.detect_short("restricted_id") is False
    assert cache.get_cached_video("restricted_id") is None


def test_detect_short_raises_on_missing_dimensions(tmp_db, monkeypatch):
    monkeypatch.setattr(detect, "REQUEST_DELAY", 0.0)
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {}
    monkeypatch.setattr(detect._client, "get", lambda url, **kw: mock_resp)
    with pytest.raises(ValueError, match="no dimensions"):
        detect.detect_short("weird_id")


# ─── resolve_channel ────────────────────────────────────────────────────────────

def make_channel_page(channel_id: str) -> bytes:
    return f'''<html><head>
<script>"channelId":"{channel_id}","title"</script>
</head></html>'''.encode()


def test_resolve_channel_extracts_id(tmp_db, monkeypatch):
    monkeypatch.setattr(detect, "REQUEST_DELAY", 0.0)
    mock_resp = MagicMock()
    mock_resp.text = make_channel_page("UCBcRF18a7Qf58cCRy5xuWwQ").decode()
    monkeypatch.setattr(detect._client, "get", lambda url, **kw: mock_resp)
    assert detect.resolve_channel("@mkbhd") == "UCBcRF18a7Qf58cCRy5xuWwQ"


def test_resolve_channel_strips_at_prefix(tmp_db, monkeypatch):
    monkeypatch.setattr(detect, "REQUEST_DELAY", 0.0)
    mock_resp = MagicMock()
    mock_resp.text = make_channel_page("UCBcRF18a7Qf58cCRy5xuWwQ").decode()
    monkeypatch.setattr(detect._client, "get", lambda url, **kw: mock_resp)
    assert detect.resolve_channel("mkbhd") == "UCBcRF18a7Qf58cCRy5xuWwQ"


def test_resolve_channel_returns_none_on_error(tmp_db, monkeypatch):
    monkeypatch.setattr(detect, "REQUEST_DELAY", 0.0)
    def raise_error(url, **kw):
        raise Exception("timeout")
    monkeypatch.setattr(detect._client, "get", raise_error)
    assert detect.resolve_channel("@unknown") is None


def test_resolve_channel_returns_none_when_id_not_found(tmp_db, monkeypatch):
    monkeypatch.setattr(detect, "REQUEST_DELAY", 0.0)
    mock_resp = MagicMock()
    mock_resp.text = "<html><body>No channel here</body></html>"
    monkeypatch.setattr(detect._client, "get", lambda url, **kw: mock_resp)
    assert detect.resolve_channel("@ghost") is None


def test_resolve_channel_uses_cache(tmp_db, monkeypatch):
    monkeypatch.setattr(detect, "REQUEST_DELAY", 0.0)
    cache.cache_channel("mkbhd", "UCBcRF18a7Qf58cCRy5xuWwQ")
    called = []
    def should_not_be_called(url, **kw):
        called.append(True)
    monkeypatch.setattr(detect._client, "get", should_not_be_called)
    assert detect.resolve_channel("@mkbhd") == "UCBcRF18a7Qf58cCRy5xuWwQ"
    assert called == []


# ─── notify / ErrorTracker ──────────────────────────────────────────────────────

@pytest.fixture
def tracker():
    t = notify.ErrorTracker()
    t.threshold = 3
    t.window = 60
    t.cooldown = 3600
    return t


def test_no_notification_below_threshold(tracker):
    sent = []
    tracker._send = lambda msg, video_id: sent.append(msg)
    for _ in range(2):
        tracker.record_failure("vid1", "HTTP 429")
    assert sent == []


def test_notification_fires_at_threshold(tracker):
    sent = []
    tracker._send = lambda msg, video_id: sent.append((msg, video_id))
    for _ in range(3):
        tracker.record_failure("vid1", "HTTP 429")
    assert len(sent) == 1
    assert "vid1" in sent[0][1]


def test_cooldown_prevents_second_notification(tracker):
    sent = []
    tracker._send = lambda msg, video_id: sent.append(msg)
    for _ in range(3):
        tracker.record_failure("vid1", "HTTP 429")
    for _ in range(3):
        tracker.record_failure("vid2", "HTTP 429")
    assert len(sent) == 1


def test_cooldown_allows_notification_after_expiry(tracker):
    sent = []
    tracker._send = lambda msg, video_id: sent.append(msg)
    tracker.cooldown = 0  # No cooldown
    for _ in range(3):
        tracker.record_failure("vid1", "HTTP 429")
    for _ in range(3):
        tracker.record_failure("vid2", "HTTP 429")
    assert len(sent) == 2


def test_errors_outside_window_are_ignored(tracker):
    sent = []
    tracker._send = lambda msg, video_id: sent.append(msg)
    old_time = time.time() - 120
    tracker._errors = [old_time, old_time]
    tracker.record_failure("vid1", "HTTP 429")  # Only 1 in window
    assert sent == []


def test_ntfy_send(monkeypatch):
    sent = []
    def fake_post(url, **kwargs):
        sent.append((url, kwargs))
        resp = MagicMock()
        resp.raise_for_status = MagicMock()
        return resp
    monkeypatch.setenv("NTFY_URL", "https://ntfy.sh/test-topic")
    monkeypatch.setenv("NTFY_PRIORITY", "high")
    t = notify.ErrorTracker()
    monkeypatch.setattr(t._http, "post", fake_post)
    t._send_ntfy("[yt-shorts-proxy] 5 errors", "dQw4w9WgXcW")
    assert len(sent) == 1
    assert sent[0][0] == "https://ntfy.sh/test-topic"


def test_telegram_send(monkeypatch):
    sent = []
    def fake_post(url, **kwargs):
        sent.append((url, kwargs))
        resp = MagicMock()
        resp.raise_for_status = MagicMock()
        return resp
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "fake-token")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "12345")
    t = notify.ErrorTracker()
    monkeypatch.setattr(t._http, "post", fake_post)
    t._send_telegram("[yt-shorts-proxy] 5 errors", "dQw4w9WgXcW")
    assert len(sent) == 1
    assert "fake-token" in sent[0][0]


# ─── HTTP routing ────────────────────────────────────────────────────────────────

@pytest.fixture
def server(tmp_db, monkeypatch):
    monkeypatch.setattr(detect, "REQUEST_DELAY", 0.0)

    def fake_detect_short(video_id):
        return video_id == "SHORT_ID"

    def fake_resolve_channel(handle):
        mapping = {"mkbhd": "UCBcRF18a7Qf58cCRy5xuWwQ"}
        return mapping.get(handle.lstrip("@"))

    monkeypatch.setattr(app, "detect_short", fake_detect_short)
    monkeypatch.setattr(app, "resolve_channel", fake_resolve_channel)

    srv = app.make_server(port=0)
    port = srv.server_address[1]
    thread = threading.Thread(target=srv.serve_forever)
    thread.daemon = True
    thread.start()
    yield port
    srv.shutdown()


def get_json(port, path):
    conn = http.client.HTTPConnection("127.0.0.1", port)
    conn.request("GET", path)
    resp = conn.getresponse()
    return resp.status, json.loads(resp.read())


def test_health(server):
    status, body = get_json(server, "/health")
    assert status == 200
    assert body["status"] == "ok"


def test_videos_short(server):
    status, body = get_json(server, "/videos?part=short&id=SHORT_ID")
    assert status == 200
    assert body["items"][0]["short"]["available"] is True
    assert body["items"][0]["contentDetails"]["duration"] == 0


def test_videos_not_short(server):
    status, body = get_json(server, "/videos?part=short&id=NORMAL_ID")
    assert status == 200
    assert body["items"][0]["short"]["available"] is False
    assert body["items"][0]["contentDetails"]["duration"] == 999999


def test_videos_missing_id(server):
    status, body = get_json(server, "/videos?part=short")
    assert status == 400


def test_channels_found(server):
    status, body = get_json(server, "/channels?handle=@mkbhd")
    assert status == 200
    assert body["items"][0]["id"] == "UCBcRF18a7Qf58cCRy5xuWwQ"


def test_channels_not_found(server):
    status, body = get_json(server, "/channels?handle=@nobody")
    assert status == 404


def test_channels_missing_handle(server):
    status, body = get_json(server, "/channels")
    assert status == 400


def test_unknown_path(server):
    status, body = get_json(server, "/unknown")
    assert status == 404
