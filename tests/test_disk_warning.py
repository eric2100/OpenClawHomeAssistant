import json
import os
import stat
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from openclaw_assistant import oc_disk
from openclaw_assistant.oc_disk import GIB, monitor, warning


def filesystem(total, free, *, reserve=0, block_size=1):
    return SimpleNamespace(f_blocks=total, f_bfree=free + reserve,
                           f_bavail=free, f_frsize=block_size)


class DiskWarningTests(unittest.TestCase):
    def test_available_space_excludes_reserved_blocks(self):
        self.assertIn("低於", warning("/config", filesystem(10 * GIB, GIB - 1, reserve=2 * GIB)))

    def test_high_percentage_warns_even_with_several_gib_free(self):
        self.assertIn("90%", warning("/config", filesystem(100 * GIB, 10 * GIB)))

    def test_normal_and_unlimited_filesystems(self):
        self.assertIsNone(warning("/config", filesystem(10 * GIB, 2 * GIB)))
        self.assertIsNone(warning("/config", filesystem(0, 0)))

    def test_persistent_condition_is_reported_once_and_logs_recovery(self):
        states = iter(["WARN: /config 低於 1 GiB", "WARN: /config 低於 1 GiB", None])
        report = Mock()
        monitor(lambda: next(states), cycles=3, pause=lambda: None, report=report)
        self.assertEqual(report.call_count, 2)
        self.assertIn("恢復", report.call_args.args[0])

    def test_status_tracks_current_usage_with_df_percentage(self):
        blocks_per_gib = GIB // 4096
        with tempfile.TemporaryDirectory() as directory:
            status = Path(directory) / "status.json"
            with patch.object(oc_disk.os, "statvfs", create=True, side_effect=[
                filesystem(114 * blocks_per_gib, 20 * blocks_per_gib, block_size=4096),
                filesystem(114 * blocks_per_gib, 45 * blocks_per_gib,
                           reserve=5 * blocks_per_gib, block_size=4096),
            ]) as statvfs, patch.object(oc_disk.time, "time", side_effect=[100, 115]):
                for used, available, percent, sampled_at in ((94, 20, 83, 100), (64, 45, 59, 115)):
                    self.assertIsNone(oc_disk.check("/config", status))
                    self.assertEqual(json.loads(status.read_text(encoding="utf-8")), {
                        "total_bytes": 114 * GIB,
                        "used_bytes": used * GIB,
                        "available_bytes": available * GIB,
                        "percent": percent,
                        "sampled_at": sampled_at,
                    })
            self.assertEqual(statvfs.call_count, 2)
            if os.name == "posix":
                self.assertEqual(stat.S_IMODE(status.stat().st_mode), 0o644)

    def test_unavailable_snapshot_replaces_old_measurement(self):
        for result, message in ((filesystem(0, 0), None), (OSError("offline"), "無法讀取")):
            with self.subTest(result=result), tempfile.TemporaryDirectory() as directory:
                status = Path(directory) / "status.json"
                status.write_text('{"percent": 83}', encoding="utf-8")
                with patch.object(oc_disk.os, "statvfs", create=True, side_effect=[result]):
                    current = oc_disk.check("/config", status)
                self.assertIsNone(json.loads(status.read_text(encoding="utf-8")))
                if message:
                    self.assertIn(message, current)
                else:
                    self.assertIsNone(current)

    def test_failed_status_write_preserves_warning_and_existing_file(self):
        with tempfile.TemporaryDirectory() as directory:
            status = Path(directory) / "status.json"
            status.write_text('{"percent": 83}', encoding="utf-8")
            with patch.object(oc_disk.os, "statvfs", create=True,
                              return_value=filesystem(100 * GIB, 9 * GIB)), \
                    patch.object(Path, "replace", side_effect=OSError("unwritable")):
                self.assertIn("90%", oc_disk.check("/config", status))
            self.assertEqual(json.loads(status.read_text(encoding="utf-8")), {"percent": 83})
            self.assertEqual(list(Path(directory).iterdir()), [status])

    def test_monitor_interval_changes_only_with_status_output(self):
        for suffix, interval in (([], 60), (["status.json"], 15)):
            with (
                self.subTest(interval=interval),
                patch.object(oc_disk, "monitor") as loop,
                patch.object(oc_disk.time, "sleep") as sleep,
                patch.object(oc_disk, "check") as check,
            ):
                oc_disk.main(["/config", "WARN: previous state", *suffix])
                loop.assert_called_once()
                self.assertEqual(loop.call_args.kwargs["previous"], "WARN: previous state")
                loop.call_args.args[0]()
                check.assert_called_once_with("/config", suffix[0] if suffix else None)
                loop.call_args.kwargs["pause"]()
                sleep.assert_called_once_with(interval)
