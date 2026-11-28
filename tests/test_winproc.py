"""winproc against the real kernel32 (skipped off Windows), and its logic against a fake one."""
import ctypes
import os
import subprocess
import sys
import time
import unittest
import unittest.mock

from helpers import CrewCase

import winproc

FT_UNIX_EPOCH = 116444736000000000


@unittest.skipUnless(os.name == "nt", "needs Windows")
class RealBackend(unittest.TestCase):
    def test_this_process_is_alive(self):
        self.assertTrue(winproc.alive(os.getpid()))

    def test_the_parent_is_the_one_the_os_reports(self):
        self.assertEqual(winproc.parent(os.getpid()), os.getppid())

    def test_the_creation_time_is_recent(self):
        ft = winproc.creation_filetime(os.getpid())
        now = int(time.time() * 10_000_000) + FT_UNIX_EPOCH
        self.assertLess(abs(now - ft), 10 * 60 * 10_000_000)

    def test_a_finished_child_is_not_alive(self):
        child = subprocess.Popen([sys.executable, "-c", "pass"])
        child.wait()
        self.assertFalse(winproc.alive(child.pid))

    def test_junk_pids(self):
        self.assertFalse(winproc.alive(0))
        self.assertFalse(winproc.alive(-4))
        self.assertIsNone(winproc.creation_filetime(0))


class FakeKernel32:
    """Just enough of kernel32 for winproc's logic: a process table and a log of open handles."""
    def __init__(self, table, denied=(), exit_codes=None):
        self.table, self.denied, self.exit_codes = table, set(denied), exit_codes or {}
        self.open, self.last_error, self.walk = {}, 0, []

    def OpenProcess(self, access, inherit, pid):
        if pid in self.denied:
            self.last_error = 5
            return None
        if pid not in self.table:
            self.last_error = 87
            return None
        handle = 1000 + pid
        self.open[handle] = pid
        return handle

    def CloseHandle(self, handle):
        self.open.pop(handle, None)
        return True

    def GetExitCodeProcess(self, handle, ref):
        ref._obj.value = self.exit_codes.get(self.open[handle], winproc.STILL_ACTIVE)
        return True

    def GetProcessTimes(self, handle, created, *rest):
        ft = self.table[self.open[handle]][1]
        created._obj.dwHighDateTime, created._obj.dwLowDateTime = ft >> 32, ft & 0xFFFFFFFF
        return True

    def CreateToolhelp32Snapshot(self, flags, pid):
        self.walk = sorted(self.table)
        self.open[77] = -1
        return 77

    def _fill(self, ref):
        entry = ref._obj
        entry.th32ProcessID = self.walk[0]
        entry.th32ParentProcessID = self.table[self.walk[0]][0]
        self.walk.pop(0)

    def Process32FirstW(self, snap, ref):
        self._fill(ref)
        return True

    def Process32NextW(self, snap, ref):
        if not self.walk:
            return False
        self._fill(ref)
        return True


class WithFakeKernel32(CrewCase):
    def kernel(self, **kw):
        fake = FakeKernel32(**kw)
        patch = unittest.mock.patch.multiple(
            winproc, _k32=lambda: fake,
            ctypes=unittest.mock.Mock(wraps=ctypes, get_last_error=lambda: fake.last_error))
        patch.start()
        self.addCleanup(patch.stop)
        return fake

    def test_alive_follows_the_exit_code_and_closes_the_handle(self):
        fake = self.kernel(table={5: (1, 10), 6: (1, 10)}, exit_codes={6: 0})
        self.assertTrue(winproc.alive(5))
        self.assertFalse(winproc.alive(6))
        self.assertFalse(winproc.alive(99))
        self.assertEqual(fake.open, {})

    def test_access_denied_counts_as_alive(self):
        self.kernel(table={}, denied=[8])
        self.assertTrue(winproc.alive(8))

    def test_parent_walks_the_snapshot_and_closes_it(self):
        fake = self.kernel(table={5: (3, 10), 9: (5, 11), 12: (9, 12)})
        self.assertEqual(winproc.parent(12), 9)
        self.assertEqual(winproc.parent(5), 3)
        self.assertEqual(winproc.parent(404), 0)
        self.assertEqual(fake.open, {})

    def test_creation_filetime(self):
        fake = self.kernel(table={5: (3, (7 << 32) | 9)})
        self.assertEqual(winproc.creation_filetime(5), (7 << 32) | 9)
        self.assertIsNone(winproc.creation_filetime(6))
        self.assertEqual(fake.open, {})
