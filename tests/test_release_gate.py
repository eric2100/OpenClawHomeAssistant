import copy
import unittest

from scripts.release_candidate import REPOSITORY, REQUIRED_STEPS, verify_validation


class CandidateReleaseTests(unittest.TestCase):
    sha = "1" * 40

    def setUp(self):
        self.run = {
            "head_sha": self.sha, "head_branch": "wanderhan/core-upgrade",
            "path": ".github/workflows/fork-candidate.yml",
            "head_repository": {"full_name": REPOSITORY},
            "repository": {"full_name": REPOSITORY},
            "status": "completed", "conclusion": "success",
        }
        self.jobs = [
            {"name": f"build ({arch}, {platform}, {runner})", "conclusion": "success",
             "steps": [{"name": name, "conclusion": "success"} for name in REQUIRED_STEPS]}
            for arch, platform, runner in [
                ("amd64", "linux/amd64", "ubuntu-24.04"),
                ("aarch64", "linux/arm64", "ubuntu-24.04-arm"),
            ]
        ]

    def test_accepts_only_both_fully_tested_images(self):
        verify_validation(self.sha, self.run, self.jobs)
        for incomplete in (self.jobs[:1], self.jobs[1:], []):
            with self.subTest(incomplete=incomplete), self.assertRaises(ValueError):
                verify_validation(self.sha, self.run, incomplete)

    def test_pending_failed_or_unrelated_workflow_blocks_release(self):
        for field, value in (("head_sha", "2" * 40), ("status", "in_progress"),
                             ("conclusion", "failure"), ("path", ".github/workflows/other.yml"),
                             ("head_repository", {"full_name": "other/repo"})):
            with self.subTest(field=field), self.assertRaises(ValueError):
                verify_validation(self.sha, {**self.run, field: value}, self.jobs)

    def test_skipped_failed_or_missing_integration_blocks_release(self):
        for conclusion in ("failure", "skipped", None):
            jobs = copy.deepcopy(self.jobs)
            jobs[1]["steps"][-1]["conclusion"] = conclusion
            with self.subTest(conclusion=conclusion), self.assertRaises(ValueError):
                verify_validation(self.sha, self.run, jobs)
