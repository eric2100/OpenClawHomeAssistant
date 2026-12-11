import unittest
from unittest.mock import Mock

from scripts.check_openclaw import RELEASE_URL, NPM_URL, newer_release


class UpstreamReleaseTests(unittest.TestCase):
    def setUp(self):
        self.release = {"tag_name": "v2026.12.10", "prerelease": False, "draft": False}
        self.fetch = Mock(side_effect=lambda url: (
            self.release if url == RELEASE_URL else {"version": "2026.12.10"}
        ))

    def test_only_a_newer_published_release_with_npm_version_is_accepted(self):
        self.assertEqual(newer_release("2026.12.8", self.fetch), "2026.12.10")
        self.fetch.assert_any_call(NPM_URL.format(version="2026.12.10"))

    def test_same_or_older_release_does_not_query_npm(self):
        for version in ("2026.12.10", "2026.12.11"):
            with self.subTest(version=version):
                self.assertIsNone(newer_release(version, self.fetch))
        self.assertEqual(self.fetch.call_count, 2)

    def test_prereleases_and_drafts_are_skipped(self):
        for flag in ("prerelease", "draft"):
            with self.subTest(flag=flag):
                self.release[flag] = True
                self.assertIsNone(newer_release("2026.12.8", self.fetch))
                self.release[flag] = False

    def test_malformed_or_unexpected_tag_is_rejected(self):
        self.release["tag_name"] = "v2026.12.10 && echo bad"
        with self.assertRaises(ValueError):
            newer_release("2026.12.8", self.fetch)

    def test_mismatched_registry_version_stops_the_update(self):
        self.fetch.side_effect = [self.release, {"version": "2026.12.9"}]
        with self.assertRaises(ValueError):
            newer_release("2026.12.8", self.fetch)

    def test_api_failure_stops_the_update(self):
        self.fetch.side_effect = TimeoutError
        with self.assertRaises(TimeoutError):
            newer_release("2026.12.8", self.fetch)
