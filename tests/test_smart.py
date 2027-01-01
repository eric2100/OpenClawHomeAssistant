from contextlib import closing, redirect_stderr, redirect_stdout
import importlib.util
import io
import json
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


    def test_probe_preserves_configuration_and_denies_tools(self):
        with patch.object(smart.subprocess, "run") as run:
            run.return_value.stdout = '{"status":"ok","final":"OK"}'
            run.return_value.returncode = 0
            smart.execute("Reply only OK.", [smart.ASTRA], probe=True)
            args = run.call_args.args[0]
            self.assertNotIn("--isolated", args)
            self.assertNotIn("--auth-env-only", args)
            self.assertNotIn("--config", args)
            override = json.loads(args[args.index("--config-override") + 1])
            self.assertEqual(override["tools"]["deny"], ["*"])
            self.assertNotIn("--fallback", args)

    def test_cleanup_result_is_printed_and_never_repeated(self):
        result = {"status": "error", "ok": False, "final": "done",
                  "error": {"kind": "cleanup", "message": "fixture-secret"},
                  "provider": "openai", "model": "gpt-6.3-astra",
                  "usage": {"total": 12}}
        with tempfile.TemporaryDirectory() as root:
            db_root = Path(root)
            stdout, stderr = io.StringIO(), io.StringIO()
            with patch.object(smart, "Path", return_value=db_root), \
                 patch.object(smart.sys, "argv", ["oc-smart", "run", "--job-key", "unique"]), \
                 patch.object(smart.sys, "stdin", io.StringIO("Python")), \
                 patch.object(smart.subprocess, "run") as run, \
                 redirect_stdout(stdout), redirect_stderr(stderr):
                run.return_value.stdout = json.dumps(result)
                run.return_value.returncode = 1
                self.assertEqual(smart.main(), 1)
                self.assertEqual(stdout.getvalue().strip(), "done")
                self.assertIn("清理失敗", stderr.getvalue())
                self.assertIn("重試", stderr.getvalue())
                self.assertNotIn("fixture-secret", stderr.getvalue())
                with closing(smart.connect(db_root / "stats.db")) as db:
                    self.assertEqual(db.execute("select sum(tokens) from stats").fetchone()[0], 12)
                smart.sys.stdin = io.StringIO("Python")
                self.assertEqual(smart.main(), 0)
                run.assert_called_once()

    def test_nonzero_inference_failure_is_not_completed(self):
        with patch.object(smart.subprocess, "run") as run:
            run.return_value.returncode = 1
            for output in ("not JSON", '{"status":"error","final":"partial","error":{"kind":"incomplete_turn"}}'):
                run.return_value.stdout = output
                result = smart.execute("test", [smart.ASTRA])
                self.assertEqual(result["status"], "error")
                self.assertFalse(smart.completed_with_cleanup_error(result))
