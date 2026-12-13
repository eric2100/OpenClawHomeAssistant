import json
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from urllib.error import HTTPError, URLError


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "openclaw_assistant"))
import oc_diagnostics as diagnostics


class GatewayDiagnostics(unittest.TestCase):
    def test_liveness_does_not_count_as_readiness(self):
        sample = diagnostics.gateway_status(
            lambda *_: (200, {"ok": True}), 18790, starting=False
        )
        self.assertEqual(sample["state"], "unknown")

    def test_warmup_and_readiness_failure_are_distinct(self):
        reply = lambda *_: (503, {"ready": False, "failing": ["agent-database-inspection-pending"]})
        self.assertEqual(diagnostics.gateway_status(reply, 18790, True)["state"], "starting")
        status = diagnostics.gateway_status(reply, 18790, False)
        self.assertEqual(status["state"], "error")
        self.assertIn("資料庫", status["reason"])

    def test_failed_observation_preserves_last_success(self):
        result = diagnostics.with_history(
            {"state": "error", "reason": "離線"}, {"last_success_at": 1000}, 2000
        )
        self.assertEqual(result["last_success_at"], 1000)


class CronDiagnostics(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        (self.root / "state").mkdir()
        self.db = self.root / "state" / "openclaw.sqlite"
        self.store = str(self.root / "cron" / "jobs.json")
        with closing(sqlite3.connect(self.db)) as connection, connection:
            connection.executescript("""
                CREATE TABLE cron_jobs (store_key, job_id, enabled, state_json);
                CREATE TABLE cron_run_receipts (
                    store_key, job_id, cursor_id, status, started_at_ms, finished_at_ms
                );
            """)
            connection.executemany(
                "INSERT INTO cron_jobs VALUES (?, ?, ?, ?)",
                [
                    (self.store, "one", 1, '{"lastRunStatus":"ok"}'),
                    (self.store, "two", 1, json.dumps({
                        "lastRunStatus": "error", "lastRunAtMs": 2000,
                        "lastErrorReason": "timeout", "lastError": "private fixture secret",
                    })),
                    (self.store, "disabled", 0, '{"lastRunStatus":"error","lastRunAtMs":3000}'),
                    ("different store", "other", 1, '{"lastRunStatus":"error","lastRunAtMs":4000}'),
                ],
            )
            connection.executemany(
                "INSERT INTO cron_run_receipts VALUES (?, ?, ?, ?, ?, ?)",
                [(self.store, "one", 1, "ok", 1000, 1100), ("different store", "other", 2, "ok", 5000, 5100)],
            )

    def test_other_success_does_not_hide_a_failing_enabled_job(self):
        sample = diagnostics.cron_status(self.root, {}, gateway_ready=True)
        self.assertEqual(sample["state"], "warning")
        self.assertEqual(sample["last_success_at"], 1100)
        self.assertIn("逾時", sample["reason"])
        self.assertNotIn("private fixture secret", json.dumps(sample))

    def test_read_only_missing_and_stopped_scheduler(self):
        self.assertEqual(diagnostics.cron_status(self.root, {}, False)["state"], "waiting")
        self.assertEqual(diagnostics.cron_status(self.root, {"enabled": False}, True)["state"], "disabled")
        self.db.unlink()
        sample = diagnostics.cron_status(self.root, {}, True)
        self.assertEqual(sample["state"], "waiting")
        self.assertFalse(self.db.exists())


class TelegramDiagnostics(unittest.TestCase):
    def test_bot_api_failure_does_not_leak_token_or_description(self):
        token = "123456:" + "private_fixture_token"
        config = {"channels": {"telegram": {"botToken": token}}}

        def request(url, timeout):
            self.assertTrue(url.endswith("/getMe"))
            return 401, {"ok": False, "description": token}

        sample = diagnostics.telegram_status(config, request)
        self.assertEqual(sample["state"], "error")
        self.assertIn("權杖", sample["reason"])
        self.assertNotIn(token, json.dumps(sample))

    def test_disabled_and_partial_failure(self):
        config = {"channels": {"telegram": {
            "accounts": {
                "one": {"botToken": "123456:token_one"},
                "two": {"botToken": "123456:token_two"},
                "off": {"enabled": False},
            },
        }}}

        def request(url, timeout):
            if "token_two" in url:
                raise URLError(TimeoutError())
            return 200, {"ok": True, "result": {"is_bot": True, "id": 1}}

        self.assertEqual(diagnostics.telegram_status(config, request)["state"], "warning")
        config["channels"]["telegram"]["enabled"] = False
        self.assertEqual(diagnostics.telegram_status(config, request)["state"], "disabled")


if __name__ == "__main__":
    unittest.main()
