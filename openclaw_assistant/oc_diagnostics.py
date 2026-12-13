#!/usr/bin/env python3
"""Read-only health observations for the add-on's Home Assistant Ingress page."""

import json
import os
import re
import sqlite3
import sys
import time
from contextlib import closing, suppress
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, ProxyHandler, build_opener

from oc_disk import publish_status


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


local_http = build_opener(ProxyHandler({}), NoRedirect())
telegram_http = build_opener(NoRedirect())


def read_json(opener, url, timeout):
    try:
        response = opener.open(url, timeout=timeout)
    except HTTPError as error:
        response = error
    with response:
        try:
            value = json.loads(response.read(65536))
        except (UnicodeError, ValueError):
            value = None
        return response.code, value if isinstance(value, dict) else {}


def status(state, reason=None, last_success_at=None):
    return {"state": state, "reason": reason, "last_success_at": last_success_at}


def with_history(sample, previous, now):
    sample["last_success_at"] = now if sample["state"] == "ok" else previous.get("last_success_at")
    return sample


def gateway_status(request, port, starting):
    waiting = "starting" if starting else "error"
    try:
        code, reply = request(f"http://127.0.0.1:{port}/readyz", 4)
    except (URLError, OSError) as error:
        if isinstance(getattr(error, "reason", error), TimeoutError):
            return status(waiting, "Gateway 就緒探測逾時。")
        return status(waiting, "無法連線至本機 Gateway。")
    failing = reply.get("failing", [])
    if code == 200 and reply.get("ready") is True and failing == []:
        return status("ok")
    if code in (200, 503) and reply.get("ready") is False:
        if isinstance(failing, list) and "agent-database-inspection-pending" in failing:
            return status(waiting, "Gateway 正在等候代理程式資料庫檢查。")
        return status(waiting, "Gateway 尚未完成就緒檢查。")
    if code != 200:
        return status(waiting, f"Gateway 就緒探測回傳 HTTP {code}。")
    return status("unknown", "Gateway 未回傳可辨識的就緒狀態。")


CRON_ERRORS = {
    "timeout": "最近一次失敗的排程執行逾時。",
    "rate-limit": "最近一次失敗的排程遇到速率限制。",
    "auth": "最近一次失敗的排程遇到驗證錯誤。",
}


def cron_status(state_dir, config, gateway_ready):
    store = str(Path(config.get("store") or state_dir / "cron" / "jobs.json").expanduser().resolve())
    database = state_dir / "state" / "openclaw.sqlite"
    last_success = None
    jobs = []
    if database.is_file():
        try:
            with closing(sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True, timeout=1)) as conn:
                conn.execute("BEGIN")
                jobs = [json.loads(row[0]) for row in conn.execute(
                    "SELECT state_json FROM cron_jobs WHERE store_key=? AND enabled=1", (store,)
                )]
                previous = conn.execute("""
                    SELECT COALESCE(finished_at_ms, started_at_ms)
                    FROM cron_run_receipts
                    WHERE store_key=? AND status='ok'
                    ORDER BY cursor_id DESC LIMIT 1
                """, (store,)).fetchone()
                last_success = previous[0] if previous else None
        except (OSError, ValueError, sqlite3.Error):
            return status("unknown", "暫時無法讀取排程執行紀錄。")

    if config.get("enabled") is False:
        return status("disabled", "OpenClaw 排程已停用。", last_success)
    if not gateway_ready:
        return status("waiting", "等待 Gateway 就緒後執行排程。", last_success)
    if not database.is_file():
        return status("waiting", "尚未建立排程執行紀錄。")
    if not jobs:
        return status("disabled", "目前沒有啟用的排程。", last_success)

    failures = [job for job in jobs if job.get("lastRunStatus") in ("error", "interrupted")
                or job.get("lastDeliveryStatus") == "failed"]
    if failures:
        latest = max(failures, key=lambda job: job.get("lastRunAtMs") or 0)
        if latest.get("lastRunStatus") == "interrupted":
            reason = "最近一次失敗的排程執行中斷。"
        elif latest.get("lastRunStatus") == "error":
            reason = CRON_ERRORS.get(latest.get("lastErrorReason"), "最近一次排程執行失敗，請查看 OpenClaw 排程紀錄。")
        else:
            reason = "最近一次失敗的排程通知未能送出。"
        return status("warning", f"{len(failures)} 筆啟用的排程有失敗。{reason}", last_success)
    if last_success:
        return status("ok", last_success_at=last_success)
    return status("waiting", "尚未有排程執行成功。")


TOKEN_PATTERN = re.compile(r"[0-9]+:[A-Za-z0-9_-]+")


