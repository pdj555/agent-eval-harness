"""Holds the servers of one simulated cluster, alone in a `python -I -S` process.

The simulation runs in the harness and drives this process one event at a time: a
JSON line in, a JSON line out saying what each server did. The solution never sees
the network, the disks or the checks, so all it can do is behave well or badly.
Every start of a server runs the solution again from scratch, so nothing but its
disk survives a crash.
"""

import json
import os
import random
import sys

FILENAME = "solution.py"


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


def main() -> None:
    source = json.loads(sys.stdin.readline())
    out = os.fdopen(os.dup(1), "w")
    quiet = os.open(os.devnull, os.O_WRONLY)
    os.dup2(quiet, 1)  # the solution's prints go nowhere; results go to `out`
    os.dup2(quiet, 2)
    code = None
    servers = {}

    def start(name, cluster, saved, seed):
        nonlocal code
        code = code or compile(source, FILENAME, "exec")
        # A real module, because dataclasses and typing look a class's module up by name.
        module = sys.modules["solution"] = type(sys)("solution")
        exec(code, module.__dict__)
        env = Env(None if saved is None else json.loads(saved), seed)
        servers[name] = None, env
        servers[name] = module.Node(name, cluster, env), env

    def ask(name, event, *args):
        """[name, what it did, what it returned, what it raised]"""
        try:
            if event == "start":
                start(name, *args)
                answer = None
            elif event == "receive":
                now, sender, message = args
                answer = servers[name][0].receive(now, sender, json.loads(message))
            else:
                answer = getattr(servers[name][0], event)(*args)
            raised = None
        except BaseException as exc:
            answer, raised = None, f"{type(exc).__name__}: {exc}"[:200]
        did = []
        if name in servers:
            env = servers[name][1]
            did, env._did = env._did, []
        return [name, did, answer is True, raised]

    for line in sys.stdin:
        event, names, *args = json.loads(line)
        out.write(json.dumps([ask(name, event, *args) for name in names]) + "\n")
        out.flush()


if __name__ == "__main__":
    main()
