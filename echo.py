#!/usr/bin/env python3
from node import Node

node = Node()


def handle_echo(request):
    node.reply(request, {"type": "echo_ok", "echo": request["body"]["echo"]})


node.on("echo", handle_echo)

if __name__ == "__main__":
    node.main()
