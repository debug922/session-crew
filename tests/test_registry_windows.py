"""The Windows branch of the registry, run here with the platform flag patched and a fake
backend: it never calls os.kill (TerminateProcess there) or ps (absent there)."""
import json
import os
import types
import unittest.mock

from helpers import CWD, CrewCase

import registry

FT = 134000000000000000
UNIX_NS = (FT - registry.FILETIME_UNIX_EPOCH) * 100


class FakeBackend:
    """winproc's three functions over a table {pid: (parent, filetime)}."""
    def __init__(self, table):
        self.table = table
        self.alive = lambda pid: pid in self.table
        self.parent = lambda pid: self.table.get(pid, (0, None))[0]
        self.creation_filetime = lambda pid: self.table.get(pid, (0, None))[1]


class OnWindows(CrewCase):
    def setUp(self):
        super().setUp()
        self.backend = FakeBackend({})
        for target, value in (("registry.WINDOWS", True), ("registry.winproc", self.backend),
                              ("os.kill", unittest.mock.Mock(side_effect=AssertionError("os.kill"))),
                              ("subprocess.run", unittest.mock.Mock(side_effect=AssertionError("ps")))):
            patch = unittest.mock.patch(target, value)
            patch.start()
            self.addCleanup(patch.stop)

    def entry(self, pid, token=FT, field="procStartFt", name="alpha", sid="s1", **extra):
        data = {"pid": pid, "sessionId": sid, "cwd": CWD, "name": name, "status": "idle",
                "updatedAt": 0}
        if token is not None:
            data[field] = token
        data.update(extra)
        with open(os.path.join(self.claude, "sessions", "%s.json" % pid), "w") as f:
            json.dump(data, f)


class Probes(OnWindows):
    def test_alive_parent_and_start_come_from_the_backend(self):
        self.backend.table = {50: (7, FT)}
        self.assertTrue(registry.pid_alive(50))
        self.assertFalse(registry.pid_alive(51))
        self.assertEqual(registry.parent_pid(50), 7)
        self.assertEqual(registry.proc_start(50), str(FT))
        self.assertIsNone(registry.proc_start(51))


class Matching(unittest.TestCase):
    def test_the_decimal_filetime_matches(self):
        for token in (FT, str(FT), " %d " % FT):
            self.assertTrue(registry.filetime_matches(token, FT), token)

    def test_the_same_instant_in_unix_nanoseconds_matches(self):
        self.assertTrue(registry.filetime_matches(str(UNIX_NS), FT))

    def test_anything_else_is_no_match(self):
        for token in (FT + 1, "Tue Nov 10 19:35:21 2026", "", "0x1f", None, "12.5", UNIX_NS + 1):
            self.assertFalse(registry.filetime_matches(token, FT), token)
        self.assertFalse(registry.filetime_matches(FT, None))


class Ancestry(OnWindows):
    def test_the_caller_is_the_first_ancestor_with_a_true_token(self):
        me = os.getpid()
        self.backend.table = {me: (60, 1), 60: (61, 2), 61: (0, FT)}
        self.entry(61)
        self.assertEqual(registry.find_by_ancestry()["pid"], 61)

    def test_a_token_that_does_not_match_is_skipped(self):
        me = os.getpid()
        self.backend.table = {me: (60, 1), 60: (0, FT + 5)}
        self.entry(60)
        self.assertIsNone(registry.find_by_ancestry())

    def test_a_token_in_an_unknown_form_is_never_a_match(self):
        me = os.getpid()
        self.backend.table = {me: (60, 1), 60: (0, FT)}
        self.entry(60, token="Tue Nov 10 19:35:21 2026")
        self.assertIsNone(registry.find_by_ancestry())

    def test_the_posix_field_is_not_a_token_on_windows(self):
        me = os.getpid()
        self.backend.table = {me: (60, 1), 60: (0, FT)}
        self.entry(60, token="Tue Nov 10 19:35:21 2026", field="procStart")
        self.assertIsNone(registry.find_by_ancestry())

    def test_the_walk_ends_when_the_backend_finds_no_parent(self):
        self.backend.table = {os.getpid(): (0, 1)}
        self.assertIsNone(registry.find_by_ancestry())


class Holders(OnWindows):
    def test_a_matching_token_is_verified(self):
        self.backend.table = {70: (1, FT)}
        self.entry(70)
        found = registry.holders("alpha", CWD)
        self.assertEqual([(h["pid"], h["verified"]) for h in found], [(70, True)])

    def test_a_mismatch_is_a_reused_pid_and_skipped(self):
        self.backend.table = {70: (1, FT + 9)}
        self.entry(70)
        self.assertEqual(registry.holders("alpha", CWD), [])

    def test_no_token_at_all_is_unverified(self):
        self.backend.table = {70: (1, FT)}
        self.entry(70, token=None)
        found = registry.holders("alpha", CWD)
        self.assertEqual([(h["pid"], h["verified"]) for h in found], [(70, False)])

    def test_a_dead_pid_is_not_a_holder(self):
        self.entry(70)
        self.assertEqual(registry.holders("alpha", CWD), [])

    def test_find_by_session_id_prefers_the_live_one(self):
        self.backend.table = {71: (1, FT)}
        self.entry(70, sid="s1", updatedAt=9)
        self.entry(71, sid="s1", updatedAt=1)
        self.assertEqual(registry.find_by_session_id("s1")["pid"], 71)
