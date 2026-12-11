import os
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class CandidateBuildTests(unittest.TestCase):
    def invoke(self, arch, platform):
        with tempfile.TemporaryDirectory() as directory:
            docker = Path(directory) / "docker"
            docker.write_text('#!/bin/bash\nprintf "%s\\n" "$@"\n')
            docker.chmod(0o755)
            return subprocess.run(
                ["bash", "scripts/build_candidate.sh", arch, platform],
                cwd=ROOT, env={**os.environ, "PATH": f"{directory}:{os.environ['PATH']}"},
                text=True, capture_output=True,
            )

    def test_build_uses_version_and_base_from_addon_metadata(self):
        config = (ROOT / "openclaw_assistant/config.yaml").read_text()
        version = next(line.split('"')[1] for line in config.splitlines() if line.startswith("version:"))
        for arch, platform in (("amd64", "linux/amd64"), ("aarch64", "linux/arm64")):
            with self.subTest(arch=arch):
                result = self.invoke(arch, platform)
                self.assertEqual(result.returncode, 0, result.stderr)
                args = result.stdout.splitlines()
                self.assertIn(platform, args)
                self.assertIn(f"BUILD_FROM=ghcr.io/home-assistant/{arch}-base-debian:bookworm", args)
                self.assertIn(f"BUILD_VERSION={version}", args)

    def test_unknown_or_mismatched_architecture_is_rejected(self):
        result = self.invoke("aarch64", "linux/amd64")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
