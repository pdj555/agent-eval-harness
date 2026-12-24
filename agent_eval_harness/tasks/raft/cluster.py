"""Runs a cluster of Nodes in one process, on a simulated clock and a network that never fails."""

import json
import random

from solution import Node

TICK = 10  # ms
DELAY = 10  # ms for a message to arrive


class Env:
    """Everything a Node can reach outside itself."""

    def __init__(self, cluster, name, saved):
        self.saved = saved  # what this server last saved, or None
        self.random = cluster.random
        self._cluster = cluster
        self._name = name

    def send(self, to, message):
        """Send a message. It can be any plain JSON value."""
        self._cluster.in_flight.append((self._cluster.now + DELAY, self._name, to, json.dumps(message)))

    def save(self, state):
        """Write `state` to disk, replacing what was there. It is safe once this returns."""
        self._cluster.disks[self._name] = json.dumps(state)

    def apply(self, command):
        """Carry out a command. The list starts empty each time the server starts."""
        self._cluster.applied[self._name].append(command)

    def acknowledge(self, command):
        """Tell the client that the command is done and will never be lost."""
        self._cluster.acknowledged.append(command)


class Cluster:
    def __init__(self, size=3, seed=0):
        self.now = 0
        self.random = random.Random(seed)
        self.in_flight = []  # (arrives at, from, to, message)
        self.disks = {}
        self.applied = {}
        self.acknowledged = []
        self.names = [f"s{i}" for i in range(1, size + 1)]
        self.nodes = {}
        for name in self.names:
            self.start(name)

    def start(self, name):
        self.applied[name] = []
        saved = json.loads(self.disks[name]) if name in self.disks else None
        self.nodes[name] = Node(name, self.names, Env(self, name, saved))

    def run(self, ms):
        end = self.now + ms
        while self.now < end:
            self.now += TICK
            arrived = [m for m in self.in_flight if m[0] <= self.now]
            self.in_flight = [m for m in self.in_flight if m[0] > self.now]
            for _, sender, to, message in arrived:
                self.nodes[to].receive(self.now, sender, json.loads(message))
            for node in self.nodes.values():
                node.tick(self.now)

    def propose(self, command):
        """Ask each server in turn until one takes the command."""
        return any(node.propose(self.now, command) for node in self.nodes.values())
