"""The Claude desktop app has no `/clear` that this plugin may count on: its messages say a new
session in the same folder and `/migrate <name>`."""
import json
import os

from helpers import CWD, CrewCase, MB

import messages
import migrate
import registry
import size


def entry(pid, sid, entrypoint, name="alpha"):
    return {"pid": pid, "sessionId": sid, "cwd": CWD, "name": name, "entrypoint": entrypoint,
            "nameSource": "user", "updatedAt": 0}


class Entrypoint(CrewCase):
    def write(self, **kw):
        with open(os.path.join(self.claude, "sessions", "%s.json" % kw["pid"]), "w") as f:
            json.dump(entry(**kw), f)

    def test_identity_carries_the_entrypoint_from_the_registry(self):
        self.write(pid=os.getpid(), sid="s1", entrypoint="claude-desktop")
        self.assertEqual(registry.from_event({"session_id": "s1", "cwd": CWD}).entrypoint,
                         "claude-desktop")
        self.assertEqual(registry.from_command_line(session_id="s1").entrypoint, "claude-desktop")

    def test_no_entrypoint_is_none(self):
        self.assertIsNone(registry.from_event({"session_id": "nobody", "cwd": CWD}).entrypoint)

    def test_which_entrypoints_are_the_desktop(self):
        for value in ("claude-desktop", "claude-desktop-3p"):
            self.assertTrue(messages.is_desktop(value), value)
        for value in ("cli", "claude-vscode", None, "", 5):
            self.assertFalse(messages.is_desktop(value), value)


class Messages(CrewCase):
    def test_every_message_that_says_clear_has_a_desktop_variant(self):
        for lang in ("it", "en"):
            for key in ("pending", "big", "night"):
                plain = messages.user(lang, key, mb="500", name="alpha")
                desk = messages.user(lang, key, desktop=True, mb="500", name="alpha")
                self.assertIn("/clear", plain, (lang, key))
                self.assertNotIn("/clear", desk, (lang, key))
                self.assertIn("/migrate alpha", desk, (lang, key))
        for key in ("pending", "night"):
            self.assertIn("/clear", messages.ctx(key, mb="500", name="alpha"))
            desk = messages.ctx(key, desktop=True, mb="500", name="alpha")
            self.assertNotIn("/clear", desk)
            self.assertIn("/migrate alpha", desk)

    def test_a_message_without_a_variant_is_the_same(self):
        self.assertEqual(messages.user("en", "mode", desktop=True, mode="plan"),
                         messages.user("en", "mode", mode="plan"))
        self.assertEqual(messages.ctx("warn", desktop=True, mb="1"), messages.ctx("warn", mb="1"))


class Hook(CrewCase):
    def setUp(self):
        super().setUp()
        self.project(lang="en")
        self.pending("alpha", sid="s1xxxxxx")

    def hook(self, entrypoint, mb):
        data = entry(os.getpid(), "s1xxxxxx", entrypoint)
        with open(os.path.join(self.claude, "sessions", "%s.json" % os.getpid()), "w") as f:
            json.dump(data, f)
        path = self.transcript("s1xxxxxx", mb=mb)
        _, out, _ = self.call(size.hook, {"session_id": "s1xxxxxx", "cwd": CWD,
                                          "transcript_path": path, "prompt": "x"})
        return out

    def test_the_desktop_gets_a_new_session_and_the_name(self):
        out = self.hook("claude-desktop", 900)
        self.assertIn("/migrate alpha", out["systemMessage"])
        self.assertNotIn("/clear", out["systemMessage"])
        self.assertNotIn("/clear", out["hookSpecificOutput"]["additionalContext"])

    def test_the_cli_keeps_clear(self):
        out = self.hook("cli", 900)
        self.assertIn("/clear", out["systemMessage"])
        self.assertIn("/clear", out["hookSpecificOutput"]["additionalContext"])

    def test_an_unnamed_desktop_session_uses_its_handoff_name(self):
        with open(os.path.join(self.claude, "sessions", "%s.json" % os.getpid()), "w") as f:
            json.dump(dict(entry(os.getpid(), "s2yyyyyy", "claude-desktop"), name=None), f)
        self.pending("unnamed-s2yyyyyy", sid="s2yyyyyy")
        path = self.transcript("s2yyyyyy", mb=500)
        _, out, _ = self.call(size.hook, {"session_id": "s2yyyyyy", "cwd": CWD,
                                          "transcript_path": path, "prompt": "x"})
        self.assertIn("/migrate unnamed-s2yyyyyy", out["systemMessage"])

    def test_the_size_command_reads_the_entrypoint_too(self):
        data = entry(os.getpid(), "s1xxxxxx", "claude-desktop")
        with open(os.path.join(self.claude, "sessions", "%s.json" % os.getpid()), "w") as f:
            json.dump(data, f)
        _, _, raw = self.call(size.run_command, registry.from_command_line(session_id="s1xxxxxx"),
                              self.transcript("s1xxxxxx", mb=900))
        self.assertIn("/migrate alpha", raw)
        self.assertNotIn("/clear", raw)
