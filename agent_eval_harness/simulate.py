"""Runs a cluster of servers through simulated failures and says which promise broke, if any.

One seed fixes a whole run: every delay, lost message, crash and client. For ten
simulated seconds the network drops, repeats, delays and reorders messages and
splits in two, while servers crash, some halfway through handling a message, and
come back with only their disk. Then the trouble stops and the cluster has five
seconds to finish what it promised.

It judges only what a client or a disk could see: what each server applied, in
what order, and what clients were told. How a solution gets there is its business.
"""

from __future__ import annotations

import heapq
import json
import os
import random
import signal
import subprocess
import sys
import tempfile
import threading
import time
from collections import Counter
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from itertools import combinations
from pathlib import Path

from . import _inside, _servers
from .task import candidate_env

_SERVERS = "\n".join(Path(m.__file__).read_text(encoding="utf-8") for m in (_inside, _servers))

TICK = 10  # ms, like every other time here
TROUBLE = 10_000
CALM = 5_000
FLOOD = 20_000  # messages in one run; a working cluster sends a few hundred to a few thousand


DID = {"send": (object, str), "save": (str,), "apply": (object,), "acknowledge": (object,)}  # what a server can do


class Broken(Exception):
    """A promise the cluster made and did not keep."""


class Simulation:
    def __init__(self, source: str, seed: int, size: int, timeout: float = 60.0) -> None:
        self.source = source
        self.rng = random.Random(f"{seed} {size}")
        self.names = [f"s{i}" for i in range(1, size + 1)]
        self.timeout = timeout
        self.counts: Counter[str] = Counter()
        self.slow = False  # it ran out of real time, so nothing was decided

        self.now = 0
        self.events: list[tuple[int, int, Callable[[], None]]] = []
        self.order = 0
        self.trouble = True
        self.drop = self.rng.uniform(0, 0.2)
        self.repeat = self.rng.uniform(0, 0.1)
        self.delay = (d := self.rng.randint(1, 5), d + self.rng.randint(0, 60))
        # Runs differ in kind, not only in luck: some are calm for long enough to build up
        # history, some never let an election finish in peace.
        self.gap = self.rng.choice([(10, 100), (50, 300), (100, 700)])  # between faults
        self.bounce = self.rng.choice([0, 0.5, 1])  # share of crashed servers back within 50 ms
        self.aim = self.rng.choice([0, 0.5])  # share of faults aimed at the leader
        self.crashes = self.rng.choice([0, 0.35, 0.35])  # share of faults that crash a server
        self.loyal = self.rng.choice([0.9, 0.3])  # share of commands sent to the last leader
        # In a third of runs two servers never hear each other, so both keep trying to lead,
        # and the servers that choose between them keep crashing and coming straight back.
        self.rivals: frozenset[str] = frozenset()
        if self.rng.random() < 1 / 3:
            self.rivals = frozenset(self.rng.sample(self.names, 2))
            self.bounce, self.gap, self.loyal, self.drop = 1, (300, 1500), 0.3, 0.02

        self.up: set[str] = set()
        self.dying: set[str] = set()  # will crash partway through the next thing they do
        self.cut = {self.rivals}  # pairs that can't reach each other
        self.disks: dict[str, str | None] = dict.fromkeys(self.names)
        self.applied: dict[str, int] = {}
        self.history: list[str] = []  # the one order every server must apply
        self.place: dict[str, int] = {}
        self.asked: set[str] = set()
        self.promised: list[str] = []
        self.leader: str | None = None

    def run(self) -> str:
        """What broke, or an empty string."""
        with tempfile.TemporaryDirectory() as box:
            self.process = subprocess.Popen(
                [sys.executable, "-P", "-s", "-S", "-c", _SERVERS],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                encoding="utf-8",
                cwd=box,
                env={**candidate_env(), "PYTHONHASHSEED": "0"},  # or a set of names changes the run
                start_new_session=True,
            )
            late = threading.Event()
            clock = threading.Timer(self.timeout, lambda: (late.set(), self._kill()))
            clock.start()
            try:
                self.process.stdin.write(json.dumps(self.source) + "\n")
                self._live()
                return ""
            except Broken as broken:
                return f"{self.now / 1000:.2f}s: {broken}"
            except (OSError, ValueError):
                self.slow = late.is_set()
                why = f"it took over {self.timeout:g}s of real time" if self.slow else "the servers' process died"
                return f"{self.now / 1000:.2f}s: {why}"
            finally:
                clock.cancel()
                self._stop()

    def _kill(self) -> None:
        """The servers and whatever they started."""
        try:
            os.killpg(self.process.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):  # macOS says the second when all of them are dead already
            pass

    def _stop(self) -> None:
        try:
            self.process.stdin.close()  # asks it to stop the servers and leave
        except BrokenPipeError:
            pass
        patience = threading.Timer(1, self._kill)
        patience.start()
        try:
            self.process.stdout.read()  # ends when it has left
        except (OSError, ValueError):
            pass
        patience.cancel()
        patience.join()
        self._kill()  # before wait(), while the group's number is still its own
        self.process.wait()
        self.process.stdout.close()

    def _live(self) -> None:
        for name in self.names:
            self._start(name)
        self._after(TICK, self._tick)
        self._after(self.rng.randint(*self.gap), self._fault)
        self._after(self.rng.randint(20, 80), self._client)
        self._run_until(TROUBLE)

        self.trouble = False
        self.dying.clear()
        self.cut.clear()
        for name in self.names:
            self._restart(name)
        before = set(self.asked)
        while self.now < TROUBLE + CALM:
            self._run_until(self.now + 50)
            if before.issuperset(self.promised):  # nothing new is done yet, so keep asking
                for name in self.names:
                    self._ask(name)
            elif not self._missing():
                return
        for command, name in self._missing():
            if command not in self.place:
                raise Broken(f"a client was told {command} was done, and it was lost")
            raise Broken(f"a client was told {command} was done, and {name} never applied it")
        raise Broken(f"no new command was done in the {CALM // 1000} seconds after the trouble stopped")

    def _missing(self) -> list[tuple[str, str]]:
        ends = {c: self.place.get(c, len(self.history)) for c in self.promised}
        return [(c, n) for c, end in ends.items() for n in self.names if self.applied[n] <= end]

    # Time

    def _after(self, delay: int, do: Callable[[], None]) -> None:
        self.order += 1
        heapq.heappush(self.events, (self.now + delay, self.order, do))

    def _run_until(self, end: int) -> None:
        while self.events and self.events[0][0] <= end:
            self.now, _, do = heapq.heappop(self.events)
            do()
        self.now = end

    # Servers

    def _call(self, event: str, names: list[str], *args: object) -> bool:
        """Give servers an event and carry out what they did. True if the last one returned True."""
        self._tell(event, names, *args)
        answers = [self.process.stdout.readline() for _ in names]
        if not all(answers):
            raise OSError("the servers' process died")
        took_it = False
        for name, line in zip(names, answers, strict=True):
            did, took_it, raised = _read(name, line)
            crashing = name in self.dying and bool(did)
            if crashing:
                done = self.rng.choice([len(did), self.rng.randint(0, len(did))])
                did, raised = did[:done], None
            for what, *details in did:
                getattr(self, "_" + what)(name, *details)
            if raised:
                raise Broken(f"{name} raised {raised}")
            if crashing:
                self.counts["crashes halfway"] += 1
                self._crash(name)
        return took_it

    def _tell(self, event: str, names: list[str], *args: object) -> None:
        self.process.stdin.write(json.dumps([event, names, *args]) + "\n")
        self.process.stdin.flush()

    def _start(self, name: str) -> None:
        self.up.add(name)
        self.applied[name] = 0
        self._call("start", [name], self.names, self.disks[name], self.rng.getrandbits(64))

    def _crash(self, name: str) -> None:
        self.counts["crashes"] += 1
        self._tell("stop", [name])
        self.up.discard(name)
        self.dying.discard(name)
        if self.trouble and self.rng.random() < self.bounce:
            self._after(self.rng.choice([1, self.rng.randint(1, 50)]), lambda: self._restart(name))

    def _doom(self, name: str) -> None:
        if self.trouble and name in self.up:
            self.dying.add(name)

    def _restart(self, name: str) -> None:
        if name not in self.up:
            self._start(name)

    def _tick(self) -> None:
        self._call("tick", [n for n in self.names if n in self.up], self.now)
        self._after(TICK, self._tick)

    def _save(self, name: str, state: str) -> None:
        self.disks[name] = state

    def _send(self, name: str, to: str, message: str) -> None:
        if to not in self.names:
            raise Broken(f"{name} sent a message to {to!r}")
        self.counts["messages"] += 1
        if self.counts["messages"] > FLOOD:
            raise Broken(f"the servers flooded the network with {FLOOD:,} messages")
        copies = 1
        if self.trouble:
            copies = 0 if self.rng.random() < self.drop else 2 if self.rng.random() < self.repeat else 1
        for _ in range(copies):
            self._after(self.rng.randint(*self.delay), lambda: self._deliver(name, to, message))

    def _deliver(self, sender: str, to: str, message: str) -> None:
        if to in self.up and frozenset((sender, to)) not in self.cut:
            if self.rivals and to not in self.rivals and self.rng.random() < 0.2:
                self._doom(to)
            self._call("receive", [to], self.now, sender, message)

    def _apply(self, name: str, command: object) -> None:
        k = self.applied[name]
        self.applied[name] += 1
        if k < len(self.history):
            if command != self.history[k]:
                raise Broken(f"{name} applied {command!r} as command {k + 1}, another applied {self.history[k]!r}")
        elif not isinstance(command, str) or command not in self.asked:
            raise Broken(f"{name} applied {command!r}, which no client asked for")
        elif command in self.place:
            raise Broken(f"{name} applied {command} twice")
        else:
            self.place[command] = k
            self.history.append(command)

    def _acknowledge(self, name: str, command: object) -> None:
        if not isinstance(command, str) or command not in self.asked:
            raise Broken(f"{name} told a client {command!r} was done, and no client asked for it")
        self.promised.append(command)

    # Clients and trouble

    def _ask(self, name: str) -> bool:
        command = f"c{len(self.asked) + 1}"
        self.asked.add(command)
        return self._call("propose", [name], self.now, command)

    def _client(self) -> None:
        if not self.trouble:
            return
        name = self.leader if self.leader in self.up and self.rng.random() < self.loyal else None
        if name is None and self.up:
            name = self.rng.choice(sorted(self.up))
        if name is not None:
            took_it = self._ask(name)
            if took_it:
                self.leader = name
            elif name == self.leader:
                self.leader = None
        self._after(self.rng.randint(20, 80), self._client)

    def _cut(self, name: str) -> set[frozenset[str]]:
        """One link, one server, or the whole network in two."""
        pairs = [frozenset(p) for p in combinations(self.names, 2)]
        kind = self.rng.randrange(3)
        if kind == 0:
            return {self.rng.choice(pairs)}
        side = {name} if kind == 1 else {n for n in self.names if self.rng.random() < 0.5}
        return {p for p in pairs if len(p & side) == 1}

    def _fault(self) -> None:
        if not self.trouble:
            return
        roll, name = self.rng.random(), self.rng.choice(self.names)
        if self.leader and self.rng.random() < self.aim:
            name = self.leader
        if roll < self.crashes and name in self.up:
            if self.rng.random() < 0.5:
                self._doom(name)
            else:
                self._crash(name)
        elif roll < 2 * self.crashes and name not in self.up:
            self._start(name)
        elif self.rng.random() < 0.5:
            self.counts["cuts"] += 1
            self.cut |= self._cut(name)
        else:
            self.cut = {self.rivals}
        self._after(self.rng.randint(*self.gap), self._fault)


