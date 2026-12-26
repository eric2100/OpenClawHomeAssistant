#!/usr/bin/env python3
"""Recover strict JSON damaged by a failed, one-shot doctor invocation."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def valid(data):
    try:
        return isinstance(json.loads(data), dict)
    except (ValueError, RecursionError):
        return False


def protect(config, repair):
    if config.is_symlink() or not config.is_file():
        return repair()
    original = config.read_bytes()
    if not valid(original):
        return repair()
    # Allocate and sync before doctor runs, including on nearly full disks.
    with tempfile.TemporaryDirectory(dir=config.parent, prefix=".repair-") as folder:
        backup = Path(folder) / "original"
        with backup.open("xb") as stream:
            os.chmod(backup, 0o600)
            stream.write(original)
            stream.flush()
            os.fsync(stream.fileno())
        result = repair()
        if result == 0 or config.is_symlink():
            return result
        try:
            after = config.read_bytes()
        except FileNotFoundError:
            after = None
        if after is not None:
            if valid(after):
                return result
            # Do not overwrite valid JSON5 or an edit made during validation.
            if after.strip():
                try:
                    check = subprocess.run(["openclaw", "config", "validate"],
                                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                           timeout=45)
                except (OSError, subprocess.TimeoutExpired):
                    return result
                if check.returncode == 0:
                    return result
            if config.is_symlink() or config.read_bytes() != after:
                return result
            backup.replace(config)
        else:
            if os.name == "nt":
                backup.rename(config)
            else:
                os.link(backup, config)
        print("WARN: 已還原修復前的 openclaw.json，其他資料未變更。", file=sys.stderr)
        return result


if __name__ == "__main__":
    try:
        sys.exit(protect(Path(sys.argv[1]), lambda: subprocess.call(sys.argv[2:])))
    except OSError:
        sys.exit("ERROR: 無法完成設定備份或復原，請檢查磁碟和權限。")
