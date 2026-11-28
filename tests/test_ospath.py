"""The guard's path comparisons on Windows, run here with the platform flag patched."""
import os
import unittest.mock

from helpers import CrewCase

import protect
import shapes

CLAUDE = "C:\\Users\\Bob\\.claude"
HOME = "C:\\Users\\Bob\\.session-crew"
PLUGIN = CLAUDE + "\\plugins\\cache\\debug922\\session-crew\\0.3.0"


class OnWindows(CrewCase):
    def setUp(self):
        super().setUp()
        for target, value in (("registry.WINDOWS", True),):
            patch = unittest.mock.patch(target, value)
            patch.start()
            self.addCleanup(patch.stop)
        patch = unittest.mock.patch.dict(os.environ, {
            "CLAUDE_CONFIG_DIR": CLAUDE, "SESSION_CREW_HOME": HOME})
        patch.start()
        self.addCleanup(patch.stop)


class Expand(OnWindows):
    def test_a_git_bash_drive_word_is_a_windows_path(self):
        for word in ("/c/Users/Bob/x.txt", "/C/Users/Bob/x.txt", "C:/Users/Bob/x.txt",
                     "C:\\Users\\Bob\\x.txt", "C:\\Users\\Bob\\..\\Bob\\x.txt"):
            self.assertEqual(protect.expand(word, "D:\\work"), "C:\\Users\\Bob\\x.txt", word)

    def test_a_relative_word_joins_the_cwd_in_either_spelling(self):
        self.assertEqual(protect.expand("a/b", "/d/work"), "D:\\work\\a\\b")
        self.assertEqual(protect.expand("..\\a", "D:\\work\\sub"), "D:\\work\\a")

    def test_a_bare_drive_word(self):
        self.assertEqual(protect.expand("/c", "D:\\w"), "C:\\")

    def test_the_variables_are_put_in(self):
        self.assertEqual(protect.expand("$CLAUDE_CONFIG_DIR/sessions/1.json", "D:\\w"),
                         CLAUDE + "\\sessions\\1.json")


class Under(OnWindows):
    def test_case_and_slashes_do_not_matter(self):
        self.assertTrue(protect.under("c:\\users\\bob\\.CLAUDE\\sessions\\1.json", CLAUDE))
        self.assertTrue(protect.under("C:/Users/Bob/.claude", CLAUDE))
        self.assertTrue(protect.under("/c/Users/Bob/.claude/x", CLAUDE))

    def test_a_sibling_with_the_same_prefix_is_not_under(self):
        self.assertFalse(protect.under("C:\\Users\\Bob\\.claude-other\\x", CLAUDE))
        self.assertFalse(protect.under("D:\\Users\\Bob\\.claude\\x", CLAUDE))


class Registry(OnWindows):
    def test_the_sessions_folder_in_any_spelling(self):
        for path in ("C:\\Users\\Bob\\.claude\\sessions\\1.json", "/c/users/bob/.Claude/Sessions/1.json",
                     "c:/Users/Bob/.claude/sessions", "C:\\Users\\Bob\\.claude\\sessions\\sub\\x"):
            self.assertTrue(protect.in_sessions(protect.expand(path, "D:\\w")), path)

    def test_the_literal_matches_another_folder_with_backslashes(self):
        self.assertTrue(protect.in_sessions("E:\\other\\.claude\\sessions\\1.json"))
        self.assertTrue(protect.in_sessions("E:\\other\\.CLAUDE\\SESSIONS"))
        self.assertFalse(protect.in_sessions("E:\\other\\.claude\\sessions-old\\1.json"))
        self.assertFalse(protect.in_sessions("C:\\Users\\Bob\\.claude\\settings.json"))

    def test_the_crew_home_in_any_spelling_and_the_literal(self):
        for path in ("C:\\Users\\Bob\\.session-crew\\a\\project.json", "/c/users/bob/.SESSION-CREW/x",
                     "E:\\elsewhere\\.session-crew\\x"):
            self.assertTrue(protect.in_crew_home(protect.expand(path, "D:\\w")), path)
        self.assertFalse(protect.in_crew_home("C:\\Users\\Bob\\.session-crew-old\\x"))

    def test_the_tools_exemption_reads_the_parts_under_the_home(self):
        self.assertTrue(protect.exempt_for_tools("C:\\Users\\Bob\\.session-crew\\slug\\drafts\\d.json"))
        self.assertTrue(protect.exempt_for_tools("c:/users/bob/.session-crew/slug/alpha/h.md"))
        self.assertFalse(protect.exempt_for_tools("C:\\Users\\Bob\\.session-crew\\slug\\project.json"))

    def test_a_shell_line_is_judged_with_the_same_rules(self):
        verdict = protect.registry_verdict([["cp", "x", "/c/Users/Bob/.claude/sessions/9.json"]],
                                           "D:\\w")
        self.assertEqual(verdict.kind, "deny")


class Plugin(OnWindows):
    def test_under_is_case_and_slash_insensitive(self):
        self.assertTrue(shapes._under("c:/users/bob/.claude/plugins/cache/debug922/session-crew/0.3.0/x",
                                      {PLUGIN}))
        self.assertFalse(shapes._under("C:\\Users\\Bob\\.claude\\plugins\\cache\\debug922\\other", {PLUGIN}))

    def test_a_word_naming_the_plugin(self):
        folders = {PLUGIN}
        for word in ("/c/Users/Bob/.claude/plugins/cache/debug922/session-crew/0.3.0/scripts/crew.py",
                     "C:/USERS/bob/.claude/plugins/cache/debug922/session-crew/0.3.0",
                     "session-crew\\0.3.0\\scripts"):
            cwd = "C:\\Users\\Bob\\.claude\\plugins\\cache\\debug922"
            self.assertTrue(shapes.names_plugin([word], cwd, folders), word)

    def test_an_unrelated_word_does_not(self):
        self.assertFalse(shapes.names_plugin(["notes.txt"], "C:\\work", {PLUGIN}))
