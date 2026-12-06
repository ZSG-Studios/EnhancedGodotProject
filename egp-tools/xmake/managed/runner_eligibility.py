"""Fail-closed native host admission for the explicit SDK testhost target.

Windows callers must name their scheduled host with EGP_SDK_TEST_EXPECTED_HOST.
The actual computer name and server role come from Windows APIs, not environment
claims. Admission does not start a test, alter host settings or qualify results.
"""
import argparse
import ctypes
import json
import os
import re
import sys


EXPECTED_HOST_ENV = "EGP_SDK_TEST_EXPECTED_HOST"


def is_sdk_test_command(command):
    """Identify this explicit producer's test invocation at the process boundary."""
    if len(command) < 3:
        return False
    basename = lambda value: str(value).replace("\\", "/").rsplit("/", 1)[-1].casefold()
    return (basename(command[0]) in ("dotnet", "dotnet.exe")
            and command[1].casefold() == "test"
            and any(basename(value) in ("godot.sourcegenerators.tests.csproj", "godot.sourcegenerators.tests.dll")
                    for value in command[2:]))


def windows_identity():
    """Return native machine name and NT product type; no subprocess or sockets."""
    from ctypes import wintypes

    class VersionInfo(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("major", wintypes.DWORD),
                    ("minor", wintypes.DWORD), ("build", wintypes.DWORD),
                    ("platform", wintypes.DWORD), ("service_pack", wintypes.WCHAR * 128),
                    ("service_pack_major", wintypes.WORD), ("service_pack_minor", wintypes.WORD),
                    ("suite_mask", wintypes.WORD), ("product_type", wintypes.BYTE),
                    ("reserved", wintypes.BYTE)]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.GetComputerNameW.argtypes = [wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
    kernel.GetComputerNameW.restype = wintypes.BOOL
    name = ctypes.create_unicode_buffer(256)
    size = wintypes.DWORD(len(name))
    if not kernel.GetComputerNameW(name, ctypes.byref(size)):
        raise RuntimeError("Cannot verify Windows computer identity")
    native = ctypes.WinDLL("ntdll")
    native.RtlGetVersion.argtypes = [ctypes.POINTER(VersionInfo)]
    native.RtlGetVersion.restype = wintypes.LONG
    version = VersionInfo()
    version.size = ctypes.sizeof(version)
    if native.RtlGetVersion(ctypes.byref(version)) != 0:
        raise RuntimeError("Cannot verify Windows server product type")
    return {"computer_name": name.value, "product_type": int(version.product_type),
            "major": int(version.major), "minor": int(version.minor), "build": int(version.build)}


def check(platform, expected_host=None):
    """Admit native Linux or an explicitly selected actual Windows server."""
    host = {"linux": "linux", "win32": "windows"}.get(sys.platform)
    if platform != host or host not in ("linux", "windows"):
        raise RuntimeError("SDK source-generator tests require matching native Linux or Windows host/target")
    if host == "linux":
        return {"eligible": True, "platform": "linux", "rule": "native Linux"}
    expected = expected_host if expected_host is not None else os.environ.get(EXPECTED_HOST_ENV)
    if not isinstance(expected, str) or not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?", expected):
        raise RuntimeError("Windows SDK testhost requires explicit " + EXPECTED_HOST_ENV + " bare computer name")
    identity = windows_identity()
    actual = identity.get("computer_name")
    if not isinstance(actual, str) or actual.casefold() != expected.casefold():
        raise RuntimeError("Windows SDK testhost computer identity does not match the expected host")
    if type(identity.get("product_type")) is not int or identity["product_type"] not in (2, 3):
        raise RuntimeError("Windows desktop SDK testhost/socket runs are prohibited; native server product type required")
    return {"eligible": True, "platform": "windows", "expected_host": expected,
            "rule": "explicit matching native Windows server", "observed": identity}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--platform", choices=("linux", "windows"), required=True)
    parser.add_argument("--expected-host")
    args = parser.parse_args()
    try:
        result = check(args.platform, args.expected_host)
    except (OSError, ValueError, RuntimeError) as error:
        print("SDK test runner: " + str(error), file=sys.stderr)
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
