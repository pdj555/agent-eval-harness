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
    "_thread. array. builtins. code. compile cpython. exec function. glob. import marshal. object. os.listdir "
    "os.putenv os.scandir os.unsetenv os.walk pathlib. pickle. random. socket.gethostname sys. tempfile. time.".split()
)

# Not every call raises an event, so of the system calls in `os` only these stay, and
# modules that reach the system from C without saying so can't be imported.
CALLS = set(
    "_exit access close cpu_count fspath fstat get_terminal_size getcwd getpid getppid getuid isatty listdir "
    "lseek lstat open putenv read register_at_fork scandir sched_getaffinity stat strerror times "
    "uname unsetenv urandom write".split()
)
CLOSED = (
    "_curses _dbm _gdbm _interpreters _multiprocessing _posixshmem _ssl _tkinter _xxsubinterpreters readline".split()
)


def close_in(why, writes):
    """From here on, refuse everything else, saying why. `writes`: whether its own folder can be written to."""
    # The hook uses only these. A solution can rebind a builtin or a global, but not a closure's own names.
    kind, integer, text, raw, allowed = type, int, str, bytes, INSIDE
    denied, missing, plain = PermissionError, ModuleNotFoundError, type(sys.implementation)
    null, sep, box = os.devnull, os.sep, os.getcwd() + os.sep
    changes = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC
    library = (*(p + sep for p in sys.path if p), "/usr/share/zoneinfo/", "/dev/urandom")
    shut = frozenset((*CLOSED, "_imp", "_posixsubprocess", os.name))

    def refuse(*args, **kwargs):
        raise denied(why)

    def in_library(path):
        # Installed packages can sit inside the library's folder, and this one may be there.
        if kind(path) is not text or ".." in path:  # a subclass could answer for itself
            return False
        return path.startswith(library) and "-packages" not in path.lower()

    def may_open(path, flags):
        if kind(path) is integer or path is None:  # already open, or the folder it is in
            return True
        if kind(path) is raw:
            path = path.decode("utf-8", "surrogateescape")
        if kind(path) is not text or ".." in path:
            return False
        if path == null:
            return True
        if not path.startswith(sep) or path.startswith(box):
            return writes or not flags & changes
        return not flags & changes and in_library(path)

    def stay_inside(event, args):
        if event == "open":
            ok = may_open(args[0], args[2])
        elif event == "os.listdir" or event == "os.scandir":
            path = args[0]
            ok = may_open(path + sep if kind(path) is text else path, 0)
        elif event == "import":  # a fresh copy of a shut module would have its calls back
            if kind(args[0]) is not text or args[0] in shut:
                raise missing(why)  # what the library expects of a module that isn't there
            ok = args[1] is None or in_library(args[1])
        else:
            ok = event.startswith(allowed)
        if not ok:
            refuse()

    importlib.import_module("_posixsubprocess").fork_exec = refuse
    system = importlib.import_module(os.name)
    for name, call in vars(system).copy().items():
        if callable(call) and not isinstance(call, type) and name not in CALLS and not name.startswith("_path"):
            setattr(system, name, refuse)
            if getattr(os, name, None) is call:
                setattr(os, name, refuse)
    opens, loader = system.open, importlib.import_module("_imp")
    builtin = loader.create_builtin

    def open_here(path, flags, mode=0o777, *, dir_fd=None):
        return refuse() if dir_fd is not None else opens(path, flags, mode)

    system.open = os.open = open_here

    def create_here(spec):
        name = spec.name  # read once: a spec could give another name the next time
        return refuse() if kind(name) is not text or name in shut else builtin(plain(name=name))

    loader.create_builtin = create_here
    sys.modules.update(dict.fromkeys(CLOSED))
    sys.dont_write_bytecode = True
    sys.addaudithook(stay_inside)
