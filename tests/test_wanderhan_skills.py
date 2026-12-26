"""Offline contracts for the add-on's custom skill pack."""
import errno
import os
import runpy
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
ADDON = ROOT / "openclaw_assistant"
SOURCE = ADDON / "wanderhan-skills"
HELPER = ADDON / "oc-wanderhan-skills"
NAMES = (
    "ha-smart-manager", "taiwan-stock-analyst", "system-security-guardian",
    "bus-operation-assistant", "github-auto-maintainer", "humanize-zh-tw",
    "donghua-tracker", "vietnamese-southern-translator", "podcast-smart-player",
)


class WanderhanSkillsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.dest = self.root / "skills"

    def invoke(self, *args, source=SOURCE, dest=None):
        return subprocess.run(
            ["python3", str(HELPER), "--source", str(source),
             "--destination", str(dest or self.dest), *args],
            capture_output=True, text=True,
        )

    def test_pack_contains_exact_nine_valid_skills(self):
        self.assertEqual({p.name for p in SOURCE.iterdir()}, set(NAMES))
        for name in NAMES:
            lines = (SOURCE / name / "SKILL.md").read_text(encoding="utf-8").splitlines()
            with self.subTest(name=name):
                self.assertEqual(lines[:2], ["---", f"name: {name}"])
                self.assertTrue(lines[2].startswith("description: "))
                self.assertTrue(lines[2].removeprefix("description: ").strip())
                self.assertEqual(lines[3], "---")
                self.assertGreater(len(lines), 12)

    def test_fresh_install_and_restart_preserve_changes(self):
        first = self.invoke("install")
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertEqual({p.name for p in self.dest.iterdir()}, set(NAMES))
        for name in NAMES:
            self.assertEqual((self.dest / name / "SKILL.md").read_bytes(),
                             (SOURCE / name / "SKILL.md").read_bytes())
        custom = self.dest / NAMES[0] / "SKILL.md"
        custom.write_text("my private modifications")
        unrelated = self.dest / "other-skill"
        unrelated.mkdir()
        result = self.invoke("install")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(custom.read_text(), "my private modifications")
        self.assertTrue(unrelated.is_dir())
        self.assertNotIn("my private modifications", result.stdout)
        self.assertIn(f"{NAMES[0]}: existing (preserved)", result.stdout)

    def test_status_and_install_one_without_creating_others(self):
        before = self.invoke("status")
        self.assertEqual(before.returncode, 0, before.stderr)
        self.assertFalse(self.dest.exists())
        self.assertIn(f"{NAMES[0]}: missing", before.stdout)
        result = self.invoke("install", NAMES[1])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual({p.name for p in self.dest.iterdir()}, {NAMES[1]})
        self.assertIn(f"{NAMES[1]}: installed", self.invoke("status", NAMES[1]).stdout)

    def test_failed_install_can_be_retried(self):
        install = runpy.run_path(str(HELPER))["install"]
        self.dest.mkdir()
        root_fd = os.open(self.dest, os.O_RDONLY | os.O_DIRECTORY)
        self.addCleanup(os.close, root_fd)
        for name, operation in zip(NAMES, ("open", "fsync", "link")):
            with self.subTest(operation=operation):
                content = (SOURCE / name / "SKILL.md").read_bytes()
                with patch.object(os, operation, side_effect=OSError(errno.ENOSPC, "disk full")):
                    with self.assertRaises(OSError) as error:
                        install(root_fd, name, content)
                self.assertEqual(error.exception.errno, errno.ENOSPC)
                self.assertFalse((self.dest / name).exists())
                retry = self.invoke("install", name)
                self.assertEqual(retry.returncode, 0, retry.stderr)
                self.assertEqual((self.dest / name / "SKILL.md").read_bytes(), content)

    def test_replacement_before_directory_open_is_preserved(self):
        install = runpy.run_path(str(HELPER))["install"]
        self.dest.mkdir()
        root_fd = os.open(self.dest, os.O_RDONLY | os.O_DIRECTORY)
        self.addCleanup(os.close, root_fd)
        real_open = os.open
        for index, fail_open in enumerate((True, False)):
            name = NAMES[index]
            target = self.dest / name

            def replace_before_open(path, *args, **kwargs):
                if path == name:
                    target.rename(self.root / f"moved-{index}")
                    target.mkdir()
                    if fail_open:
                        raise OSError(errno.EIO, "open failed")
                return real_open(path, *args, **kwargs)

            with self.subTest(fail_open=fail_open), patch.object(os, "open", replace_before_open):
                with self.assertRaises(OSError):
                    install(root_fd, name, b"definition")
                self.assertTrue(target.is_dir())
                self.assertEqual(list(target.iterdir()), [])

    def test_failed_install_preserves_a_replacement_directory(self):
        install = runpy.run_path(str(HELPER))["install"]
        self.dest.mkdir()
        root_fd = os.open(self.dest, os.O_RDONLY | os.O_DIRECTORY)
        self.addCleanup(os.close, root_fd)
        target = self.dest / NAMES[0]

        def replace_directory(*args, **kwargs):
            target.rename(self.root / "moved")
            target.mkdir()
            raise OSError(errno.ENOSPC, "disk full")

        with patch.object(os, "link", side_effect=replace_directory):
            with self.assertRaises(OSError):
                install(root_fd, NAMES[0], b"definition")
        self.assertTrue(target.is_dir())
        self.assertEqual(list(target.iterdir()), [])

    def test_existing_empty_folder_file_and_symlink_never_overwritten(self):
        self.dest.mkdir()
        (self.dest / NAMES[0]).mkdir()
        (self.dest / NAMES[1]).write_text("unrelated file")
        outside = self.root / "outside"
        outside.mkdir()
        (self.dest / NAMES[2]).symlink_to(outside, target_is_directory=True)
        result = self.invoke("install")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(list((self.dest / NAMES[0]).iterdir()), [])
        self.assertEqual((self.dest / NAMES[1]).read_text(), "unrelated file")
        self.assertTrue((self.dest / NAMES[2]).is_symlink())
        self.assertEqual(list(outside.iterdir()), [])

    def test_destination_symlink_is_rejected(self):
        outside = self.root / "outside"
        outside.mkdir()
        self.dest.symlink_to(outside, target_is_directory=True)
        result = self.invoke("install")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(list(outside.iterdir()), [])

    def test_unknown_name_and_invalid_source_do_not_create_destination(self):
        self.assertNotEqual(self.invoke("install", "../outside").returncode, 0)
        self.assertFalse(self.dest.exists())
        invalid = self.root / "invalid"
        invalid.mkdir()
        result = self.invoke("install", source=invalid)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.dest.exists())

    def test_image_and_startup_are_wired(self):
        docker = (ADDON / "Dockerfile").read_text()
        run = (ADDON / "run.sh").read_text()
        self.assertIn("COPY wanderhan-skills /usr/local/share/wanderhan-skills", docker)
        self.assertIn("COPY oc-wanderhan-skills /usr/local/bin/oc-wanderhan-skills", docker)
        self.assertIn("if ! oc-wanderhan-skills install; then", run)
        self.assertLess(run.index('IMAGE_SKILLS_DIR='), run.index("if ! oc-wanderhan-skills install; then"))
