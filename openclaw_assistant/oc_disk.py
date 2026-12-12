#!/usr/bin/env python3
"""Monitor disk space on the persistent state mount without a Home Assistant token."""

import json
import os
import sys
import time
from contextlib import suppress
from pathlib import Path
from tempfile import NamedTemporaryFile


GIB = 1024 ** 3


def warning(path, filesystem):
    total = filesystem.f_blocks
    if not total:
        return None
    if filesystem.f_bavail * filesystem.f_frsize < GIB:
        return f"WARN: {path} 可用磁碟空間低於 1 GiB，請釋出空間再升級或備份。"
    if (total - filesystem.f_bfree) * 100 >= total * 90:
        return f"WARN: {path} 磁碟用量達 90%，請檢查備份及記錄檔用量。"
    return None


def disk_status(filesystem):
    total = filesystem.f_blocks
    used = total - filesystem.f_bfree
    available = filesystem.f_bavail
    capacity = used + available
    block_size = filesystem.f_frsize
    if block_size <= 0 or used < 0 or available < 0 or not 0 < capacity <= total:
        return None

    # Match df: exclude reserved blocks from the percentage and round up.
    return {
        "total_bytes": total * block_size,
        "used_bytes": used * block_size,
        "available_bytes": available * block_size,
        "percent": (used * 100 + capacity - 1) // capacity,
        "sampled_at": int(time.time()),
    }


def publish_status(path, status):
    path = Path(path)
    temporary = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                prefix=f".{path.name}.", delete=False) as stream:
            temporary = Path(stream.name)
            json.dump(status, stream)
        temporary.chmod(0o644)
        temporary.replace(path)
        temporary = None
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def check(path, status_file=None):
    try:
        filesystem = os.statvfs(path)
    except OSError:
        filesystem = None

    if status_file:
        status = disk_status(filesystem) if filesystem is not None else None
        # A failed status write must not prevent the console warning.
        with suppress(OSError):
            publish_status(status_file, status)

    if filesystem is None:
        return f"WARN: 無法讀取 {path} 的磁碟空間。"
    return warning(path, filesystem)


def report_line(message):
    print(message, flush=True)


def monitor(read, previous=None, cycles=None, pause=lambda: time.sleep(60), report=report_line):
    while cycles is None or cycles > 0:
        current = read()
        if current != previous:
            report(current or "INFO: 磁碟空間已恢復。")
            previous = current
        if cycles is not None:
            cycles -= 1
        if cycles is None or cycles > 0:
            pause()


def main(args):
    mount = args[0]
    if len(args) > 1:
        status_file = args[2] if len(args) > 2 else None
        interval = 15 if status_file else 60
        monitor(lambda: check(mount, status_file), previous=args[1] or None,
                pause=lambda: time.sleep(interval))
    else:
        print(check(mount) or "")


if __name__ == "__main__":
    main(sys.argv[1:])
