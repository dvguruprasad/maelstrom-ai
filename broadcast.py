#!/usr/bin/env python3
from node import Node


class Broadcast:
    def __init__(self, node):
        self.node = node
        self.neighbors = []
        self.messages = set()

        node.on("topology", self.handle_topology)
        node.on("broadcast", self.handle_broadcast)
        node.on("gossip", self.handle_gossip)
        node.on("read", self.handle_read)

    def handle_topology(self, request):
        neighbors = request["body"]["topology"][self.node.node_id]
        with self.node.lock:
            self.neighbors = list(neighbors)
        self.node.log(f"My neighbors are {neighbors}")
        self.node.reply(request, {"type": "topology_ok"})

    def handle_broadcast(self, request):
        self.store_and_spread(request["body"]["message"])
        self.node.reply(request, {"type": "broadcast_ok"})

    def handle_gossip(self, gossip):
        self.store_and_spread(gossip["body"]["message"])

    def store_and_spread(self, message):
        # Check-and-add must be one step under the lock: otherwise two threads
        # receiving the same message could both see it as new and both gossip it.
        with self.node.lock:
            if message in self.messages:
                return
            self.messages.add(message)
            neighbors = list(self.neighbors)
        for neighbor in neighbors:
            self.node.send(neighbor, {"type": "gossip", "message": message})

    def handle_read(self, request):
        with self.node.lock:
            messages = list(self.messages)
        self.node.reply(request, {"type": "read_ok", "messages": messages})


if __name__ == "__main__":
    Broadcast(Node()).node.main()
