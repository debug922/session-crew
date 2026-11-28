---
name: doctor
description: Print what session-crew sees on this machine (platform, Python, the session registry, the project folder), to paste into an issue.
disable-model-invocation: true
---

# /doctor

Run the script and show the maintainer what it prints:

```
python3 -I "${CLAUDE_PLUGIN_ROOT}/scripts/crew.py" doctor
```

(Under Copilot add `--cwd DIR`.) It only reads: the platform and Python, whether this session was
found in Claude Code's registry and whether its start token matched, and the project and
transcript folders. It prints no prompt, no token and no socket path.

Then tell the maintainer to share the whole output, for example in an issue on
https://github.com/debug922/session-crew/issues, and nothing else: do not guess at a cause. Say
that the paths in it hold the computer's user name and the session's name, which an issue makes
public: they may replace them with a placeholder before posting.
