import importlib.util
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
