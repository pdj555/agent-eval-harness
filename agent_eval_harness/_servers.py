"""Holds the servers of one simulated cluster, each in a process of its own.

The simulation runs in the harness and drives this process one event at a time: a
JSON line in, a JSON line out with what each server answered. This process never
runs the solution. It forks a fresh child for every start of a server and kills it
when the server crashes, so memory dies with it. A server can't write files, open
sockets or start processes either, so it reaches the others only through `env`. That
stops shortcuts, not an attack on the interpreter itself.
"""

import gc
import importlib
import json
import os
import random
import resource
import signal
import sys

FILENAME = "solution.py"
IDLE = "[[], false, null]\n"  # most answers, so worth not building
# What Python code in a server may do, as audit events. Anything else is refused.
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


def _refuse(*args, **kwargs):
    raise PermissionError("a server can reach the others only through env")


def _stay_inside(event, args):
    """An audit hook: refuses anything that could leave a mark another server might read."""
    if event == "open":
        path, _, flags = args
        if not isinstance(path, int) and flags & WRITES and not (type(path) is str and path == os.devnull):
            _refuse()
    elif not event.startswith(INSIDE):
        _refuse()


def _close_in():
    system = importlib.import_module(os.name)
    for name, call in vars(system).copy().items():
        if callable(call) and not isinstance(call, type) and name not in CALLS and not name.startswith("_path"):
            setattr(system, name, _refuse)
            if getattr(os, name, None) is call:
                setattr(os, name, _refuse)
    importlib.import_module("_posixsubprocess").fork_exec = _refuse
    sys.modules.update(dict.fromkeys(CLOSED))
    sys.addaudithook(_stay_inside)


def _plain(value):
    return json.loads(json.dumps(value))  # raises in the solution, where the mistake is


class Env:
    def __init__(self, saved, seed):
        self.saved = saved
        self.random = random.Random(seed)
        self._did = []

    def send(self, to, message):
        self._did.append(["send", _plain(to), json.dumps(message)])

    def save(self, state):
        self._did.append(["save", json.dumps(state)])

    def apply(self, command):
        self._did.append(["apply", _plain(command)])

    def acknowledge(self, command):
        self._did.append(["acknowledge", _plain(command)])


def serve(code, name, cluster, saved, seed, events, answers) -> None:
    """One server's life: start, then answer each event with [what it did, returned True, raised]."""
    env = Env(None if saved is None else json.loads(saved), seed)
    node = None

    def ask(do):
        try:
            answer, raised = do() is True, None
        except BaseException as exc:
            answer, raised = False, f"{type(exc).__name__}: {exc}"[:200]
        did, env._did = env._did, []
        answers.write(json.dumps([did, answer, raised]) + "\n" if did or answer or raised else IDLE)
        answers.flush()

    def start():
        nonlocal node
        # A real module, because dataclasses and typing look a class's module up by name.
        module = sys.modules["solution"] = type(sys)("solution")
        exec(compile(code, FILENAME, "exec") if isinstance(code, str) else code, module.__dict__)
        node = module.Node(name, cluster, env)

    def handle(event, now, *args):
        if event == "receive":
            sender, message = args
            return node.receive(now, sender, json.loads(message))
        return getattr(node, event)(now, *args)

    ask(start)
    for line in events:
        ask(lambda line=line: handle(*json.loads(line)))


def main() -> None:
    stdin, stdout = sys.stdin.buffer, sys.stdout.buffer
    code = json.loads(stdin.readline())
    try:
        code = compile(code, FILENAME, "exec")
    except Exception:
        pass  # each server raises it for itself
    gc.freeze()
    servers = {}  # name -> (pid, events to it, answers from it)

    def stop(name):
        if name in servers:
            pid, events, answers = servers.pop(name)
            os.kill(pid, signal.SIGKILL)
            os.waitpid(pid, 0)
            answers.close()
            try:
                events.close()
            except BrokenPipeError:
                pass

    def start(name, *args):
        stop(name)
        events, to_server = os.pipe()
        from_server, answers = os.pipe()
        pid = os.fork()
        if not pid:
            try:
                for fd in (to_server, from_server, *(f.fileno() for _, *files in servers.values() for f in files)):
                    os.close(fd)
                quiet = os.open(os.devnull, os.O_RDWR)
                for fd in (0, 1, 2):  # the solution's prints go nowhere
                    os.dup2(quiet, fd)
                resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))
                files = os.fdopen(events), os.fdopen(answers, "w")
                _close_in()
                serve(code, name, *args, *files)
            finally:
                os._exit(1)
        os.close(events)
        os.close(answers)
        servers[name] = pid, os.fdopen(to_server, "wb"), os.fdopen(from_server, "rb")

    def tell(name, line):
        try:
            servers[name][1].write(line)
            servers[name][1].flush()
        except BrokenPipeError:
            pass  # it died, and its answer is an empty line

    for line in stdin:
        event, names, *args = json.loads(line)
        if event == "stop":
            stop(*names)
            continue
        if event == "start":
            start(*names, *args)
        else:
            line = json.dumps([event, *args]).encode() + b"\n"
            for name in names:
                tell(name, line)
        stdout.writelines(servers[name][2].readline() or b"\n" for name in names)
        stdout.flush()
    for name in list(servers):
        stop(name)


if __name__ == "__main__":
    main()