def telegram_token(settings, env_token):
    token = settings.get("botToken")
    if settings.get("tokenFile"):
        try:
            path = Path(settings["tokenFile"]).expanduser()
            if not path.is_file():
                return None
            with path.open(encoding="utf-8") as stream:
                token = stream.read(1025).strip()
        except (OSError, ValueError):
            return None
    elif isinstance(token, dict):
        variable = token.get("id")
        token = os.environ.get(variable) if token.get("source") == "env" and isinstance(variable, str) else None
    elif isinstance(token, str) and re.fullmatch(r"\$\{[A-Za-z_][A-Za-z0-9_]*\}", token):
        token = os.environ.get(token[2:-1])
    elif not token:
        token = env_token
    return token if isinstance(token, str) and TOKEN_PATTERN.fullmatch(token) else None


def telegram_status(config, request):
    settings = config.get("channels", {}).get("telegram") or {}
    plugins = config.get("plugins", {})
    if (settings.get("enabled") is False or plugins.get("enabled") is False
            or plugins.get("entries", {}).get("telegram", {}).get("enabled") is False):
        return status("disabled", "Telegram 頻道已停用。")
    accounts = settings.get("accounts") or {"default": {}}
    enabled = [(name, account) for name, account in accounts.items() if account.get("enabled") is not False]
    if not enabled:
        return status("disabled", "目前沒有啟用的 Telegram 帳號。")

    deadline = time.monotonic() + 8
    failures = []
    successes = 0
    checked = {}
    for name, account in enabled:
        merged = {**settings, **account}
        if "botToken" in account and "tokenFile" not in account:
            merged.pop("tokenFile", None)
        token = telegram_token(merged, os.environ.get("TELEGRAM_BOT_TOKEN") if name == "default" else None)
        if not token:
            failures.append("無法取得有效的 Bot 權杖。")
            continue
        if token not in checked:
            remaining = deadline - time.monotonic()
            error = "Telegram Bot API 查詢逾時。"
            if remaining > 0:
                try:
                    code, reply = request(f"https://api.telegram.org/bot{token}/getMe", min(4, remaining))
                    if code == 200 and reply.get("ok") is True:
                        error = None
                    elif code == 200:
                        error = "Telegram Bot API 回傳無法辨識的驗證結果。"
                    elif code in (401, 404):
                        error = "Telegram Bot API 拒絕權杖。"
                    elif code == 429:
                        error = "Telegram Bot API 暫時限制查詢頻率。"
                    else:
                        error = f"Telegram Bot API 檢查失敗（HTTP {code}）。"
                except (URLError, OSError) as exc:
                    if not isinstance(getattr(exc, "reason", exc), TimeoutError):
                        error = "無法連線至 Telegram Bot API。"
            checked[token] = error
        if checked[token]:
            failures.append(checked[token])
        else:
            successes += 1

    if successes == len(enabled):
        return status("ok")
    if not settings and not os.environ.get("TELEGRAM_BOT_TOKEN"):
        return status("waiting", "尚未設定 Telegram Bot。")
    if successes:
        return status("warning", f"{len(failures)} 個帳號檢查失敗。{failures[0]}")
    return status("error", failures[0])


def monitor(config_path, state_dir, mode, port, output):
    started = time.monotonic()
    telegram_due = started
    gateway = {}
    telegram = status("waiting", "等待首次 Telegram 檢查。")

    while True:
        tick = time.monotonic()
        if mode != "local":
            gateway = cron = telegram = status("unknown", "遠端模式無法查詢本機服務紀錄。")
        else:
            gateway = with_history(gateway_status(
                lambda url, timeout: read_json(local_http, url, timeout), port,
                not gateway.get("last_success_at") and tick - started < 300,
            ), gateway, time.time_ns() // 1_000_000)
            try:
                config = json.loads(config_path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                cron = status("unknown", "無法讀取 OpenClaw 設定。")
                telegram = status("unknown", "無法讀取 OpenClaw 設定。", telegram["last_success_at"])
                telegram_due = tick
            else:
                cron = cron_status(state_dir, config.get("cron") or {}, gateway["state"] == "ok")
                if tick >= telegram_due:
                    current = telegram_status(config, lambda url, timeout: read_json(telegram_http, url, timeout))
                    telegram = with_history(current, telegram, time.time_ns() // 1_000_000)
                    telegram_due = tick + 120

        with suppress(OSError):
            publish_status(output, {"sampled_at": time.time_ns() // 1_000_000,
                                    "gateway": gateway, "cron": cron, "telegram": telegram})
        time.sleep(max(0, 15 - (time.monotonic() - tick)))


if __name__ == "__main__":
    config = Path(os.environ["OPENCLAW_CONFIG_PATH"])
    state = Path(os.environ.get("OPENCLAW_STATE_DIR") or config.parent)
    mode, port, output = sys.argv[1:]
    monitor(config, state, mode, int(port), output)
