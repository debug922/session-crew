"""The Claude Code session registry (`<claude>/sessions/<pid>.json`) and who a script is."""
import glob
import json
import os
import subprocess

import config
import winproc

# Tests patch it: on Windows there is no `ps`, and os.kill would signal or kill (see winproc).
WINDOWS = os.name == "nt"
# FILETIME ticks (100 ns, from 1601) between 1601-01-01 and the Unix epoch.
FILETIME_UNIX_EPOCH = 116444736000000000


def sessions_dir():
    return os.path.join(config.claude_dir(), "sessions")


def read_all():
    """Every registry file as a dict, pid as written (it may be junk: see `holders`)."""
    out = []
    for path in glob.glob(os.path.join(sessions_dir(), "*.json")):
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            continue
        if not isinstance(data, dict):
            continue
        out.append(data)
    return out


def pid_alive(pid):
    if WINDOWS:
        return winproc.alive(pid)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    # A zombie still answers signal 0 but is gone for our purposes.
    try:
        stat = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True,
                              text=True, encoding="utf-8", errors="replace",
                              timeout=3).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return True
    return not stat.startswith("Z")


def find_by_session_id(session_id):
    """The registry file of a session: Claude Code can leave two for one id (a stale one under an
    old pid), so the one whose pid is alive wins, and among equals the newest `updatedAt`. With
    none alive the newest still answers (a name is read from it, nothing is signalled)."""
    found = [e for e in read_all() if e.get("sessionId") == session_id]
    live = [e for e in found if type(e.get("pid")) is int and e["pid"] > 1 and pid_alive(e["pid"])]
    pool = live or found
    return max(pool, key=lambda e: e.get("updatedAt") or 0) if pool else None


def parent_pid(pid):
    if WINDOWS:
        return winproc.parent(pid)
    try:
        out = subprocess.run(["ps", "-o", "ppid=", "-p", str(pid)], capture_output=True,
                             text=True, encoding="utf-8", errors="replace",
                             timeout=3).stdout.strip()
        return int(out)
    except (OSError, ValueError, subprocess.SubprocessError):
        return 0


def find_by_ancestry():
    """Walk up the parent pids to the first one with a registry file that is true: its procStart
    must match the process now running under that pid, so a stale file under a reused pid, or one
    that cannot be checked, never counts (the door takes this as proof of who calls)."""
    by_pid = {e["pid"]: e for e in read_all() if type(e.get("pid")) is int}
    pid, seen = os.getpid(), set()
    while pid > 1 and pid not in seen:
        entry = by_pid.get(pid)
        if entry is not None and start_token(entry) and start_matches(entry, pid):
            return entry
        seen.add(pid)
        pid = parent_pid(pid)
    return None


def proc_start(pid):
    """The process start time in UTC, whitespace-normalised (`ps -o lstart=`), or None. On Windows
    the creation FILETIME as a decimal string (no `ps` there)."""
    if WINDOWS:
        ft = winproc.creation_filetime(pid)
        return None if ft is None else str(ft)
    try:
        out = subprocess.run(["ps", "-o", "lstart=", "-p", str(pid)], capture_output=True,
                             text=True, encoding="utf-8", errors="replace", timeout=3,
                             env=dict(os.environ, TZ="UTC")).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    return " ".join(out.split()) or None


def start_token(entry):
    """What the registry file says about when its process started: `procStart` (ps lstart) on
    POSIX, `procStartFt` on Windows. None when the file has none."""
    return entry.get("procStartFt" if WINDOWS else "procStart") or None


def filetime_matches(token, ft):
    """True when the token names the instant `ft`: the same decimal FILETIME, or the same instant
    as nanoseconds since the Unix epoch. Anything else cannot be verified, so it is no match."""
    if ft is None:
        return False
    try:
        value = int(str(token).strip())
    except ValueError:
        return False
    return value in (ft, (ft - FILETIME_UNIX_EPOCH) * 100)


def start_matches(entry, pid):
    """True when the entry's start token is the one of the process now running under its pid."""
    token = start_token(entry)
    if not token:
        return False
    if WINDOWS:
        return filetime_matches(token, winproc.creation_filetime(pid))
    return " ".join(str(token).split()) == proc_start(pid)


def same_project(a, b):
    """True when two session folders are one project's (a worktree is its root's)."""
    return a == b or (isinstance(a, str) and isinstance(b, str)
                      and config.project_root(a) == config.project_root(b))


def holders(name, cwd, own_session_id=None, own_pid=None):
    """Live sessions in this folder called `name`, other than the caller's own.

    Each is the registry dict plus `verified`: True when its start token (`procStart`, on Windows
    `procStartFt`) matches the process now running under that pid, False when the file has none. A mismatch means the pid was
    reused and the session is gone: it is not returned.
    """
    out = []
    for e in read_all():
        pid = e.get("pid")
        if type(pid) is not int or pid <= 1:
            continue
        if e.get("name") != name or not same_project(e.get("cwd"), cwd):
            continue
        if own_session_id and e.get("sessionId") == own_session_id:
            continue
        if pid == os.getpid() or pid == own_pid or not pid_alive(pid):
            continue
        if start_token(e):
            if not start_matches(e, pid):
                continue
            e = dict(e, verified=True)
        else:
            e = dict(e, verified=False)
        out.append(e)
    return out


class Identity:
    def __init__(self, name=None, session_id=None, cwd=None, pid=None, entrypoint=None):
        self.name, self.session_id, self.cwd, self.pid = name, session_id, cwd, pid
        self.entrypoint = entrypoint

    @property
    def sid8(self):
        return (self.session_id or "00000000")[:8]

    @property
    def handoff_name(self):
        """The name handoffs are filed under: the session's, or `unnamed-<sid8>`."""
        return config.safe_name(self.name) if self.name else "unnamed-" + self.sid8


def from_event(event):
    """Identity inside a hook: the registry file whose sessionId equals the event's."""
    sid = event.get("session_id")
    entry = find_by_session_id(sid) if sid else None
    entry = entry or {}
    return Identity(entry.get("name") or None, sid or entry.get("sessionId"),
                    event.get("cwd") or entry.get("cwd") or os.getcwd(), entry.get("pid"),
                    entry.get("entrypoint"))


def from_command_line(name=None, session_id=None, cwd=None):
    entry = find_by_session_id(session_id) if session_id else find_by_ancestry()
    entry = entry or {}
    return Identity(name or entry.get("name") or None,
                    session_id or entry.get("sessionId"),
                    cwd or entry.get("cwd") or os.getcwd(), entry.get("pid"),
                    entry.get("entrypoint"))
