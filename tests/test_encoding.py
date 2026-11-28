"""Every text read of a child's output is UTF-8, and the entry point reads and writes UTF-8."""
import io
import subprocess
import unittest.mock

from helpers import CrewCase

import checks
import crew
import door
import gitrun
import pushdest
import registry
import size

LONG_DASH = chr(0x2014)


def done(stdout="", returncode=0):
    return subprocess.CompletedProcess([], returncode, stdout, "")


class ChildOutput(CrewCase):
    def assertUtf8(self, run):
        self.assertTrue(run.called)
        for call in run.call_args_list:
            self.assertEqual(call.kwargs.get("encoding"), "utf-8", call)
            self.assertEqual(call.kwargs.get("errors"), "replace", call)

    def test_the_git_runner(self):
        with unittest.mock.patch("subprocess.run", return_value=done("x\n")) as run:
            self.assertEqual(gitrun.git("/r", "log"), "x")
        self.assertUtf8(run)

    def test_the_door_reads_commit_messages_as_utf8(self):
        log = "abc1234\x00fix %s it\n\x01" % LONG_DASH
        with unittest.mock.patch("subprocess.run", return_value=done(log)) as run:
            faults = door.message_faults("/r", "a..b", {"forbid": [LONG_DASH]})
        self.assertUtf8(run)
        self.assertEqual(len(faults), 1)

    def test_checks(self):
        with unittest.mock.patch("subprocess.run", return_value=done()) as run:
            checks.run(["true"], "/", {})
        self.assertUtf8(run)

    def test_the_status_command(self):
        cfg = {"unattended": {"status_command": ["x"], "active_pattern": "on"}}
        with unittest.mock.patch("subprocess.run", return_value=done("on")) as run:
            self.assertTrue(size.unattended_active(cfg))
        self.assertUtf8(run)

    def test_push_destination_config(self):
        with unittest.mock.patch("subprocess.run", return_value=done("a\n")) as run:
            pushdest.config("/r", "--get", "k")
            pushdest.default_remote("/r")
        self.assertUtf8(run)

    def test_ps(self):
        with unittest.mock.patch("subprocess.run", return_value=done("1\n")) as run:
            registry.parent_pid(5)
            registry.proc_start(5)
        self.assertUtf8(run)


class Streams(CrewCase):
    def test_streams_are_reconfigured(self):
        fakes = [unittest.mock.Mock() for _ in range(3)]
        with unittest.mock.patch("sys.stdin", fakes[0]), unittest.mock.patch("sys.stdout", fakes[1]), \
                unittest.mock.patch("sys.stderr", fakes[2]):
            crew.utf8_streams()
        fakes[0].reconfigure.assert_called_once_with(encoding="utf-8", errors="strict")
        fakes[1].reconfigure.assert_called_once_with(encoding="utf-8", errors="replace")
        fakes[2].reconfigure.assert_called_once_with(encoding="utf-8", errors="replace")

    def test_a_stream_without_reconfigure_is_left_alone(self):
        with unittest.mock.patch("sys.stdin", io.StringIO()), unittest.mock.patch("sys.stdout", io.StringIO()), \
                unittest.mock.patch("sys.stderr", io.StringIO()):
            crew.utf8_streams()
