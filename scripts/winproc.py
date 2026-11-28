"""Process facts on Windows through kernel32 (ctypes): whether a pid runs, its parent, its start.

Python's own `os.kill(pid, 0)` is no probe there (any signal but CTRL_C_EVENT and CTRL_BREAK_EVENT
is TerminateProcess, and CTRL_C_EVENT is 0), and there is no `ps`. Importing this module is safe
anywhere: kernel32 is loaded on the first call, which only a Windows run makes.
"""
import ctypes
from ctypes import wintypes

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
STILL_ACTIVE = 259
ERROR_ACCESS_DENIED = 5
TH32CS_SNAPPROCESS = 2
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value
MAX_PID = 0xFFFFFFFF


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD),
                ("th32ProcessID", wintypes.DWORD), ("th32DefaultHeapID", ctypes.c_size_t),
                ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
                ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", ctypes.c_long),
                ("dwFlags", wintypes.DWORD), ("szExeFile", ctypes.c_wchar * 260)]


_kernel32 = None


def _k32():
    """kernel32 with every function's argument and result types spelled out (handles are
    c_void_p: the default int would cut a 64-bit handle)."""
    global _kernel32
    if _kernel32 is None:
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        handle, dword, pointer = ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p
        k.OpenProcess.argtypes, k.OpenProcess.restype = [dword, wintypes.BOOL, dword], handle
        k.CloseHandle.argtypes, k.CloseHandle.restype = [handle], wintypes.BOOL
        k.GetExitCodeProcess.argtypes = [handle, pointer]
        k.GetExitCodeProcess.restype = wintypes.BOOL
        k.GetProcessTimes.argtypes = [handle, pointer, pointer, pointer, pointer]
        k.GetProcessTimes.restype = wintypes.BOOL
        k.CreateToolhelp32Snapshot.argtypes = [dword, dword]
        k.CreateToolhelp32Snapshot.restype = handle
        for fn in (k.Process32FirstW, k.Process32NextW):
            fn.argtypes, fn.restype = [handle, pointer], wintypes.BOOL
        _kernel32 = k
    return _kernel32


def _open(k, pid):
    """(handle or None, last error)."""
    handle = k.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    return (handle, 0) if handle else (None, ctypes.get_last_error())


def alive(pid):
    """True while the process runs. A process we may not open (access denied) is alive too."""
    if type(pid) is not int or not 0 < pid <= MAX_PID:
        return False
    k = _k32()
    handle, error = _open(k, pid)
    if handle is None:
        return error == ERROR_ACCESS_DENIED
    try:
        code = wintypes.DWORD()
        if not k.GetExitCodeProcess(handle, ctypes.byref(code)):
            return True
        return code.value == STILL_ACTIVE
    finally:
        k.CloseHandle(handle)


def parent(pid):
    """The parent pid from a snapshot of the process table, 0 when the pid is not in it."""
    k = _k32()
    snap = k.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if snap is None or snap == INVALID_HANDLE_VALUE:
        return 0
    try:
        entry = PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
        ok = k.Process32FirstW(snap, ctypes.byref(entry))
        while ok:
            if entry.th32ProcessID == pid:
                return entry.th32ParentProcessID
            ok = k.Process32NextW(snap, ctypes.byref(entry))
        return 0
    finally:
        k.CloseHandle(snap)


def creation_filetime(pid):
    """The process creation time as a FILETIME (100 ns ticks since 1601-01-01 UTC), or None."""
    if type(pid) is not int or not 0 < pid <= MAX_PID:
        return None
    k = _k32()
    handle, _ = _open(k, pid)
    if handle is None:
        return None
    try:
        created, spent = wintypes.FILETIME(), [wintypes.FILETIME() for _ in range(3)]
        if not k.GetProcessTimes(handle, ctypes.byref(created), *[ctypes.byref(t) for t in spent]):
            return None
        return (created.dwHighDateTime << 32) | created.dwLowDateTime
    finally:
        k.CloseHandle(handle)