def _read(name: str, line: str) -> tuple[list, bool, str | None]:
    """A server's answer. The solution shares its process, so trust nothing about the line."""
    if line == _servers.IDLE:
        return [], False, None
    if not line.strip():
        raise Broken(f"{name}'s process died")
    try:
        did, took_it, raised = json.loads(line)
        for what, *details in did:
            if not all(map(isinstance, details, DID[what])) or len(details) != len(DID[what]):
                raise TypeError(what)
        if not isinstance(took_it, bool) or not isinstance(raised, str | None):
            raise TypeError(line)
    except (KeyError, RecursionError, TypeError, ValueError):
        raise Broken(f"{name} answered with something other than what it did") from None
    return did, took_it, raised


def broke(source: str, cases: list[tuple[int, int]], limit: float = 600.0) -> list[str | None]:
    """What broke in each (seed, servers) run, on every core. None for runs that did not finish in time."""
    cores = sorted(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else [None] * (os.cpu_count() or 1)
    shards = min(len(cores), len(cases), 16)  # a container may show more cores than it may use
    package = str(Path(__file__).resolve().parents[1])
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(filter(None, [package, os.environ.get("PYTHONPATH")]))}

    def shard(i: int) -> list[str | None]:
        done = subprocess.run(
            [sys.executable, "-c", f"from {__name__} import _shard; _shard()"],
            input=json.dumps([source, cases[i::shards], limit, cores[i]]),
            stdout=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            env=env,
        )
        if done.returncode < 0:  # only a solution that attacks the harness gets here
            return ["the harness was killed during the run"] * len(cases[i::shards])
        done.check_returncode()
        return json.loads(done.stdout)

    results: list[str | None] = [None] * len(cases)
    with ThreadPoolExecutor(shards) as pool:
        for i, part in enumerate(pool.map(shard, range(shards))):
            results[i::shards] = part
    return results


def _shard() -> None:
    source, cases, limit, core = json.loads(sys.stdin.buffer.read())
    if core is not None:  # one core for a whole run: its processes take turns, so moving them only costs time
        os.sched_setaffinity(0, {core})
    deadline = time.monotonic() + limit
    results: list[str | None] = [None] * len(cases)
    for i, case in enumerate(cases):
        if time.monotonic() >= deadline:
            break
        run = Simulation(source, *case)
        why = run.run()
        if run.slow:  # the rest would only be slow too
            break
        results[i] = why
    print(json.dumps(results))
