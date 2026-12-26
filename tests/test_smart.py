from contextlib import closing
import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("smart", Path(__file__).resolve().parents[1] / "openclaw_assistant/oc_smart.py")
smart = importlib.util.module_from_spec(spec)
spec.loader.exec_module(smart)


class SmartTests(unittest.TestCase):
    def test_routes(self):
        for message in ("股票分析", "Python 除錯", "ESP32", "審閱文件", "HA 自動化"):
            self.assertEqual(smart.route(message, "auto"), [smart.ASTRA, smart.BACKUP])
        self.assertEqual(smart.route("打開客廳燈", "auto"), [smart.FLASH])
        self.assertEqual(smart.route("Python", "daily"), [smart.FLASH])

    def test_duplicate_and_private(self):
        with tempfile.TemporaryDirectory() as root:
            db = Path(root) / "stats.db"
            with closing(smart.connect(db)) as con:
                self.assertTrue(smart.reserve(con, "報表-1"))
                self.assertFalse(smart.reserve(con, "報表-1"))
                smart.record(con, {"provider":"openai", "model":"gpt-6.3-astra", "usage":{"total":12}})
                self.assertEqual(con.execute("select sum(tokens) from stats").fetchone()[0], 12)
            self.assertNotIn("報表-1".encode(), db.read_bytes())

    def test_no_prompt_in_argv(self):
        with patch.object(smart.subprocess, "run") as run:
            run.return_value.stdout = '{"status":"ok","text":"ok"}'
            run.return_value.returncode = 0
            smart.execute("PRIVATE", [smart.ASTRA, smart.BACKUP])
            self.assertNotIn("PRIVATE", run.call_args.args[0])
            self.assertEqual(run.call_args.kwargs["input"], "PRIVATE")
            self.assertIn("--fallback", run.call_args.args[0])

    def test_probe_exact(self):
        self.assertFalse(smart.confirmed({"status":"ok","model":"gpt-6.3-astra-test","provider":"openai"}))
        self.assertFalse(smart.confirmed({"status":"error","model":"gpt-6.3-astra","provider":"openai"}))
        self.assertTrue(smart.confirmed({"status":"ok","model":"gpt-6.3-astra","provider":"openai"}))
