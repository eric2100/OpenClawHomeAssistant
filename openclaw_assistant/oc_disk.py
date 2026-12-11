#!/usr/bin/env python3
"""Report low disk space on the persistent state mount, without a Home Assistant token."""

import os
import sys
import time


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


def check(path):
    try:
        return warning(path, os.statvfs(path))
    except OSError:
        return f"WARN: 無法讀取 {path} 的磁碟空間。"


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


if __name__ == "__main__":
    mount = sys.argv[1]
    if len(sys.argv) > 2:
        monitor(lambda: check(mount), previous=sys.argv[2] or None)
    else:
        print(check(mount) or "")
