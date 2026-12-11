"""Notify a configured Telegram chat using credentials from GitHub Secrets."""

import json
import os
import re
import sys
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


def send_update(token, chat, message, opener=urlopen):
    if not token and not chat:
        return False
    if not re.fullmatch(r"[0-9]+:[A-Za-z0-9_-]+", token) or not re.fullmatch(r"-?[0-9]+|@[A-Za-z0-9_]+", chat):
        raise ValueError("Configure both TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID with valid values")
    request = Request(
        f"https://api.telegram.org/bot{token}/sendMessage",
        json.dumps({"chat_id": chat, "text": message}, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with opener(request, timeout=20) as response:
            result = json.load(response)
    except HTTPError as error:
        raise RuntimeError(f"Telegram rejected request (HTTP {error.code})") from None
    except (OSError, URLError, ValueError):
        raise RuntimeError("Telegram request failed or returned an invalid response") from None
    if not isinstance(result, dict) or result.get("ok") is not True:
        raise RuntimeError("Telegram did not accept the notification")
    return True


def main():
    try:
        sent = send_update(os.getenv("TELEGRAM_BOT_TOKEN", ""), os.getenv("TELEGRAM_CHAT_ID", ""), sys.argv[1])
    except (RuntimeError, ValueError) as error:
        print(f"::warning::{error}", file=sys.stderr)
        return 1
    if not sent:
        print("Telegram notification skipped: GitHub Secrets are unset.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
