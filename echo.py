#!/usr/bin/env python3
"""Maelstrom echo server.

Maelstrom talks to each node over STDIN/STDOUT: one JSON message per line.
Anything written to STDERR shows up in Maelstrom's node logs, so use that
for debugging. Never print debug output to STDOUT.

Messages look like:
    {"src": "c1", "dest": "n1", "body": {"type": "echo", "msg_id": 1, "echo": "..."}}
"""
import json
import sys


class Node:
    def __init__(self):
        self.node_id = None
        self.node_ids = []
        self.next_msg_id = 0

    def log(self, msg):
        print(msg, file=sys.stderr, flush=True)

    def send(self, dest, body):
        msg = {"src": self.node_id, "dest": dest, "body": body}
        sys.stdout.write(json.dumps(msg) + "\n")
        sys.stdout.flush()

    def reply(self, request, body):
        """Reply to a request, filling in msg_id and in_reply_to."""
        self.next_msg_id += 1
        body = dict(body)
        body["msg_id"] = self.next_msg_id
        body["in_reply_to"] = request["body"]["msg_id"]
        self.send(request["src"], body)

    def handle(self, msg):
        body = msg["body"]
        t = body["type"]

        if t == "init":
            self.node_id = body["node_id"]
            self.node_ids = body["node_ids"]
            self.log(f"Initialized node {self.node_id}")
            self.reply(msg, {"type": "init_ok"})

        elif t == "echo":
            self.reply(msg, {"type": "echo_ok", "echo": body["echo"]})

        else:
            self.log(f"Unknown message type: {t}")

    def run(self):
        for line in sys.stdin:
            line = line.strip()
            if not line:
                continue
            self.log(f"Received {line}")
            self.handle(json.loads(line))


if __name__ == "__main__":
    Node().run()
