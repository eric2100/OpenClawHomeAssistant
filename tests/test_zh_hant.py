import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
ADDON = ROOT / "openclaw_assistant"
CJK = re.compile(r"[\u3400-\u9fff]")


class TraditionalChineseTests(unittest.TestCase):
    def test_configuration_labels_help_and_choices(self):
        schema = (ADDON / "config.yaml").read_text().split("\nschema:\n", 1)[1]
        locale = (ADDON / "translations/zh-Hant.yaml").read_text()
        fields = dict(re.findall(r"^  ([a-z_]+): *([^\n]*)$", schema, re.M))
        blocks = dict(re.findall(r"^  ([a-z_]+):\n((?:^(?:    .*| *)\n)*)", locale + "\n", re.M))
        self.assertEqual(set(fields) - set(blocks), set())

        for option, kind in fields.items():
            with self.subTest(option=option):
                block = blocks[option]
                for label in ("name", "description"):
                    value = re.search(rf"^    {label}: (.+)$", block, re.M)
                    self.assertIsNotNone(value, label)
                    self.assertRegex(value.group(1), CJK)
                choices = re.fullmatch(r"list\((.+)\)\??", kind)
                if choices:
                    for choice in choices.group(1).split("|"):
                        value = re.search(rf"^      {re.escape(choice)}: (.+)$", block, re.M)
                        self.assertIsNotNone(value, choice)
                        self.assertRegex(value.group(1), CJK)

    def test_installation_guide_is_localized_and_points_to_this_fork(self):
        readme = (ROOT / "README.md").read_text()
        guide = (ADDON / "DOCS.md").read_text() if (ADDON / "DOCS.md").exists() else ""
        self.assertIn("OpenClaw Assistant－流浪翰自製加強版", readme)
        self.assertIn("## 安裝", guide)
        self.assertIn("https://github.com/eric2100/OpenClawHomeAssistant", guide)
        self.assertIn("oc-gateway status", guide)
