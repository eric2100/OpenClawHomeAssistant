import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from scripts.openclaw_update import bump_files, propose


class UpdateWorkflowTests(unittest.TestCase):
    def test_hourly_check_leaves_pr_and_notification_to_dispatch(self):
        workflow = (Path(__file__).resolve().parents[1] /
                    ".github/workflows/openclaw-updates.yml").read_text()
        self.assertIn('cron: "29 * * * *"', workflow)
        self.assertIn("  workflow_dispatch:", workflow)
        compare, actions = workflow.split("      - name: Open an update pull request", 1)
        self.assertIn("latest=$(python3 scripts/check_openclaw.py)", compare)
        self.assertNotIn("secrets.", compare)
        for step, output in zip(actions.split("      - name: Notify Telegram"),
                                ("upstream.outputs.version", "update.outputs.url"), strict=True):
            self.assertIn(f"if: github.event_name == 'workflow_dispatch' && steps.{output} != ''", step)


class UpdatePRTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.addon = Path(directory.name)
        (self.addon / "Dockerfile").write_text("RUN npm install -g openclaw@2026.12.8 mcporter\n")
        (self.addon / "config.yaml").write_text('name: test\nversion: "2026.12.8-1"\nslug: test\n')
        (self.addon / "CHANGELOG.md").write_text("## 2026.12.8-1\n\n舊版本\n")
        self.run = Mock()
        self.run.side_effect = lambda *args: {
            "pr": "[]",
            "ls-remote": "",
        }.get(args[1], "")

    def test_update_changes_pin_addon_version_and_changelog(self):
        bump_files(self.addon, "2026.12.10")
        self.assertIn("openclaw@2026.12.10 ", (self.addon / "Dockerfile").read_text())
        self.assertIn('version: "2026.12.10-1"', (self.addon / "config.yaml").read_text())
        self.assertTrue((self.addon / "CHANGELOG.md").read_text().startswith("## 2026.12.10-1\n"))

    def test_rejects_equal_downgrade_or_invalid_version(self):
        before = (self.addon / "Dockerfile").read_text()
        for rejected in ("2026.12.8", "2026.12.7", "2026.12.9-rc.1"):
            with self.subTest(version=rejected), self.assertRaises(ValueError):
                bump_files(self.addon, rejected)
        self.assertEqual((self.addon / "Dockerfile").read_text(), before)

    def test_new_version_pushes_branch_then_creates_pr(self):
        self.assertTrue(propose("2026.12.10", "owner/repo", self.addon, self.run))
        commands = [call.args for call in self.run.call_args_list]
        self.assertTrue(any(command[0] == "git" and "push" in command for command in commands[:-1]))
        self.assertEqual(commands[-1][:3], ("gh", "pr", "create"))
        self.assertIn("wanderhan/core-upgrade", self.run.call_args.args)
        self.assertIn("bot/openclaw-2026.12.10", self.run.call_args.args)

    def test_existing_pr_including_closed_pr_prevents_duplicate(self):
        self.run.side_effect = None
        self.run.return_value = '[{"number":3,"state":"CLOSED"}]'
        self.assertFalse(propose("2026.12.10", "owner/repo", self.addon, self.run))
        self.assertEqual(self.run.call_count, 1)

    def test_retry_after_branch_push_uses_existing_branch(self):
        def run(*args):
            return {
                "pr": "[]",
                "ls-remote": "sha refs/heads/bot/openclaw-2026.12.10",
                "show": "RUN npm install -g openclaw@2026.12.10 mcporter",
            }.get(args[1], "")

        self.run.side_effect = run
        self.assertTrue(propose("2026.12.10", "owner/repo", self.addon, self.run))
        self.assertFalse(any(call.args[0] == "git" and "push" in call.args for call in self.run.call_args_list))
        self.assertIn("create", self.run.call_args.args)
