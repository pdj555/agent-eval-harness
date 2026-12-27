"""Shuts a solution in its own process, before any of its code runs.

It can read Python's own library and the empty folder it starts in, so it can't look the
reference up on disk, open sockets or start processes. That stops shortcuts, not an attack
on the interpreter itself. Its text goes in front of `_sandbox.py` and `_servers.py`, which
run alone in a `python -c` process, with no package to import from.
"""

import importlib
import os
import sys

# What a solution may do, as audit events. Anything else is refused.
INSIDE = tuple(
    "_thread. array. builtins. code. compile cpython. exec function. gc. glob. import marshal. object. os.listdir "
    "os.putenv os.scandir os.unsetenv os.walk pathlib. pickle. random. socket.gethostname sys. tempfile. time.".split()
)

# Not every call raises an event, so of the system calls in `os` only these stay, and
# modules that reach the system from C without saying so can't be imported.
CALLS = set(
    "_exit access close cpu_count fspath fstat get_terminal_size getcwd getpid getppid getuid isatty listdir "
    "lseek lstat open putenv read readlink register_at_fork scandir sched_getaffinity stat strerror times "
    "uname unsetenv urandom write".split()
)
CLOSED = (
    "_curses _dbm _gdbm _interpreters _multiprocessing _posixshmem _ssl _tkinter _xxsubinterpreters readline".split()
)
WRITES = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC


def close_in(why, writes):
    """From here on, refuse everything else, saying why. `writes`: whether its own folder can be written to."""
    null, sep, box = os.devnull, os.sep, os.getcwd() + os.sep
    library = (*(p + sep for p in sys.path if p), "/usr/share/zoneinfo/", "/dev/urandom")

    def refuse(*args, **kwargs):
        raise PermissionError(why)

    def may_open(path, flags):
        if type(path) is int or path == null:
            return True
        if type(path) is bytes:
            path = path.decode("utf-8", "surrogateescape")
        if type(path) is not str or ".." in path:
            return False
        if not path.startswith(sep) or path.startswith(box):
            return writes or not flags & WRITES
        # Installed packages can sit inside the library's folder, and this one may be there.
        return not flags & WRITES and path.startswith(library) and "-packages" not in path.lower()

    def stay_inside(event, args):
        if event == "open":
            if not may_open(args[0], args[2]):
                refuse()
        elif not event.startswith(INSIDE):
            refuse()

    system = importlib.import_module(os.name)
    for name, call in vars(system).copy().items():
        if callable(call) and not isinstance(call, type) and name not in CALLS and not name.startswith("_path"):
            setattr(system, name, refuse)
            if getattr(os, name, None) is call:
                setattr(os, name, refuse)
    importlib.import_module("_posixsubprocess").fork_exec = refuse
    sys.modules.update(dict.fromkeys(CLOSED))
    sys.dont_write_bytecode = True
    sys.addaudithook(stay_inside)
