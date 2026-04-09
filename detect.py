import os
import re
import threading
import time

import httpx

import cache

REQUEST_DELAY = float(os.environ.get("REQUEST_DELAY", "1.0"))

_DEFAULT_UA = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)
_HEADERS = {
    "User-Agent": os.environ.get("USER_AGENT", _DEFAULT_UA),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Accept-Encoding": "gzip, deflate, br",
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "none",
    "Sec-Fetch-User": "?1",
    "DNT": "1",
}

_client = httpx.Client(headers=_HEADERS, follow_redirects=True, timeout=10)

_yt_lock = threading.Lock()
_last_request_time: float = 0.0

_CHANNEL_ID_RE = re.compile(r'"channelId":"(UC[a-zA-Z0-9_-]{22})"')
_CHANNEL_URL_RE = re.compile(r"/channel/(UC[a-zA-Z0-9_-]{22})")


def _yt_get(url: str) -> httpx.Response:
    """Serialized YouTube GET with rate limiting."""
    global _last_request_time
    with _yt_lock:
        now = time.time()
        wait = REQUEST_DELAY - (now - _last_request_time)
        if wait > 0:
            time.sleep(wait)
        response = _client.get(url)
        _last_request_time = time.time()
        return response


def detect_short(video_id: str) -> bool:
    cached = cache.get_cached_video(video_id)
    if cached is not None:
        return cached

    resp = _yt_get(
        f"https://www.youtube.com/oembed"
        f"?url=https://www.youtube.com/shorts/{video_id}&format=json"
    )
    if resp.status_code != 200:
        return False  # don't cache: age-restricted, unlisted, 404 — retry next time
    data = resp.json()
    w, h = data.get("width", 0), data.get("height", 0)
    if not w or not h:
        raise ValueError(f"oEmbed returned no dimensions for video {video_id}")
    result = h > w
    cache.cache_video(video_id, result)
    return result


def resolve_channel(handle: str) -> str | None:
    handle = handle.lstrip("@")

    cached = cache.get_cached_channel(handle)
    if cached is not None:
        return cached

    try:
        resp = _yt_get(f"https://www.youtube.com/@{handle}")
        html = resp.text
        match = _CHANNEL_ID_RE.search(html) or _CHANNEL_URL_RE.search(html)
        if not match:
            return None
        channel_id = match.group(1)
        cache.cache_channel(handle, channel_id)
        return channel_id
    except Exception:
        return None
