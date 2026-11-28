import json
import os
import subprocess
import sys
import unittest.mock

from helpers import CWD, ROOT, CrewCase

import crew
import doctor
import registry
from test_registry_windows import FT, FakeBackend

SECRET = "/tmp/secret.sock"
SID = "sid-7f3a9c0e-never-printed"


class Doctor(CrewCase):
    def entry(self, pid, **extra):
        data = {"pid": pid, "sessionId": SID, "cwd": CWD, "name": "alpha", "status": "idle",
                "entrypoint": "claude-vscode", "kind": "interactive", "pidDomain": "host",
                "messagingSocketPath": SECRET, "prompt": "TOP SECRET PROMPT", "updatedAt": 0}
        data.update(extra)
        with open(os.path.join(self.claude, "sessions", "%s.json" % pid), "w") as f:
            json.dump(data, f)

    def report(self, cwd=CWD):
        _, _, raw = self.call(doctor.run, cwd)
        return raw

    def test_a_matched_caller_is_described_and_nothing_else_leaks(self):
        self.entry(os.getppid(), procStart=registry.proc_start(os.getppid()))
        raw = self.report()
        self.assertIn("caller: pid %d" % os.getppid(), raw)
        self.assertIn("entrypoint: claude-vscode", raw)
        self.assertIn("pidDomain: host", raw)
        self.assertIn("matched: True", raw)
        self.assertIn("token fields: procStart", raw)
        for hidden in (SECRET, "TOP SECRET", "messagingSocketPath", "registry value", "sessionId", SID):
            self.assertNotIn(hidden, raw)

    def test_a_mismatch_prints_both_values(self):
        self.entry(os.getppid(), procStart="Mon Jan  1 00:00:00 2001")
        raw = self.report()
        self.assertIn("candidate (not matched)", raw)
        self.assertIn("matched: False", raw)
        self.assertIn("registry value: Mon Jan  1 00:00:00 2001", raw)
        self.assertIn("computed value: " + registry.proc_start(os.getppid()), raw)

    def test_no_caller(self):
        self.assertIn("caller: not found", self.report())

    def test_a_file_without_a_token(self):
        self.entry(os.getppid())
        raw = self.report()
        self.assertIn("token fields: none", raw)
        self.assertIn("matched: False", raw)

    def test_the_project_and_transcript_slugs_differ_inside_a_worktree(self):
        self.project()
        raw = self.report(CWD + "/.claude/worktrees/x")
        self.assertIn("project slug: -work-proj\n", raw)
        self.assertIn("transcript slug: -work-proj--claude-worktrees-x", raw)
        self.assertIn("project.json exists: True", raw)

    def test_the_platform_section(self):
        raw = self.report()
        self.assertIn("sys.platform=" + sys.platform, raw)
        self.assertIn("os.name=" + os.name, raw)
        self.assertIn(sys.executable, raw)
        self.assertIn("stdout encoding:", raw)
        self.assertIn("sessions folder exists: True", raw)

    def test_on_windows_the_mismatch_shows_the_unix_ns_form_and_never_calls_ps(self):
        me = os.getpid()
        backend = FakeBackend({me: (60, 1), 60: (0, FT)})
        self.entry(60, procStartFt=str(FT + 1))
        with unittest.mock.patch("registry.WINDOWS", True), unittest.mock.patch("registry.winproc", backend), \
                unittest.mock.patch("os.kill", side_effect=AssertionError), \
                unittest.mock.patch("subprocess.run", side_effect=AssertionError):
            raw = self.report()
        self.assertIn("token fields: procStartFt", raw)
        self.assertIn("registry value: %d" % (FT + 1), raw)
        self.assertIn("computed value: %d" % FT, raw)
        self.assertIn("computed as unix ns: %d" % ((FT - registry.FILETIME_UNIX_EPOCH) * 100), raw)

    def test_a_broken_backend_is_reported_not_raised(self):
        with unittest.mock.patch("registry.pid_alive", side_effect=OSError("boom")):
            self.assertIn("probe failed: OSError('boom')", self.report())

    def test_the_command_runs(self):
        env = dict(os.environ, SESSION_CREW_HOME=self.crew_home, CLAUDE_CONFIG_DIR=self.claude)
        out = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "scripts", "crew.py"), "doctor",
                              "--cwd", CWD], capture_output=True, text=True, env=env)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("session-crew doctor", out.stdout)
        self.assertTrue(crew.parser().parse_args(["doctor"]).cmd == "doctor")
