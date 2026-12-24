"""One server in a cluster that agrees on a list of commands (the Raft algorithm)."""

HEARTBEAT = 50  # ms between messages from the leader
ELECTION = (150, 300)  # ms without a leader before a server tries to become one


class Node:
    def __init__(self, name, cluster, env):
        self.name = name
        self.others = [n for n in cluster if n != name]
        self.majority = len(cluster) // 2 + 1
        self.env = env
        self.role = "follower"
        saved = env.saved or {"term": 0, "voted_for": None, "log": []}
        self.term = saved["term"]
        self.voted_for = saved["voted_for"]
        self.votes = set()  # who, not how many: a reply can arrive twice
        self.log = saved["log"]  # [term, command]; index 1 is log[0]; a None command is a leader's first entry
        self.commit = 0  # highest index known to be on a majority
        self.applied = 0
        self.next = {}  # leader only: next index to send each server
        self.match = {}  # leader only: highest index known to be on each server
        self.waiting = {}  # index -> (term, command) to acknowledge once it is applied
        self.election_at = None
        self.heartbeat_at = 0

    # What the cluster calls

    def tick(self, now):
        """Called every 10 ms."""
        self.now = now
        if self.election_at is None:
            self.reset_election_timer()
        if self.role == "leader":
            if now >= self.heartbeat_at:
                self.broadcast()
        elif now >= self.election_at:
            self.start_election()

    def propose(self, now, command):
        """A client asks for `command`. True if this server is the leader and took it."""
        self.now = now
        if self.role != "leader":
            return False
        self.log.append([self.term, command])
        self.save()
        self.waiting[len(self.log)] = (self.term, command)
        self.broadcast()
        return True

    def receive(self, now, sender, message):
        self.now = now
        if message["term"] > self.term:
            self.term = message["term"]
            self.voted_for = None
            self.save()
            self.become_follower()
        getattr(self, "on_" + message["type"])(sender, message)

    # Elections

    def start_election(self):
        self.role = "candidate"
        self.term += 1
        self.voted_for = self.name
        self.save()
        self.votes = {self.name}
        self.reset_election_timer()
        for other in self.others:
            self.send(other, "vote", last_index=len(self.log), last_term=self.term_at(len(self.log)))

    def on_vote(self, sender, m):
        mine = (self.term_at(len(self.log)), len(self.log))
        granted = (
            m["term"] == self.term and (m["last_term"], m["last_index"]) >= mine and self.voted_for in (None, sender)
        )
        if granted:
            self.voted_for = sender
            self.save()
            self.reset_election_timer()
        self.send(sender, "vote_reply", granted=granted)

    def on_vote_reply(self, sender, m):
        if self.role != "candidate" or m["term"] != self.term:
            return
        if m["granted"]:
            self.votes.add(sender)
            if len(self.votes) >= self.majority:
                self.become_leader()

    def become_leader(self):
        self.role = "leader"
        self.log.append([self.term, None])
        self.save()
        # What another term learned about the others says nothing about their logs now.
        self.next = dict.fromkeys(self.others, len(self.log))
        self.match = {}
        self.broadcast()

    def become_follower(self):
        self.role = "follower"
        self.votes = set()
        self.reset_election_timer()

    # Copying the log

    def broadcast(self):
        for other in self.others:
            self.send_entries(other)
        self.heartbeat_at = self.now + HEARTBEAT

    def send_entries(self, other):
        previous = self.next[other] - 1
        self.send(
            other,
            "append",
            previous=previous,
            previous_term=self.term_at(previous),
            entries=self.log[previous:],
            commit=self.commit,
        )

    def on_append(self, sender, m):
        if m["term"] < self.term:
            self.send(sender, "append_reply", ok=False, match=len(self.log))
            return
        if self.role == "candidate":
            self.become_follower()
        self.reset_election_timer()
        previous = m["previous"]
        if previous > len(self.log) or self.term_at(previous) != m["previous_term"]:
            self.send(sender, "append_reply", ok=False, match=min(previous, len(self.log)))
            return
        for index, entry in enumerate(m["entries"], previous + 1):
            if index <= len(self.log) and self.term_at(index) != entry[0]:
                del self.log[index - 1 :]
            if index > len(self.log):
                self.log.append(entry)
        if m["entries"]:
            self.save()
        # The leader vouches for the log up to its last entry here. Anything after may be stale.
        match = previous + len(m["entries"])
        if min(m["commit"], match) > self.commit:
            self.commit = min(m["commit"], match)
            self.apply_committed()
        self.send(sender, "append_reply", ok=True, match=match)

    def on_append_reply(self, sender, m):
        if self.role != "leader" or m["term"] != self.term:
            return
        if m["ok"]:
            # Replies can arrive out of order. An old one must not undo a newer one.
            self.match[sender] = max(self.match.get(sender, 0), m["match"])
            self.next[sender] = max(self.next[sender], self.match[sender] + 1)
            self.advance_commit()
        else:
            self.next[sender] = max(self.match.get(sender, 0) + 1, min(self.next[sender] - 1, m["match"] + 1))
            self.send_entries(sender)

    def advance_commit(self):
        for index in range(len(self.log), self.commit, -1):
            if self.term_at(index) != self.term:
                break
            if 1 + sum(self.match.get(o, 0) >= index for o in self.others) >= self.majority:
                self.commit = index
                self.apply_committed()
                break

    def apply_committed(self):
        while self.applied < self.commit:
            self.applied += 1
            command = self.log[self.applied - 1][1]
            if command is not None:
                self.env.apply(command)
            if self.applied in self.waiting:
                # Another leader's entry may have taken this place in the log.
                term, command = self.waiting.pop(self.applied)
                if term == self.log[self.applied - 1][0]:
                    self.env.acknowledge(command)

    # Helpers

    def save(self):
        """Before any message that depends on it."""
        self.env.save({"term": self.term, "voted_for": self.voted_for, "log": self.log})

    def term_at(self, index):
        return self.log[index - 1][0] if index else 0

    def send(self, to, kind, **fields):
        self.env.send(to, {"type": kind, "term": self.term, **fields})

    def reset_election_timer(self):
        self.election_at = self.now + self.env.random.uniform(*ELECTION)
