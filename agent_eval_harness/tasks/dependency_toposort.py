"""Topological install order with cycle detection."""

from __future__ import annotations

import random

from ..task import Task

PROMPT = (
    "Write `install_order(packages: dict[str, list[str]]) -> list[str]`.\n"
    "`packages` maps a package name to its dependency names. Return an "
    "order where every package appears after its dependencies.\n"
    "Define and raise `CircularDependencyError` on any cycle "
    "(including self-dependencies). Define and raise "
    "`UnknownPackageError` when a dependency is not a key in `packages`."
)

TESTS = """\
import pytest
from solution import install_order, CircularDependencyError, UnknownPackageError

def _valid(order, packages):
    pos = {name: i for i, name in enumerate(order)}
    assert set(order) == set(packages)
    for name, deps in packages.items():
        for d in deps:
            assert pos[d] < pos[name]

def test_chain():
    pkgs = {"a": ["b"], "b": ["c"], "c": []}
    _valid(install_order(pkgs), pkgs)

def test_diamond():
    pkgs = {"app": ["lib", "util"], "lib": ["base"], "util": ["base"], "base": []}
    _valid(install_order(pkgs), pkgs)

def test_empty():
    assert install_order({}) == []

def test_cycle():
    with pytest.raises(CircularDependencyError):
        install_order({"a": ["b"], "b": ["a"]})

def test_self_cycle():
    with pytest.raises(CircularDependencyError):
        install_order({"a": ["a"]})

def test_unknown():
    with pytest.raises(UnknownPackageError):
        install_order({"a": ["ghost"]})
"""

REFERENCE = """\
class CircularDependencyError(Exception):
    pass


class UnknownPackageError(Exception):
    pass


def install_order(packages):
    order = []
    state = {}

    def visit(name):
        s = state.get(name, 0)
        if s == 2:
            return
        if s == 1:
            raise CircularDependencyError(f"cycle involving {name!r}")
        if name not in packages:
            raise UnknownPackageError(f"unknown package {name!r}")
        state[name] = 1
        for dep in packages[name]:
            visit(dep)
        state[name] = 2
        order.append(name)

    for name in packages:
        visit(name)
    return order
"""


def inputs(rng: random.Random) -> list[tuple]:
    """Random dependency graphs: acyclic, or with one cycle (1 to 4 long), or with one unknown name."""
    cases = []
    for _ in range(250):
        names = [f"p{i}" for i in range(rng.randint(0, 8))]
        rng.shuffle(names)
        order = rng.sample(names, len(names))
        packages: dict[str, list[str]] = {n: [] for n in names}
        for i, name in enumerate(order):
            packages[name] += [d for d in order[:i] if rng.random() < 0.3]
        kind = rng.random()
        if names and kind < 0.3:
            ring = rng.sample(names, rng.randint(1, min(4, len(names))))
            for a, b in zip(ring, ring[1:] + ring[:1], strict=True):
                packages[a].append(b)
        elif names and kind < 0.4:
            packages[rng.choice(names)].append("ghost")
        cases.append((packages,))
    return cases


def valid_order(args: tuple, want: object, got: object) -> bool:
    """Any order that puts every package after its dependencies; on bad input, the same error."""
    if isinstance(want, dict):  # the reference raised
        return got == want
    (packages,) = args
    return (
        isinstance(got, list)
        and all(type(p) is str for p in got)
        and sorted(got) == sorted(packages)
        and all(got.index(d) < got.index(p) for p, deps in packages.items() for d in deps)
    )


TASK = Task(
    id="dependency-toposort",
    title="Topological install order with cycle detection",
    prompt=PROMPT,
    tests=TESTS,
    reference=REFERENCE,
    entry="install_order",
    inputs=inputs,
    same=valid_order,
)
