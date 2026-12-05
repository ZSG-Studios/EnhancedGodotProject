#!/usr/bin/env python3
"""Validate a coordinator-approved runtime-helper lease inherited by xmake.

No lock removal, process termination, sockets or shell/tool dependencies.
"""
import argparse
import json
import os
from pathlib import Path
import sys


def parents():
    if os.name != "nt":
        result = {}
        for process in Path("/proc").iterdir():
            if process.name.isdecimal():
                try:
                    text = (process / "stat").read_text()
                    result[int(process.name)] = int(text[text.rfind(")") + 2:].split()[1])
                except (OSError, ValueError, IndexError):
                    continue
        return result
    import ctypes
    from ctypes import wintypes
    class Entry(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("usage", wintypes.DWORD), ("pid", wintypes.DWORD),
                    ("heap", ctypes.c_size_t), ("module", wintypes.DWORD), ("threads", wintypes.DWORD),
                    ("parent", wintypes.DWORD), ("priority", wintypes.LONG), ("flags", wintypes.DWORD),
                    ("exe", wintypes.WCHAR * 260)]
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    kernel.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(Entry)]
    kernel.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(Entry)]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    snapshot = kernel.CreateToolhelp32Snapshot(2, 0)
    if snapshot == ctypes.c_void_p(-1).value:
        raise RuntimeError("Cannot inspect lease-owner ancestry")
    result = {}
    try:
        entry = Entry()
        entry.size = ctypes.sizeof(entry)
        ok = kernel.Process32FirstW(snapshot, ctypes.byref(entry))
        while ok:
            result[entry.pid] = entry.parent
            ok = kernel.Process32NextW(snapshot, ctypes.byref(entry))
    finally:
        kernel.CloseHandle(snapshot)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--pid", type=int, required=True)
    parser.add_argument("--token", required=True)
    parser.add_argument("--caller", type=int, required=True)
    args = parser.parse_args()
    root = args.data_root.resolve()
    if not args.data_root.is_absolute() or root.name != ".egp-data":
        raise RuntimeError("Lease data root must be an absolute .egp-data directory")
    cache = root / "cache/xmake"
    marker = json.loads((cache / "runtime-consumer.lease.json").read_text())
    if marker.get("schema") != 1 or marker.get("parent_pid") != args.pid or marker.get("token") != args.token:
        raise RuntimeError("Invalid inherited managed-lease marker/token/owner")
    if Path(marker.get("lock_path", "")).resolve() != (cache / "runtime-consumer.lock").resolve():
        raise RuntimeError("Inherited lease refers to another generated root or lock")
    tree = parents()
    current = os.getpid()
    ancestors = set()
    while current and current not in ancestors:
        ancestors.add(current)
        current = tree.get(current, 0)
    if args.caller not in ancestors or args.pid not in ancestors or args.pid == args.caller:
        raise RuntimeError("Managed lease owner must be a live ancestor of the child xmake")
    print("Validated runtime-helper lease inheritance")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError) as error:
        print(f"managed lease: {error}", file=sys.stderr)
        sys.exit(1)
