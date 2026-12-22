"""Find and fix the bugs in a server that loses data. From github.com/pdj555/raft-consensus."""

from __future__ import annotations

import random
from pathlib import Path

from ..simulate import broke
from ..task import Task

_HERE = Path(__file__).parent / "raft"
SHIPPED = (_HERE / "shipped.py").read_text(encoding="utf-8")
CLUSTER = (_HERE / "cluster.py").read_text(encoding="utf-8")

PROMPT = """\
`solution.py` holds `Node`, one server in a cluster of 3 or 5 that keeps the same
list of commands on every server. It is the Raft algorithm. It passes its tests. In
production it loses commands that clients were told were done, and servers end up
with different lists. There is more than one bug. Find them and fix them.

`cluster.py` shows everything a `Node` is given, and runs a cluster on a network that
never fails. The real one is worse:

- A message takes up to 65 ms. It can be lost, arrive twice, or arrive out of order.
  Any two servers can lose touch for a while and still reach the others.
- A server can crash at any moment, even halfway through handling a message. What it
  had already sent, saved, applied or acknowledged stands. Its memory is gone. It
  comes back, sometimes within a millisecond, as a new `Node` whose `env.saved` is the
  last thing it saved. It can't write files, open sockets or start processes.

Through all of that:

1. Every server applies the same commands in the same order, each of them once. A
   server that restarts applies them again from the first.
2. A command that was acknowledged is never lost. Every server applies it in the end.
3. Within 5 seconds of the trouble stopping, new commands get done: acknowledged, and
   applied on every server.
4. No method raises or hangs, and the cluster doesn't flood the network. 20,000 messages in 15
   seconds is a flood. A few thousand is normal.

Keep the class name, the constructor and the signatures of `tick`, `propose` and
`receive`. Everything else is yours to change."""

TESTS = """\
from cluster import Cluster

def test_a_command_reaches_every_server():
    cluster = Cluster(3)
    cluster.run(1000)
    assert cluster.propose("x")
    cluster.run(1000)
    assert cluster.acknowledged == ["x"]
    assert cluster.applied == {"s1": ["x"], "s2": ["x"], "s3": ["x"]}

def test_commands_keep_their_order():
    cluster = Cluster(5)
    cluster.run(1000)
    commands = [f"c{i}" for i in range(20)]
    for command in commands:
        assert cluster.propose(command)
        cluster.run(30)
    cluster.run(1000)
    assert cluster.acknowledged == commands
    assert all(done == commands for done in cluster.applied.values())
"""


def inputs(rng: random.Random) -> list[tuple]:
    """(seed, servers) for each run. Clusters of 3 and 5, in turn."""
    return [(rng.randrange(1_000_000), 3 + 2 * (i % 2)) for i in range(300)]


TASK = Task(
    id="fix-raft-cluster",
    title="Fix a cluster that loses data when servers crash",
    prompt=PROMPT,
    tests=TESTS,
    reference=(_HERE / "fixed.py").read_text(encoding="utf-8"),
    entry="Node",
    inputs=inputs,
    broke=broke,
    files={"solution.py": SHIPPED, "cluster.py": CLUSTER},
)
