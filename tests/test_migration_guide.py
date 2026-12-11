import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class MigrationGuideTests(unittest.TestCase):
    def test_link_and_documented_persistent_paths(self):
        doc = ROOT / "openclaw_assistant" / "DOCS.md"
        self.assertIn("MIGRATION.md", doc.read_text())
        guide = (ROOT / "openclaw_assistant" / "MIGRATION.md").read_text()
        for term in ("/addon_configs/", "openclaw.json", "/config/clawd", "Skills",
                     "SQLite", "cron.enabled", "stable-0.5.99", "transition.json"):
            with self.subTest(term=term):
                self.assertIn(term, guide)
