"""Compare the bundled OpenClaw with the official stable release."""

import json
import os
import re
import sys
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen


RELEASE_URL = "https://api.github.com/repos/openclaw/openclaw/releases/latest"
NPM_URL = "https://registry.npmjs.org/openclaw/{version}"
ADDON = Path(os.getenv("OPENCLAW_ADDON_DIR", Path(__file__).resolve().parents[1] / "openclaw_assistant"))
VERSION = r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)"
CORE_PIN = re.compile(rf"(?<=\bopenclaw@){VERSION}(?=\s|$)")


def core_pin(addon=ADDON):
    versions = CORE_PIN.findall((addon / "Dockerfile").read_text())
    if len(versions) != 1:
        raise ValueError("Expected exactly one pinned OpenClaw version in Dockerfile")
    return versions[0]


def version_parts(version):
    if not isinstance(version, str) or not re.fullmatch(VERSION, version):
        raise ValueError("Expected an OpenClaw stable version with three numeric components")
    return tuple(map(int, version.split(".")))


def fetch_json(url):
    headers = {"User-Agent": "OpenClawHomeAssistant-release-check"}
    if url == RELEASE_URL and (token := os.getenv("GH_TOKEN")):
        headers["Authorization"] = f"Bearer {token}"
    with urlopen(Request(url, headers=headers), timeout=30) as response:
        return json.load(response)


def newer_release(current, fetch=fetch_json):
    release = fetch(RELEASE_URL)
    if release.get("prerelease") is not False or release.get("draft") is not False:
        return None

    tag = release.get("tag_name")
    if not isinstance(tag, str) or not tag.startswith("v"):
        raise ValueError("Expected a v-prefixed tag from the official release")
    version = tag[1:]
    if version_parts(version) <= version_parts(current):
        return None
    if fetch(NPM_URL.format(version=version)).get("version") != version:
        raise ValueError("Official release does not have a matching npm package")
    return version


def main():
    try:
        current = core_pin()
        if sys.argv[1:] == ["--current"]:
            print(current)
            return 0
        candidate = newer_release(current)
        if candidate:
            print(candidate)
    except (OSError, URLError, ValueError) as error:
        print(f"OpenClaw release check failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
