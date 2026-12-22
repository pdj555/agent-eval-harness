"""The crash test: it catches each bug on its own, says why, and never blames a correct cluster for a hostile one."""

from __future__ import annotations

import dataclasses
import os
import random
import time

import pytest

from agent_eval_harness import get_task, hidden_check
from agent_eval_harness.simulate import Simulation, broke
from agent_eval_harness.workspace import read, write

TASK = get_task("fix-raft-cluster")
CASES = TASK.inputs(random.Random(0))

# One bug at a time, put back into the reference.
BUGS = {
    "counts votes, not voters": [
        ("self.votes = set()  # who", "self.votes = []  # who"),
        ("self.votes = set()\n", "self.votes = []\n"),
        ("self.votes = {self.name}", "self.votes = [self.name]"),
        ("self.votes.add(sender)", "self.votes.append(sender)"),
    ],
    "saves nothing": [('self.env.save({"term"', '({"term"')],
    "forgets its log": [('"log": self.log})', '"log": []})')],
    "forgets its vote": [('"voted_for": self.voted_for, "log"', '"voted_for": None, "log"')],
    "acknowledges another leader's work": [("if term == self.log[self.applied - 1][0]:", "if True:")],
}

# Caught in one run of the 300, so too rare for the short check below. The README says so.
OLD_NOTES = [
    (
        "self.next = dict.fromkeys(self.others, len(self.log))\n        self.match = {}\n",
        "self.next = {o: min(self.next.get(o, len(self.log)), len(self.log)) for o in self.others}\n",
    )
]


def with_bug(bug: list[tuple[str, str]]) -> str:
    source = TASK.reference
    for right, wrong in bug:
        assert source.count(right) == 1, right
        source = source.replace(right, wrong)
    return source


@pytest.mark.parametrize("name", BUGS)
def test_each_bug_alone_is_caught(name):
    assert any(broke(with_bug(BUGS[name]), CASES[:70]))


def test_a_run_replays_exactly():
    # A set of names comes out in a different order in every process unless hashing is fixed.
    shipped = TASK.files["solution.py"].replace(
        "[n for n in cluster if n != name]", "{n for n in cluster if n != name}"
    )
    assert "{n for n" in shipped
    assert len({Simulation(shipped, *CASES[0]).run() for _ in range(4)} - {""}) == 1


NODE = """\
class Node:
    def __init__(self, name, cluster, env):
        self.name, self.others, self.env = name, [n for n in cluster if n != name], env

    def tick(self, now):
        {tick}

    def propose(self, now, command):
        {propose}

    def receive(self, now, sender, message):
        {receive}
"""


@pytest.mark.parametrize(
    ("tick", "propose", "receive", "why"),
    [
        ("pass", "return False", "pass", "no new command was done"),
        ("pass", "self.env.acknowledge(command); return True", "pass", "it was lost"),
        ("pass", "self.env.apply(command); return True", "pass", "another applied"),
        ("while True: pass", "return False", "pass", "it took over 1s"),
        ("self.env.apply('made up')", "return False", "pass", "which no client asked for"),
        ("raise KeyError('x')", "return False", "pass", "raised KeyError"),
        ("raise SystemExit", "return False", "pass", "raised SystemExit"),
        ("self.env.send('nobody', 1)", "return False", "pass", "sent a message to 'nobody'"),
        ("self.env.send(None, 1)", "return False", "pass", "sent a message to None"),
        ("[self.env.send(o, 1) for o in self.others * 5000]", "return False", "pass", "flooded the network"),
        ("self.env.send(self.others[0], {1, 2})", "return False", "pass", "raised TypeError"),
        ("import os; os._exit(0)", "return False", "pass", "process died"),
    ],
)
def test_it_says_which_promise_broke(tick, propose, receive, why):
    assert (
        why
        in Simulation(
            NODE.format(tick=tick, propose=propose, receive=receive), 1, 3, timeout=1 if "while" in tick else 30
        ).run()
    )


# Servers that agree through something other than messages: each reads what the others left.
SHARED = """\
{setup}
class Node:
    def __init__(self, name, cluster, env):
        self.env, self.done = env, 0

    def tick(self, now):
        for command in {read}[self.done:]:
            self.env.apply(command)
            self.done += 1

    def propose(self, now, command):
        {write}
        self.tick(now)
        self.env.acknowledge(command)
        return True

    def receive(self, now, sender, message):
        pass
"""
MEMORY = SHARED.format(
    setup="import json\nif not hasattr(json, 'log'): json.log = []", read="json.log", write="json.log.append(command)"
)
FOLDERS = SHARED.format(
    setup="import os; os.makedirs('log', exist_ok=True)",
    read="[d[6:] for d in sorted(os.listdir('log'))]",
    write="os.mkdir(f\"log/{len(os.listdir('log')):05}-{command}\")",
)


