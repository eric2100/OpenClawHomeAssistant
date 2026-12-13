"""Hold an integration-test upgrade in its archive phase."""

import sys
import time
from pathlib import Path

import ci_oc_upgrade

archive_state = ci_oc_upgrade.archive_state


def pause_before_archive(state, archive):
    Path("/data/upgrade-archive-pending").touch()
    resume = Path("/data/continue-upgrade-archive")
    deadline = time.monotonic() + 180
    while not resume.exists():
        if time.monotonic() >= deadline:
            raise TimeoutError("Upgrade archive test was not released")
        time.sleep(0.1)
    return archive_state(state, archive)


ci_oc_upgrade.archive_state = pause_before_archive
sys.exit(ci_oc_upgrade.main(*sys.argv[1:]))
