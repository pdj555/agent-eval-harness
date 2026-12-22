"""Whether a server may take over as leader. From github.com/pdj555/raft-consensus."""

from __future__ import annotations

import random

from ..task import Task

PROMPT = (
    "Write `wins_election(cluster_size: int, replies: list[tuple[str, bool]]) -> "
    "bool`. A server in a cluster of `cluster_size` servers asks the others to make "
    "it leader. It votes for itself. Each reply is (server name, whether that "
    "server voted for it). The network can deliver the same reply more than once. "
    "Return True only if more than half of the servers in the cluster voted for it. "
    "Use only the standard library."
)

TESTS = """\
from solution import wins_election

def test_two_of_three_is_enough():
    assert wins_election(3, [("b", True), ("c", False)]) is True

def test_two_of_five_is_not():
    assert wins_election(5, [("b", True), ("c", False), ("d", False)]) is False

def test_half_is_not_a_majority():
    assert wins_election(4, [("b", True), ("c", False), ("d", False)]) is False

def test_its_own_vote_wins_a_cluster_of_one():
    assert wins_election(1, []) is True
"""

REFERENCE = """\
def wins_election(cluster_size: int, replies: list[tuple[str, bool]]) -> bool:
    voters = {name for name, granted in replies if granted}
    return 2 * (len(voters) + 1) > cluster_size
"""


def inputs(rng: random.Random) -> list[tuple]:
    """1 to 7 servers. Some never reply, and about a third of replies arrive again."""
    cases = []
    for _ in range(300):
        size = rng.randint(1, 7)
        replies = [(name, rng.random() < 0.5) for name in "bcdefg"[: size - 1] if rng.random() < 0.8]
        replies += [r for r in replies if rng.random() < 0.35]
        rng.shuffle(replies)
        cases.append((size, replies))
    return cases


TASK = Task(
    id="election-winner",
    title="Whether a server won a leader election",
    prompt=PROMPT,
    tests=TESTS,
    reference=REFERENCE,
    entry="wins_election",
    inputs=inputs,
)
