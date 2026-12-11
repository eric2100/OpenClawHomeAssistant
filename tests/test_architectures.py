import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
ADDON = ROOT / "openclaw_assistant"


class ArchitectureTests(unittest.TestCase):
    def test_metadata_and_build_matrix_support_only_64_bit_platforms(self):
        config = (ADDON / "config.yaml").read_text()
        build = (ADDON / "build.yaml").read_text()
        workflow = (ROOT / ".github/workflows/fork-candidate.yml").read_text()
        self.assertEqual(re.findall(r"^  - (\w+)$", config.split("startup:")[0], re.M),
                         ["amd64", "aarch64"])
        self.assertEqual(re.findall(r"^  (\w+): ", build, re.M), ["amd64", "aarch64"])
        self.assertEqual(re.findall(r"platform: (linux/[\w/]+)", workflow),
                         ["linux/amd64", "linux/arm64"])

    def test_image_and_startup_have_no_32_bit_arm_configuration(self):
        for name in ("Dockerfile", "run.sh"):
            with self.subTest(file=name):
                matches = re.findall(r"armv[67]|armhf|arm/v7", (ADDON / name).read_text())
                self.assertEqual(matches, [])
