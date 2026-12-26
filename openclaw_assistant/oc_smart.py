#!/usr/bin/env python3
"""Opt-in, one-turn routing for the add-on terminal and local jobs."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import time
from contextlib import closing

ASTRA = "openai/gpt-6.3-astra"
BACKUP = "openai/gpt-6.2-astra"
FLASH = "deepseek/deepseek-v4-flash"
COMPLEX = re.compile(r"股票|台股|盤後|財報|分析|程式|除錯|編譯|文件|合約|自動化|python|esp32|yaml|debug|refactor|home assistant|\bha\b", re.I)


def route(message, mode):
    if mode == "expert" or (mode == "auto" and COMPLEX.search(message)):
        return [ASTRA, BACKUP]
    return [FLASH]


def connect(path):
    db = sqlite3.connect(path, timeout=10)
    db.execute("CREATE TABLE IF NOT EXISTS jobs (digest TEXT PRIMARY KEY, created INTEGER)")
    db.execute("CREATE TABLE IF NOT EXISTS stats (day TEXT, model TEXT, calls INTEGER, tokens INTEGER, PRIMARY KEY(day,model))")
    return db


def reserve(db, key):
    now = int(time.time())
    with db:
        db.execute("DELETE FROM jobs WHERE created < ?", (now - 30 * 86400,))
        digest = hashlib.sha256(key.encode()).hexdigest()
        return db.execute("INSERT OR IGNORE INTO jobs VALUES (?, ?)", (digest, now)).rowcount == 1


def record(db, result):
    model = str(result.get("provider")) + "/" + str(result.get("model"))
    if model not in (ASTRA, BACKUP, FLASH, "deepseek/deepseek-v4.1-flash"):
        model = "other"
    usage = result.get("usage") or {}
    tokens = usage.get("total")
    if not isinstance(tokens, int) or tokens < 0:
        tokens = 0
    with db:
        db.execute("DELETE FROM stats WHERE day < date('now','-90 days')")
        db.execute("""INSERT INTO stats VALUES(date('now'), ?, 1, ?)
            ON CONFLICT(day,model) DO UPDATE SET calls=calls+1,tokens=tokens+excluded.tokens""",
                   (model, tokens))


def confirmed(result):
    return (result.get("status") == "ok" and result.get("provider") == "openai"
            and result.get("model") == ASTRA.split("/")[1])


def completed_with_cleanup_error(result):
    error = result.get("error")
    return (result.get("status") == "error" and isinstance(error, dict)
            and error.get("kind") == "cleanup")


def execute(message, models, probe=False):
    args = ["openclaw", "agent", "exec", "--message-file", "-", "--json", "--model", models[0]]
    for model in models[1:]:
        args.extend(["--fallback", model])
    if probe:
        # Use the same configured provider, credentials and harness as run.
        args.extend(["--config-override", '{"tools":{"deny":["*"]}}'])
    proc = subprocess.run(args, input=message, capture_output=True, encoding="utf-8", timeout=600)
    try:
        result = json.loads(proc.stdout)
    except ValueError:
        if proc.returncode:
            return {"status": "error"}
        raise
    if not isinstance(result, dict):
        raise ValueError()
    if proc.returncode and not (proc.returncode == 1 and completed_with_cleanup_error(result)):
        return {"status": "error"}
    return result


def main():
    parser = argparse.ArgumentParser(description="流浪翰｜模型分流、權限測試與用量統計")
    parser.add_argument("action", choices=["plan", "run", "probe", "stats"],
                        help="plan 預覽、run 執行、probe 實測 Astra（可能計費）、stats 本機統計")
    parser.add_argument("--mode", choices=["auto", "daily", "expert"], default="auto")
    parser.add_argument("--job-key", help="同一排程時段共用唯一識別碼，30 天內只執行一次")
    args = parser.parse_args()
    os.umask(0o077)
    probe = args.action == "probe"
    if args.action in ("plan", "run"):
        message = sys.stdin.read()
        if not message.strip():
            parser.error("請由標準輸入提供工作內容")
        models = route(message, args.mode)
        if args.action == "plan":
            print(" → ".join(models))
            return 0
    if probe:
        message, models = "Reply only OK.", [ASTRA]
    root = Path("/config/.oc-smart")
    root.mkdir(mode=0o700, exist_ok=True)
    with closing(connect(root / "stats.db")) as db:
        if args.action == "stats":
            print("日期 UTC｜模型｜次數｜已回報 Token")
            for row in db.execute("SELECT * FROM stats ORDER BY day DESC, model"):
                print(*row, sep="｜")
            return 0
        if args.job_key is not None:
            if args.action != "run" or not args.job_key.strip():
                parser.error("排程鍵只適用於 run，且不得空白")
            if not reserve(db, args.job_key):
                print("已登記相同排程，略過。", file=sys.stderr)
                return 0
        result = execute(message, models, probe)
        cleanup_failed = completed_with_cleanup_error(result)
        if cleanup_failed:
            # The answer already exists, and tools may already have acted.
            # Do not print raw provider/cleanup diagnostics: they can contain secrets.
            print("工作已完成，但暫存狀態清理失敗；請確認結果及狀態，不要直接重試。", file=sys.stderr)
        if probe:
            if cleanup_failed:
                if result.get("provider") == "openai" and result.get("model") == ASTRA.split("/")[1]:
                    print("Astra 已回覆，但暫存狀態清理失敗。")
                else:
                    print("無法確認 Astra，請檢查登入、配額和網路。")
                return 1
            print("Astra 實測成功" if confirmed(result) else "無法確認 Astra，請檢查登入、配額和網路。")
            return 0 if confirmed(result) else 1
        if result.get("status") != "ok" and not cleanup_failed:
            print("執行失敗，請檢查 openclaw models status。", file=sys.stderr)
            return 1
        print(result.get("final") or "")
        try:
            record(db, result)
        except (sqlite3.Error, ValueError, AttributeError, OverflowError):
            print("工作完成，用量未寫入。", file=sys.stderr)
    return 1 if cleanup_failed else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, sqlite3.Error, subprocess.TimeoutExpired):
        sys.exit("執行中斷，請確認工作結果後再決定是否重試。")
