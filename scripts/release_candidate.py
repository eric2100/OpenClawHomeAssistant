"""Gate candidate tags, releases and the install branch on exact-commit CI evidence."""

import argparse
import base64
import json
import re
import subprocess
import sys
from urllib.parse import quote


REPOSITORY = "eric2100/OpenClawHomeAssistant"
DEVELOPMENT = "wanderhan/core-upgrade"
BASELINE = "4e34cbfa9f25326530bc5e23bbbe972de3391f91"
REQUIRED_STEPS = (
    "Repository tests",
    "Build candidate",
    "Offline CLI smoke test",
    "Gateway, SQLite, upgrade and scheduler integration",
)
REQUIRED_JOBS = {
    "build (amd64, linux/amd64, ubuntu-24.04)",
    "build (aarch64, linux/arm64, ubuntu-24.04-arm)",
}


def verify_validation(sha, run, jobs):
    status = (
        run.get("head_sha"), run.get("head_branch"), run.get("path"),
        (run.get("head_repository") or {}).get("full_name"),
        (run.get("repository") or {}).get("full_name"),
        run.get("status"), run.get("conclusion"),
    )
    if status != (
        sha, DEVELOPMENT, ".github/workflows/fork-candidate.yml",
        REPOSITORY, REPOSITORY, "completed", "success",
    ):
        raise ValueError("Validation must succeed for the exact candidate commit and workflow")

    jobs_by_name = {job["name"]: job for job in jobs}
    if not REQUIRED_JOBS <= jobs_by_name.keys():
        raise ValueError("Missing amd64 or aarch64 validation")
    for name in REQUIRED_JOBS:
        job = jobs_by_name[name]
        passed = {step["name"] for step in job["steps"] if step.get("conclusion") == "success"}
        if job.get("conclusion") != "success" or not set(REQUIRED_STEPS) <= passed:
            raise ValueError(f"Required validation incomplete: {name}")


def gh(*args, allow_missing=False):
    result = subprocess.run(["gh", *args], text=True, capture_output=True)
    if allow_missing and result.returncode and "(HTTP 404)" in result.stderr:
        return None
    if result.returncode:
        raise RuntimeError(f"GitHub command failed: {result.stderr.strip()}")
    return result.stdout.strip()


def api(path, *args, allow_missing=False):
    result = gh("api", f"repos/{REPOSITORY}/{path}", *args, allow_missing=allow_missing)
    return json.loads(result) if result is not None else None


def branch_sha(branch):
    result = api(f"git/ref/heads/{branch}", allow_missing=True)
    return result["object"]["sha"] if result else None


def move_branch(branch, sha, old_sha):
    if old_sha == sha:
        return
    if old_sha:
        api(f"git/refs/heads/{branch}", "--method", "PATCH", "-f", f"sha={sha}", "-F", "force=false")
    else:
        api("git/refs", "--method", "POST", "-f", f"ref=refs/heads/{branch}", "-f", f"sha={sha}")


def check_candidate(sha, run_id):
    if not re.fullmatch(r"[a-f0-9]{40}", sha) or not re.fullmatch(r"[0-9]+", run_id):
        raise ValueError("Expected a full Git SHA and a numeric Actions run ID")
    if branch_sha(DEVELOPMENT) != sha:
        raise ValueError("Development branch has advanced; validate its current commit")
    run = api(f"actions/runs/{run_id}")
    jobs = api(f"actions/runs/{run_id}/attempts/{run['run_attempt']}/jobs?per_page=100")["jobs"]
    verify_validation(sha, run, jobs)

    config = api(f"contents/openclaw_assistant/config.yaml?ref={sha}")
    metadata = base64.b64decode(config["content"]).decode("utf-8")
    version = re.search(r'^version: "([0-9]+\.[0-9]+\.[0-9]+-[0-9]+)"$', metadata, re.M)
    if not version:
        raise ValueError("Missing a valid add-on version from the tested source")
    return version[1]


def publish(sha, run_id):
    version = check_candidate(sha, run_id)
    stable = branch_sha("stable-0.5.99")
    if stable and stable != BASELINE:
        raise ValueError("The previous stable install branch is not at its recorded baseline")
    previous = branch_sha("candidate")
    if previous and previous != sha:
        compare = api(f"compare/{previous}...{sha}")
        if compare.get("status") != "ahead":
            raise ValueError("The release would move the install branch backwards or sideways")

    tag = f"v{version}"
    released = api(f"releases/tags/{tag}", allow_missing=True)
    tag_ref = api(f"git/ref/tags/{tag}", allow_missing=True)
    if tag_ref and api(f"commits/{quote(tag, safe='')}")["sha"] != sha:
        raise ValueError("The release tag already points to a different commit")
    if released and (not tag_ref or released.get("draft") or not released.get("prerelease")):
        raise ValueError("Existing release is not the expected published prerelease")

    move_branch("stable-0.5.99", BASELINE, stable)
    if released:
        url = released["html_url"]
    else:
        url = gh("release", "create", tag, "--repo", REPOSITORY, "--target", sha,
                 "--prerelease", "--latest=false", "--title", f"OpenClaw Assistant {version} 候選版",
                 "--notes", f"支援 amd64 與 aarch64。\n\n"
                 f"[安裝](https://github.com/{REPOSITORY}/blob/{sha}/openclaw_assistant/DOCS.md) · "
                 f"[升級與還原](https://github.com/{REPOSITORY}/blob/{sha}/openclaw_assistant/MIGRATION.md) · "
                 f"[測試結果](https://github.com/{REPOSITORY}/actions/runs/{run_id})")
    move_branch("candidate", sha, previous)
    return url


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("operation", choices=["check", "publish"])
    parser.add_argument("sha")
    parser.add_argument("run_id")
    settings = parser.parse_args()
    try:
        operation = check_candidate if settings.operation == "check" else publish
        print(operation(settings.sha, settings.run_id))
    except (OSError, ValueError, RuntimeError, KeyError) as error:
        print(f"Candidate release blocked: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
