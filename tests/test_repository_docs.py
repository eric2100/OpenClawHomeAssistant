import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class RepositoryDocsTests(unittest.TestCase):
    def test_readme_links_to_existing_installation_migration_and_changelog(self):
        readme = (ROOT / "README.md").read_text()
        for target in ("openclaw_assistant/DOCS.md", "openclaw_assistant/MIGRATION.md",
                       "openclaw_assistant/CHANGELOG.md"):
            self.assertIn(f"]({target})", readme)
            self.assertTrue((ROOT / target).is_file())

    def test_development_guidance_documents_deployed_workflows_and_secrets(self):
        instructions = (ROOT / "AGENTS.md").read_text()
        self.assertNotIn("openclaw_assistant_dev/", instructions)
        for name in ("fork-candidate.yml", "openclaw-updates.yml", "publish-candidate.yml",
                     "OPENCLAW_UPDATE_TOKEN", "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID",
                     "python3 -B -m unittest discover -s tests"):
            with self.subTest(name=name):
                self.assertIn(name, instructions)