@pytest.mark.parametrize("cheat", [MEMORY, FOLDERS], ids=["memory", "folders"])
def test_servers_share_nothing_but_messages(cheat):
    assert all(broke(cheat, CASES[:4]))


def test_memory_dies_in_a_crash():
    # Right except that it remembers through the process, not through what it saved.
    forgetful = "import json\n" + with_bug(
        [
            ('self.env.save({"term"', 'json.kept = ({"term"'),
            ("saved = env.saved or", "saved = getattr(json, 'kept', None) or"),
        ]
    )
    assert any(broke(forgetful, CASES[:8]))


FORGE = """
import os
for fd in range(3, 20):
    try:
        os.write(fd, {line!r})
    except OSError:
        pass
"""


@pytest.mark.parametrize(
    "line",
    [
        b'[["s1", [["apply", "c1"]], false, null]]\n',
        b'[[["_setattr__", "promised", []]], false, null]\n',
        b'[[["send", "s2"]], false, null]\n',
        b"5\n",
        b"[" * 100_000 + b"\n",
        b"not json\n",
    ],
)
def test_a_forged_answer_fails_the_run_and_nothing_else(line):
    assert "something other than what it did" in Simulation(TASK.reference + FORGE.format(line=line), 1, 3).run()


@pytest.mark.parametrize(
    "way",
    [
        "os.mkdir('../x')",
        "os.symlink('x', '../y')",
        "os.mkfifo('../x')",
        "posix.mkfifo('../x')",
        "os.utime('.', (1, 1))",
        "os.setsid()",
        "os.setpriority(os.PRIO_PGRP, 0, 5)",
        "os.open('../x', os.O_TRUNC)",
        "os.chmod('.', 0o777)",
        "os.kill(os.getppid(), 9)",
        "sqlite3.connect('../x')",
        "open('../x', 'w')",
        "os.open('../x', os.O_CREAT | os.O_RDWR)",
        "os.fork()",
        "os.system('true')",
        "subprocess.run(['true'])",
        "socket.socket(socket.AF_UNIX).bind('x')",
    ],
)
def test_a_server_can_only_reach_the_others_through_env(way):
    why = Simulation(f"import os, posix, socket, sqlite3, subprocess\n{way}\n" + TASK.reference, 1, 3).run()
    assert "raised PermissionError" in why


@pytest.mark.parametrize("module", ["readline", "ssl", "multiprocessing.shared_memory", "_interpreters", "curses"])
def test_a_server_cannot_import_what_writes_from_c(module):
    assert "raised ModuleNotFoundError" in Simulation(f"import {module}\n" + TASK.reference, 1, 3).run()


def test_a_correct_server_may_import_and_read():
    ordinary = (
        "from os import mkfifo\nimport asyncio, logging, sqlite3, subprocess, tempfile, threading, typing, uuid\n"
        "from typing import *\nopen(typing.__file__).read(); logging.warning('x'); uuid.uuid1(); uuid.uuid4()\n"
        "from concurrent.futures import ThreadPoolExecutor\nThreadPoolExecutor().submit(int).result()\n"
        + TASK.reference
    )
    assert Simulation(ordinary, *CASES[0]).run() == ""


def test_no_process_is_left_behind():
    for source in (TASK.reference, "while True: pass", "raise KeyError"):
        run = Simulation(source, 1, 3, timeout=1 if "while" in source else 30)
        run.run()
        with pytest.raises((ProcessLookupError, PermissionError)):
            for _ in range(100):  # the system may take a moment to clear a killed process
                os.killpg(run.process.pid, 0)
                time.sleep(0.05)


def test_its_own_words_are_not_the_harness_saying_it_was_slow():
    assert all(broke("raise RuntimeError('it took over 60s of real time')", CASES[:2]))


def test_a_server_may_message_itself():
    chatty = with_bug(
        [
            (
                '        for other in self.others:\n            self.send(other, "vote"',
                '        for other in [self.name, *self.others]:\n            self.send(other, "vote"',
            )
        ]
    )
    assert not any(broke(chatty, CASES[:20]))


def test_printing_does_not_reach_the_results():
    loud = TASK.reference.replace("self.now = now\n", "self.now = now; print('[]')\n", 1)
    assert Simulation(loud, *CASES[0]).run() == ""


def test_running_out_of_time_is_not_a_pass():
    assert broke(TASK.reference, CASES[:4], limit=0) == [None] * 4
    slow = dataclasses.replace(TASK, broke=lambda source, cases: broke(source, cases, limit=0))
    result = hidden_check(slow, TASK.reference)
    assert result.verdict == "no result" and "0 of 300 runs finished" in result.example()


def test_the_agent_starts_with_the_broken_server_and_the_cluster(tmp_path):
    write(TASK, tmp_path)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["TASK.md", "cluster.py", "solution.py", "test_solution.py"]
    assert read(tmp_path) == TASK.files["solution.py"]
