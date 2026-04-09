import os
import sys
import time

import httpx

_SERVICE_NAME = os.environ.get("SERVICE_NAME", "yt-shorts-proxy")
_NTFY_URL = os.environ.get("NTFY_URL", "")
_NTFY_TOKEN = os.environ.get("NTFY_TOKEN", "")
_NTFY_PRIORITY = os.environ.get("NTFY_PRIORITY", "high")
_TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
_TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "")

_ERROR_THRESHOLD = int(os.environ.get("ERROR_THRESHOLD", "5"))
_ERROR_WINDOW = int(os.environ.get("ERROR_WINDOW", "300"))
_ERROR_COOLDOWN = int(os.environ.get("ERROR_COOLDOWN", "3600"))


class ErrorTracker:
    def __init__(self) -> None:
        self.threshold = _ERROR_THRESHOLD
        self.window = _ERROR_WINDOW
        self.cooldown = _ERROR_COOLDOWN
        self._errors: list[float] = []
        self._last_notified: float = 0.0
        self._http = httpx.Client(timeout=5)

    def record_failure(self, video_id: str, error: str) -> None:
        now = time.time()
        self._errors.append(now)
        self._errors = [t for t in self._errors if now - t <= self.window]

        print(
            f"[{_SERVICE_NAME}] detection error: {error} (video={video_id})",
            file=sys.stderr,
        )

        if len(self._errors) >= self.threshold:
            if now - self._last_notified >= self.cooldown:
                self._last_notified = now
                msg = (
                    f"[{_SERVICE_NAME}] {len(self._errors)} detection errors "
                    f"in {self.window}s\nLast error: {error} on video {video_id}"
                )
                self._errors = []
                self._send(msg, video_id)

    def _send(self, message: str, video_id: str) -> None:
        video_url = f"https://www.youtube.com/watch?v={video_id}"
        full_message = f"{message}\n{video_url}"
        if _NTFY_URL:
            self._send_ntfy(full_message, video_id)
        if _TELEGRAM_BOT_TOKEN and _TELEGRAM_CHAT_ID:
            self._send_telegram(full_message, video_id)

    def _send_ntfy(self, message: str, video_id: str) -> None:
        ntfy_url = os.environ.get("NTFY_URL", _NTFY_URL)
        ntfy_token = os.environ.get("NTFY_TOKEN", _NTFY_TOKEN)
        ntfy_priority = os.environ.get("NTFY_PRIORITY", _NTFY_PRIORITY)
        headers: dict[str, str] = {"Priority": ntfy_priority, "Title": _SERVICE_NAME}
        if ntfy_token:
            headers["Authorization"] = f"Bearer {ntfy_token}"
        try:
            resp = self._http.post(
                ntfy_url,
                content=message.encode(),
                headers=headers,
            )
            resp.raise_for_status()
        except Exception as e:
            print(f"[{_SERVICE_NAME}] ntfy send failed: {e}", file=sys.stderr)

    def _send_telegram(self, message: str, video_id: str) -> None:
        token = os.environ.get("TELEGRAM_BOT_TOKEN", _TELEGRAM_BOT_TOKEN)
        chat_id = os.environ.get("TELEGRAM_CHAT_ID", _TELEGRAM_CHAT_ID)
        url = f"https://api.telegram.org/bot{token}/sendMessage"
        try:
            resp = self._http.post(
                url,
                json={"chat_id": chat_id, "text": message},
            )
            resp.raise_for_status()
        except Exception as e:
            print(f"[{_SERVICE_NAME}] telegram send failed: {e}", file=sys.stderr)
