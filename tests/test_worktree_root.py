"""A session in `<root>/.claude/worktrees/<x>` belongs to the project of `<root>`: handoffs and
project.json are shared; the transcripts stay under Claude Code's slug of the real folder."""
import json
import os

from helpers import CWD, CrewCase, SLUG

import unittest.mock

import config
import handoff
import registry
import size

WT = CWD + "/.claude/worktrees/feat-x"


class ProjectRoot(CrewCase):
    def test_a_worktree_and_anything_below_it_map_to_the_root(self):
        for cwd in (WT, WT + "/src/deep", WT + "/", CWD + "/.claude/worktrees/a.b"):
            self.assertEqual(config.project_root(cwd), CWD, cwd)

    def test_other_folders_are_untouched(self):
        for cwd in (CWD, CWD + "/.claude", CWD + "/.claude/worktrees", CWD + "/.claude/worktrees/",
                    CWD + "/.claude/other/x", CWD + "/claude/worktrees/x", "/", ""):
            self.assertEqual(config.project_root(cwd), cwd, cwd)

    def test_windows_spelling(self):
        self.assertEqual(config.project_root("C:\\p\\.claude\\worktrees\\x\\src"), "C:\\p")

    def test_a_root_directly_under_the_filesystem_root(self):
        self.assertEqual(config.project_root("/.claude/worktrees/x"), "/")

    def test_the_project_dir_is_the_roots(self):
        self.assertEqual(config.project_dir(WT), config.project_dir(CWD))
        self.assertEqual(config.project_file(WT + "/a"), config.project_file(CWD))

    def test_the_slug_itself_is_unchanged(self):
        self.assertEqual(config.slug(WT), "-work-proj--claude-worktrees-feat-x")

    def test_the_transcripts_keep_the_slug_of_the_real_folder(self):
        self.assertEqual(config.transcript_dirs(WT),
                         [os.path.join(self.claude, "projects", "-work-proj--claude-worktrees-feat-x")])
        self.assertEqual(config.transcript_dirs(CWD), [os.path.join(self.claude, "projects", SLUG)])

    def test_load_project_reads_the_roots_file(self):
        self.project(warn_mb=123)
        self.assertEqual(config.load_project(WT)["warn_mb"], 123)

    def test_locate_finds_the_root(self):
        self.project()
        self.assertEqual(config.locate(WT + "/src"), CWD)


class Shared(CrewCase):
    def test_a_handoff_saved_in_a_worktree_is_found_from_the_root_and_back(self):
        self.pending("alpha", cwd=WT)
        self.assertIsNotNone(handoff.latest_pending(CWD, "alpha"))
        self.assertIsNotNone(handoff.latest_pending(WT + "/x", "alpha"))

    def test_the_size_hook_reads_the_transcript_of_the_real_cwd_and_the_roots_project(self):
        self.project(warn_mb=1, tell_user_mb=5)
        folder = os.path.join(self.claude, "projects", "-work-proj--claude-worktrees-feat-x")
        os.makedirs(folder)
        path = os.path.join(folder, "s1.jsonl")
        with open(path, "wb") as f:
            f.truncate(2 * 1024 * 1024)
        with open(os.path.join(self.claude, "sessions", "9.json"), "w") as f:
            json.dump({"pid": 9, "sessionId": "s1", "cwd": WT, "name": "alpha"}, f)
        _, out, _ = self.call(size.hook, {"session_id": "s1", "cwd": WT, "transcript_path": path,
                                          "prompt": "x"})
        self.assertIn("2 MB", out["hookSpecificOutput"]["additionalContext"])

    def test_holders_compare_the_project_not_the_exact_folder(self):
        self.session(os.getpid() + 7, "old", "alpha", cwd=WT, started=None)
        with unittest.mock.patch("registry.pid_alive", return_value=True):
            found = registry.holders("alpha", CWD + "/.claude/worktrees/other")
            self.assertEqual(len(found), 1)
            self.assertEqual(registry.holders("alpha", "/elsewhere"), [])
