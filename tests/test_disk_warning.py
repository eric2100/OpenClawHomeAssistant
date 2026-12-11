import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from openclaw_assistant.oc_disk import GIB, monitor, warning


def filesystem(total, free, *, reserve=0):
    return SimpleNamespace(f_blocks=total, f_bfree=free + reserve, f_bavail=free, f_frsize=1)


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
