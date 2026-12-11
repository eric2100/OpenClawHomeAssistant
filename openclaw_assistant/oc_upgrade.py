#!/usr/bin/env python3
"""Guard OpenClaw startup with a durable pre-upgrade archive."""

import hashlib
import json
import os
import re
import sys
import tarfile
import tempfile
from datetime import datetime, timezone
from pathlib import Path


BACKUP_NAME = re.compile(r"openclaw-state-[0-9TZ.-]+-before-[0-9.]+\.tar\.gz")
EXCLUDED = {"upgrade-backups", "gateway.start.lock", "media", "logs", "npm", ".cache"}
KEEP = 3


def read_version(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", value):
        raise ValueError("Invalid OpenClaw version")
    return tuple(int(part) for part in value.split("."))


def persisted_version(state):
    try:
        config = json.loads((state / "openclaw.json").read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return ""
    meta = config.get("meta") if isinstance(config, dict) else None
    value = meta.get("lastTouchedVersion") if isinstance(meta, dict) else None
    return value if isinstance(value, str) and re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", value) else ""


def digest(path):
    sha = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            sha.update(block)
    return sha.hexdigest()


def sync_directory(directory):
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def record_transition(marker, transition):
    temp = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", dir=marker.parent, delete=False) as stream:
            temp = Path(stream.name)
            json.dump(transition, stream)
            stream.flush()
            os.fsync(stream.fileno())
        temp.replace(marker)
        sync_directory(marker.parent)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def archive_filter(member):
    parts = Path(member.name).parts
    if (parts and parts[0] in EXCLUDED) or member.name.endswith(".jsonl.lock"):
        return None
    return member


def archive_state(state, archive):
    temp = None
    try:
        with tempfile.NamedTemporaryFile(dir=archive.parent, delete=False) as stream:
            temp = Path(stream.name)
            with tarfile.open(fileobj=stream, mode="w:gz") as tar:
                tar.add(state, arcname=".", filter=archive_filter)
            stream.flush()
            os.fsync(stream.fileno())
        checksum = digest(temp)
        temp.replace(archive)
        sync_directory(archive.parent)
        return checksum
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def existing_archive(backups, transition):
    name = transition["archive"]
    if name is None:
        return None
    if not isinstance(name, str) or not BACKUP_NAME.fullmatch(name):
        raise ValueError("Invalid pre-upgrade archive name")
    archive = backups / name
    if not archive.is_file() or archive.is_symlink() or digest(archive) != transition["sha256"]:
        raise ValueError("Pre-upgrade archive failed integrity verification")
    return archive


def ensure_backup(state, version):
    current = read_version(version)
    saved_version = persisted_version(state)
    if saved_version and read_version(saved_version) > current:
        raise ValueError(f"Persistent configuration was written by newer OpenClaw {saved_version}")

    backups = state / "upgrade-backups"
    marker = backups / "transition.json"
    if marker.exists():
        transition = json.loads(marker.read_text())
        last = read_version(transition["version"])
        if last > current:
            raise ValueError("Persistent data was already opened by a newer OpenClaw version")
        recorded = existing_archive(backups, transition)
        if last == current:
            return recorded

    archive = None
    transition = {"version": version, "archive": None, "sha256": None}
    backups.mkdir(mode=0o700, exist_ok=True)
    if any(path.name not in EXCLUDED for path in state.iterdir()):
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
        archive = backups / f"openclaw-state-{stamp}-before-{version}.tar.gz"
        transition["sha256"] = archive_state(state, archive)
        transition["archive"] = archive.name
    record_transition(marker, transition)
    archives = sorted(backups.glob("openclaw-state-*.tar.gz"), reverse=True)
    for stale in archives[KEEP:]:
        try:
            stale.unlink()
        except OSError as error:
            print(f"WARN: Could not prune upgrade archive {stale.name}: {error}", file=sys.stderr)
    return archive


def main(state, version):
    try:
        archive = ensure_backup(Path(state), version)
    except (OSError, ValueError, KeyError, TypeError, tarfile.TarError) as error:
        print(f"ERROR: OpenClaw startup blocked by upgrade backup guard: {error}", file=sys.stderr)
        print("ERROR: Check disk space and backup integrity. A downgrade requires the pre-upgrade state.", file=sys.stderr)
        return 1
    if archive:
        print(f"INFO: Verified pre-upgrade state backup: {archive}")
    return 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
