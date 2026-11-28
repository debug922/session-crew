"""Paths as the guard compares them: POSIX exactly as before, and on Windows (the registry's
`WINDOWS` flag) by ntpath's rules, which a test can run anywhere: a Git Bash word `/c/Users/...`
is `C:\\Users\\...`, `/` and `\\` are one separator, and case does not matter."""
import ntpath
import os
import re

import registry

GIT_BASH_DRIVE = re.compile(r"^/([A-Za-z])(?=/|$)")


def windows():
    return registry.WINDOWS


def native(word):
    """On Windows, a Git Bash drive word (`/c/Users/x`) as `C:/Users/x`; else the word."""
    if windows():
        m = GIT_BASH_DRIVE.match(word)
        if m:
            return m.group(1).upper() + ":" + (word[2:] or "/")
    return word


def normpath(path):
    return ntpath.normpath(native(path)) if windows() else os.path.normpath(path)


def join(folder, *rest):
    if windows():
        return ntpath.join(native(folder), *[native(r) for r in rest])
    return os.path.join(folder, *rest)


def expanduser(word):
    return ntpath.expanduser(word) if windows() else os.path.expanduser(word)


def key(path):
    """What two spellings of one path share, for comparing (case and separators on Windows)."""
    return ntpath.normcase(normpath(path)) if windows() else path


def under(path, folder):
    if not windows():
        return path == folder or path.startswith(folder + os.sep)
    p, f = key(path), key(folder)
    return p == f or p.startswith(f.rstrip("\\") + "\\")


def parts(path):
    """The path's components, split on both separators on Windows."""
    return [x.lower() for x in re.split(r"[\\/]", path)] if windows() else path.split(os.sep)


def mentions(text, folder):
    """True when text (a word, not nec. a path) holds the folder's spelling."""
    if not windows():
        return folder in text
    flat = lambda s: native(s).replace("\\", "/").lower()  # noqa: E731
    return flat(folder) in flat(text)


def has_literal(path, literal):
    """True when the path holds `literal` (written with `/`): on POSIX anywhere in it, as before;
    on Windows as whole components, in either separator."""
    if not windows():
        return literal in path + "/"
    return literal.lower() + "/" in key(path).replace("\\", "/") + "/"


def below(path, folder):
    """The components of `path` under `folder` (caller checked `under`)."""
    if not windows():
        return os.path.relpath(path, folder).split(os.sep)
    return normpath(path)[len(normpath(folder)):].strip("\\").split("\\")
