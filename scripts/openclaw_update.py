"""Open one update PR for a verified version, safely resuming after a partial run."""

import json
import os
import re
import subprocess
import sys

from scripts.check_openclaw import ADDON, CORE_PIN, VERSION, core_pin, version_parts


ADDON_VERSION = re.compile(rf'^version: "({VERSION})-[0-9]+"$', re.MULTILINE)
BASE = "wanderhan/core-upgrade"


def bump_files(addon, version):
    current = core_pin(addon)
    if version_parts(version) <= version_parts(current):
        raise ValueError("Update version must be newer than the bundled release")

    dockerfile, config, changelog = (addon / name for name in ("Dockerfile", "config.yaml", "CHANGELOG.md"))
    old_config = config.read_text()
    metadata = ADDON_VERSION.findall(old_config)
    if metadata != [current]:
        raise ValueError("Add-on metadata and Dockerfile disagree about the current OpenClaw version")

    old_changelog = changelog.read_text()
    dockerfile.write_text(CORE_PIN.sub(version, dockerfile.read_text()))
    config.write_text(ADDON_VERSION.sub(f'version: "{version}-1"', old_config))
    changelog.write_text(f"## {version}-1\n\n- 更新 OpenClaw 核心至 {version}。\n\n{old_changelog}")
    return dockerfile, config, changelog


def command(*args):
    return subprocess.check_output(args, text=True).strip()


def propose(version, repository, addon=ADDON, run=command):
    version_parts(version)
    branch = f"bot/openclaw-{version}"
    ref = f"refs/heads/{branch}"
    filters = ("--repo", repository, "--head", branch, "--base", BASE)
    if json.loads(run("gh", "pr", "list", *filters, "--state", "all", "--json", "number", "--limit", "1")):
        return False

    if run("git", "ls-remote", "--heads", "origin", ref):
        run("git", "fetch", "--no-tags", "origin", ref)
        dockerfile = run("git", "show", "FETCH_HEAD:openclaw_assistant/Dockerfile")
        if CORE_PIN.findall(dockerfile) != [version]:
            raise ValueError("Existing update branch does not contain the expected version")
    else:
        files = bump_files(addon, version)
        run("git", "add", "--", *(str(path) for path in files))
        run("git", "-c", "user.name=OpenClaw Update Bot",
            "-c", "user.email=41898282+github-actions[bot]@users.noreply.github.com",
            "commit", "-m", f"Update OpenClaw to {version}")
        run("git", "-c", "credential.helper=", "-c", "credential.helper=!gh auth git-credential",
            "push", "origin", f"HEAD:{ref}")

    url = run("gh", "pr", "create", *filters,
              "--title", f"更新 OpenClaw 至 {version}",
              "--body", f"官方正式版 https://github.com/openclaw/openclaw/releases/tag/v{version}\n\n"
                        "合併與發布前須通過兩個架構的候選版驗證。")
    print(url)
    return True


def main():
    if len(sys.argv) != 2 or not os.getenv("GITHUB_REPOSITORY"):
        print("Expected the verified version and GITHUB_REPOSITORY", file=sys.stderr)
        return 1
    try:
        propose(sys.argv[1], os.environ["GITHUB_REPOSITORY"])
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print(f"Could not propose OpenClaw update: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
