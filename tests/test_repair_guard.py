import importlib.util
import errno
import io
from contextlib import redirect_stderr
import tempfile
from unittest.mock import patch
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location("guard", Path(__file__).resolve().parents[1] / "openclaw_assistant/oc_repair.py")
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)


class RepairTests(unittest.TestCase):
    def test_restore_broken_only(self):
        with tempfile.TemporaryDirectory() as root:
            config = Path(root) / "openclaw.json"
            for damaged in (b"{", b"", None, b'{"new":1}'):
                config.write_bytes(b'{"good":true}')

                def repair():
                    if damaged is None:
                        config.unlink()
                    else:
                        config.write_bytes(damaged)
                    return 1

                with patch.object(guard.subprocess, "run") as run:
                    run.return_value.returncode = 1
                    self.assertEqual(guard.protect(config, repair), 1)
                self.assertEqual(config.read_bytes(), damaged if damaged == b'{"new":1}' else b'{"good":true}')

    def test_invalid_original_is_never_restored(self):
        with tempfile.TemporaryDirectory() as root:
            config = Path(root) / "openclaw.json"
            config.write_bytes(b"{")
            self.assertEqual(guard.protect(config, lambda: config.write_bytes(b"{}")), 2)
            self.assertEqual(config.read_bytes(), b"{}")


    def test_failed_restore_preserves_original(self):
        original = b'{"auth":{"token":"fixture-secret"}}'
        for damaged, target, operation in ((None, guard.os, "link"), (b"", Path, "replace")):
            with self.subTest(operation=operation), tempfile.TemporaryDirectory() as root:
                config = Path(root) / "openclaw.json"
                config.write_bytes(original)

                def repair():
                    if damaged is None:
                        config.unlink()
                    else:
                        config.write_bytes(damaged)
                    return 1

                stderr = io.StringIO()
                with patch.object(target, operation, side_effect=OSError(errno.ENOSPC, "disk full")), \
                     redirect_stderr(stderr), self.assertRaises(OSError):
                    guard.protect(config, repair)
                backup, = Path(root).glob(".repair-*/original")
                self.assertEqual(backup.read_bytes(), original)
                self.assertEqual(backup.stat().st_mode & 0o777, 0o600)
                self.assertIn(str(backup), stderr.getvalue())
                self.assertNotIn("fixture-secret", stderr.getvalue())

    def test_interrupted_repair_preserves_original(self):
        with tempfile.TemporaryDirectory() as root:
            config = Path(root) / "openclaw.json"
            config.write_bytes(b'{"good":true}')

            def repair():
                config.unlink()
                raise OSError(errno.EIO, "interrupted")

            with redirect_stderr(io.StringIO()), self.assertRaises(OSError):
                guard.protect(config, repair)
            backup, = Path(root).glob(".repair-*/original")
            self.assertEqual(backup.read_bytes(), b'{"good":true}')

    def test_failed_staging_does_not_run_repair(self):
        with tempfile.TemporaryDirectory() as root:
            config = Path(root) / "openclaw.json"
            config.write_bytes(b'{"good":true}')
            with patch.object(guard.os, "fsync", side_effect=OSError(errno.ENOSPC, "disk full")), \
                 self.assertRaises(OSError):
                guard.protect(config, lambda: self.fail("repair was called"))
            self.assertEqual(config.read_bytes(), b'{"good":true}')
            self.assertEqual(list(Path(root).glob(".repair-*")), [])

    def test_unavailable_validator_preserves_original(self):
        self.assert_unavailable_validator_preserves_original(OSError(errno.ENOENT, "validator unavailable"))

    def test_timed_out_validator_preserves_original(self):
        self.assert_unavailable_validator_preserves_original(
            guard.subprocess.TimeoutExpired(["openclaw", "config", "validate"], 45))

    def assert_unavailable_validator_preserves_original(self, failure):
        original = b'{"auth":{"token":"fixture-secret"}}'
        damaged = b'{not valid json'
        with tempfile.TemporaryDirectory() as root:
            config = Path(root) / "openclaw.json"
            config.write_bytes(original)

            def repair():
                config.write_bytes(damaged)
                return 1

            stderr = io.StringIO()
            with patch.object(guard.subprocess, "run", side_effect=failure), redirect_stderr(stderr):
                self.assertEqual(guard.protect(config, repair), 1)
            self.assertEqual(config.read_bytes(), damaged)
            backup, = Path(root).glob(".repair-*/original")
            self.assertEqual(backup.read_bytes(), original)
            self.assertEqual(backup.stat().st_mode & 0o777, 0o600)
            self.assertIn(str(backup), stderr.getvalue())
            self.assertNotIn("fixture-secret", stderr.getvalue())

    def test_valid_json5_does_not_leave_backup(self):
        with tempfile.TemporaryDirectory() as root:
            config = Path(root) / "openclaw.json"
            config.write_bytes(b'{"good":true}')
            edited = b'{good: true,}'

            def repair():
                config.write_bytes(edited)
                return 1

            with patch.object(guard.subprocess, "run") as run:
                run.return_value.returncode = 0
                self.assertEqual(guard.protect(config, repair), 1)
            self.assertEqual(config.read_bytes(), edited)
            self.assertEqual(list(Path(root).glob(".repair-*")), [])
