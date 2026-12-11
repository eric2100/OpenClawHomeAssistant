import subprocess
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class GatewaySupervisionTests(unittest.TestCase):
    def bash(self, script):
        return subprocess.run(
            ["bash", "-ec", 'source openclaw_assistant/oc_gateway_watch.sh\n' + script],
            cwd=ROOT, text=True, capture_output=True,
        )

    def test_process_matching_excludes_cli_checks_and_unrelated_node(self):
        result = self.bash("""
          gateway_argv /usr/bin/node /usr/bin/openclaw gateway run
          gateway_argv 'openclaw-gateway              '
          if gateway_argv /usr/bin/node /usr/bin/openclaw gateway probe; then exit 1; fi
          if gateway_argv /usr/bin/node /tmp/openclaw-tests.js gateway run; then exit 1; fi
          if gateway_argv /usr/bin/grep openclaw-gateway; then exit 1; fi
        """)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_requires_consecutive_failures_and_respects_startup_grace(self):
        result = self.bash("""
          if gateway_should_recover 119 3 false; then exit 1; fi
          if gateway_should_recover 120 2 false; then exit 1; fi
          gateway_should_recover 120 3 false
          gateway_should_recover 25 3 true
          if gateway_should_recover 1000 0 true; then exit 1; fi
        """)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_kill_escalation_requires_same_process_identity(self):
        result = self.bash("""
          kill() { printf '%s\\n' "$*"; }
          sleep() { :; }
          gateway_identity() { printf '%s\\n' after; }
          stop_unresponsive_gateway 123 before || true
          gateway_identity() { printf '%s\\n' same; }
          stop_unresponsive_gateway 123 same
        """)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines(), ["-TERM 123", "-KILL 123"])
