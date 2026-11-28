"""`crew.py doctor`: what this machine and this session look like to session-crew, for a tester to
paste back. Read-only. It prints names, ids and a few fixed fields of the caller's registry file:
never a prompt, a token (except the two start values of a mismatch), the messaging socket or
anything from an environment file."""
import os
import sys

import config
import registry

WIDTH = 80
HOPS = 12


def clip(value):
    text = str(value)
    return text if len(text) <= WIDTH else text[:WIDTH] + "..."


def show(label, value):
    print("%s: %s" % (label, clip(value)))


def platform_lines():
    show("platform", "sys.platform=%s os.name=%s windows-branch=%s"
         % (sys.platform, os.name, registry.WINDOWS))
    show("python", "%s at %s" % (sys.version.split()[0], sys.executable))
    show("stdout encoding", getattr(sys.stdout, "encoding", None))
    claude = config.claude_dir()
    show("claude dir", claude)
    show("sessions folder exists", os.path.isdir(registry.sessions_dir()))


def probe_lines():
    """The process backend against this very process: a wrong answer shows here."""
    me = os.getpid()
    try:
        show("probe alive(own pid)", registry.pid_alive(me))
        show("probe parent(own pid)", "%s (os.getppid() says %s)" % (registry.parent_pid(me), os.getppid()))
        show("probe start token(own pid)", registry.proc_start(me))
    except Exception as exc:  # noqa: BLE001  a broken backend is exactly what this reports
        show("probe failed", repr(exc))


def ancestry():
    """[(pid, registry entry or None)] from this process upwards."""
    by_pid = {e["pid"]: e for e in registry.read_all() if type(e.get("pid")) is int}
    pid, seen, chain = os.getpid(), set(), []
    while pid > 1 and pid not in seen and len(chain) < HOPS:
        chain.append((pid, by_pid.get(pid)))
        seen.add(pid)
        pid = registry.parent_pid(pid)
    return chain


def token_fields(entry):
    return [f for f in ("procStart", "procStartFt") if entry.get(f)] or ["none"]


def caller_lines(chain):
    show("ancestry", " -> ".join("%s%s" % (pid, "*" if e else "") for pid, e in chain)
         + "  (* has a registry file)")
    withfile = [(pid, e) for pid, e in chain if e]
    if not withfile:
        show("caller", "not found: no ancestor has a registry file")
        return
    for pid, entry in withfile:
        matched = bool(registry.start_token(entry)) and registry.start_matches(entry, pid)
        show("caller" if matched else "candidate (not matched)", "pid %s" % pid)
        for field in ("name", "entrypoint", "kind", "pidDomain"):
            show("  " + field, entry.get(field))
        show("  token fields", ", ".join(token_fields(entry)))
        show("  matched", matched)
        if not matched and registry.start_token(entry):
            show("  registry value", registry.start_token(entry))
            live = registry.proc_start(pid)
            show("  computed value", live)
            if registry.WINDOWS and live and live.isdigit():
                show("  computed as unix ns", (int(live) - registry.FILETIME_UNIX_EPOCH) * 100)
        if matched:
            return


def project_lines(cwd):
    show("cwd", cwd)
    show("project root", config.project_root(cwd))
    show("project slug", config.slug(config.project_root(cwd)))
    show("transcript slug", config.slug(cwd))
    show("project.json exists", os.path.isfile(config.project_file(cwd)))
    show("transcript folder exists", any(os.path.isdir(d) for d in config.transcript_dirs(cwd)))


def run(cwd=None):
    print("session-crew doctor (read-only)")
    platform_lines()
    probe_lines()
    caller_lines(ancestry())
    project_lines(cwd or os.getcwd())
    return 0
