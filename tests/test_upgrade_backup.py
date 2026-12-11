import json
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from openclaw_assistant import oc_upgrade


class UpgradeBackupTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.state = Path(directory.name) / ".openclaw"
        self.state.mkdir()
        self.backups = self.state / "upgrade-backups"

    def seed(self):
        (self.state / "openclaw.json").write_text('{"meta":{"lastTouchedVersion":"2026.11.12"}}')
        for dirname in ("state", "cron", "skills", "logs"):
            (self.state / dirname).mkdir()
        for name in ("state/session.sqlite", "state/session.sqlite-wal", "cron/jobs.json",
                     "skills/user.md", "logs/disposable.txt"):
            (self.state / name).write_text(name)

    def test_new_install_records_version_without_creating_archive_on_restart(self):
        self.assertIsNone(oc_upgrade.ensure_backup(self.state, "2026.12.8"))
        self.seed()
        self.assertIsNone(oc_upgrade.ensure_backup(self.state, "2026.12.8"))
        self.assertEqual(list(self.backups.glob("*.tar.gz")), [])

    def test_archive_preserves_configuration_skills_sqlite_wal_and_schedules(self):
        self.seed()
        archive = oc_upgrade.ensure_backup(self.state, "2026.12.8")
        self.assertEqual(archive.stat().st_mode & 0o777, 0o600)
        with tarfile.open(archive) as backup:
            names = set(backup.getnames())
        for name in ("openclaw.json", "state/session.sqlite", "state/session.sqlite-wal",
                     "cron/jobs.json", "skills/user.md"):
            self.assertIn("./" + name, names)
        self.assertNotIn("./logs/disposable.txt", names)
        self.assertEqual(oc_upgrade.ensure_backup(self.state, "2026.12.8"), archive)

    def test_write_failure_never_records_completed_backup(self):
        self.seed()
        with patch.object(oc_upgrade.tarfile, "open", side_effect=OSError("No space left")):
            with self.assertRaisesRegex(OSError, "No space left"):
                oc_upgrade.ensure_backup(self.state, "2026.12.8")
        self.assertEqual(list(self.backups.iterdir()), [])

    def test_failed_upgrade_retains_original_archive_and_rejects_corrupt_archive(self):
        self.seed()
        archive = oc_upgrade.ensure_backup(self.state, "2026.12.8")
        (self.state / "openclaw.json").write_text('{"meta":{"lastTouchedVersion":"2026.12.8"}}')
        archive.write_bytes(b"")
        with self.assertRaisesRegex(ValueError, "integrity"):
            oc_upgrade.ensure_backup(self.state, "2026.12.8")
        self.assertEqual(list(self.backups.glob("*.tar.gz")), [archive])

    def test_downgrade_requires_pre_upgrade_state(self):
        self.seed()
        oc_upgrade.ensure_backup(self.state, "2026.12.8")
        with self.assertRaisesRegex(ValueError, "newer"):
            oc_upgrade.ensure_backup(self.state, "2026.11.12")

    def test_prior_config_version_prevents_unsafe_downgrade_even_without_marker(self):
        (self.state / "openclaw.json").write_text(json.dumps({"meta": {"lastTouchedVersion": "2026.12.9"}}))
        with self.assertRaisesRegex(ValueError, "newer"):
            oc_upgrade.ensure_backup(self.state, "2026.12.8")
