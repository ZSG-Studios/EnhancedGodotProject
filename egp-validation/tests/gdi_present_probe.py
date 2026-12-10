#!/usr/bin/env python3
"""Windows only: repeat, outside the engine, the GDI calls a software Vulkan driver uses to present.

Mesa's lavapipe presents on Windows by copying each image into a DIB section and calling StretchBlt
from a memory DC to the window DC (src/vulkan/wsi/wsi_common_win32.cpp in Mesa 26.2.8: GetDC,
CreateCompatibleDC, CreateDIBSection, SelectObject at image creation; StretchBlt at present, whose
failure is reported as VK_ERROR_MEMORY_MAP_FAILED). Mesa checks none of the set-up calls, so the
error does not say which one failed. This probe makes the same calls on a small window and prints
one line per call with its result and the Windows error code, plus what session it runs in.

It writes no file and opens no socket. Without --show the window is never shown.
Exit 0: every call worked. Exit 1: a call failed (the lines say which). Exit 2: not Windows.
"""
import argparse
import ctypes
import sys

SRCCOPY, SM_CXSCREEN, SM_CYSCREEN, SM_REMOTESESSION, BITSPIXEL, UOI_FLAGS, UOI_NAME = 0x00CC0020, 0, 1, 0x1000, 12, 1, 2


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--show', action='store_true', help='show the window without activating it (build hosts only)')
    parser.add_argument('--repeats', type=int, default=20, help='number of StretchBlt calls')
    parser.add_argument('--size', type=int, default=64)
    args = parser.parse_args()
    if sys.platform != 'win32':
        print('GDI_PRESENT_PROBE NOT RUN (Windows only)')
        return 2
    from ctypes import wintypes as w
    user = ctypes.WinDLL('user32', use_last_error=True)
    gdi = ctypes.WinDLL('gdi32', use_last_error=True)
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    handle = ctypes.c_void_p
    wndproc_type = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, handle, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t)

    class WNDCLASS(ctypes.Structure):
        _fields_ = [('style', ctypes.c_uint), ('lpfnWndProc', wndproc_type), ('cbClsExtra', ctypes.c_int), ('cbWndExtra', ctypes.c_int),
                    ('hInstance', handle), ('hIcon', handle), ('hCursor', handle), ('hbrBackground', handle),
                    ('lpszMenuName', w.LPCWSTR), ('lpszClassName', w.LPCWSTR)]

    class BITMAPINFOHEADER(ctypes.Structure):
        _fields_ = [('biSize', w.DWORD), ('biWidth', ctypes.c_long), ('biHeight', ctypes.c_long), ('biPlanes', w.WORD), ('biBitCount', w.WORD),
                    ('biCompression', w.DWORD), ('biSizeImage', w.DWORD), ('biXPelsPerMeter', ctypes.c_long), ('biYPelsPerMeter', ctypes.c_long),
                    ('biClrUsed', w.DWORD), ('biClrImportant', w.DWORD)]

    def declare(function, result, *arguments):
        function.restype, function.argtypes = result, arguments
        return function

    def_proc = declare(user.DefWindowProcW, ctypes.c_ssize_t, handle, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t)
    declare(user.GetProcessWindowStation, handle)
    declare(user.GetThreadDesktop, handle, w.DWORD)
    declare(user.GetUserObjectInformationW, w.BOOL, handle, ctypes.c_int, ctypes.c_void_p, w.DWORD, ctypes.POINTER(w.DWORD))
    declare(user.RegisterClassW, w.ATOM, ctypes.POINTER(WNDCLASS))
    declare(user.CreateWindowExW, handle, w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, handle, handle, handle, handle)
    declare(user.ShowWindow, w.BOOL, handle, ctypes.c_int)
    declare(user.GetDC, handle, handle)
    declare(user.ReleaseDC, ctypes.c_int, handle, handle)
    declare(user.DestroyWindow, w.BOOL, handle)
    declare(gdi.CreateCompatibleDC, handle, handle)
    declare(gdi.CreateDIBSection, handle, handle, ctypes.c_void_p, ctypes.c_uint, ctypes.POINTER(ctypes.c_void_p), handle, w.DWORD)
    declare(gdi.SelectObject, handle, handle, handle)
    declare(gdi.GetDeviceCaps, ctypes.c_int, handle, ctypes.c_int)
    declare(gdi.StretchBlt, w.BOOL, handle, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, handle, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, w.DWORD)
    declare(gdi.DeleteObject, w.BOOL, handle)
    declare(gdi.DeleteDC, w.BOOL, handle)
    declare(kernel.GetModuleHandleW, handle, w.LPCWSTR)
    declare(kernel.GetCurrentThreadId, w.DWORD)
    declare(kernel.GetCurrentProcessId, w.DWORD)
    declare(kernel.ProcessIdToSessionId, w.BOOL, w.DWORD, ctypes.POINTER(w.DWORD))

    def name_and_flags(obj):
        buffer, needed = ctypes.create_unicode_buffer(256), w.DWORD()
        name = buffer.value if user.GetUserObjectInformationW(obj, UOI_NAME, buffer, ctypes.sizeof(buffer), ctypes.byref(needed)) else '?'
        flags = (w.DWORD * 3)()
        visible = (flags[2] & 1) if user.GetUserObjectInformationW(obj, UOI_FLAGS, flags, ctypes.sizeof(flags), ctypes.byref(needed)) else '?'
        return name, visible

    failed = []

    def step(label, ok, detail=''):
        error = ctypes.get_last_error()
        print('%s %s%s%s' % ('ok  ' if ok else 'FAIL', label, ' ' + detail if detail else '', '' if ok else ' error=%d' % error), flush=True)
        if not ok:
            failed.append(label)
        return ok

    session = w.DWORD()
    kernel.ProcessIdToSessionId(kernel.GetCurrentProcessId(), ctypes.byref(session))
    station = name_and_flags(user.GetProcessWindowStation())
    desktop = name_and_flags(user.GetThreadDesktop(kernel.GetCurrentThreadId()))
    print('session id=%d station=%s station_visible=%s desktop=%s screen=%dx%d remote=%d shown=%s' % (
        session.value, station[0], station[1], desktop[0], user.GetSystemMetrics(SM_CXSCREEN), user.GetSystemMetrics(SM_CYSCREEN),
        user.GetSystemMetrics(SM_REMOTESESSION), args.show), flush=True)

    proc = wndproc_type(lambda hwnd, message, wparam, lparam: def_proc(hwnd, message, wparam, lparam))
    instance = kernel.GetModuleHandleW(None)
    cls = WNDCLASS(lpfnWndProc=proc, hInstance=instance, lpszClassName='EgpGdiPresentProbe')
    ctypes.set_last_error(0)
    if not step('RegisterClassW', user.RegisterClassW(ctypes.byref(cls))):
        return finish(failed)
    size = args.size
    hwnd = user.CreateWindowExW(0, 'EgpGdiPresentProbe', 'probe', 0x00CF0000, 0, 0, size, size, None, None, instance, None)
    if not step('CreateWindowExW', hwnd):
        return finish(failed)
    if args.show:
        user.ShowWindow(hwnd, 4)  # SW_SHOWNOACTIVATE
    window_dc = user.GetDC(hwnd)
    step('GetDC', window_dc, 'bits_per_pixel=%d' % (gdi.GetDeviceCaps(window_dc, BITSPIXEL) if window_dc else 0))
    memory_dc = gdi.CreateCompatibleDC(window_dc)
    step('CreateCompatibleDC', memory_dc)
    header = BITMAPINFOHEADER(biSize=ctypes.sizeof(BITMAPINFOHEADER), biWidth=size, biHeight=-size, biPlanes=1, biBitCount=32)
    bits = ctypes.c_void_p()
    bitmap = gdi.CreateDIBSection(memory_dc, ctypes.byref(header), 0, ctypes.byref(bits), None, 0)
    step('CreateDIBSection', bitmap and bits.value)
    if bitmap and bits.value:
        ctypes.memset(bits, 0x7F, size * size * 4)
    step('SelectObject', gdi.SelectObject(memory_dc, bitmap))
    good = 0
    for i in range(args.repeats):
        ctypes.set_last_error(0)
        if gdi.StretchBlt(window_dc, 0, 0, size, size, memory_dc, 0, 0, size, size, SRCCOPY):
            good += 1
        elif len(failed) < 4:
            step('StretchBlt call %d' % (i + 1), False)
    step('StretchBlt', good == args.repeats, '%d/%d' % (good, args.repeats))
    gdi.DeleteDC(memory_dc)
    if bitmap:
        gdi.DeleteObject(bitmap)
    if window_dc:
        user.ReleaseDC(hwnd, window_dc)
    user.DestroyWindow(hwnd)
    return finish(failed)


def finish(failed):
    print('GDI_PRESENT_PROBE %s' % ('FAIL (%s)' % ', '.join(dict.fromkeys(failed)) if failed else 'PASS'))
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
