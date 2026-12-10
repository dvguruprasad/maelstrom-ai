import io
import json
import os
import sys
import threading
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from node import Node, NOT_SUPPORTED, CRASH  # noqa: E402


class InterleavingStream(io.StringIO):
    def write(self, text):
        for start in range(0, len(text), 7):
            super().write(text[start:start + 7])
            # Hand the GIL to another thread mid-write, so any write that
            # isn't protected by a lock gets interleaved with another one.
            time.sleep(0)
        return len(text)


def message_line(src, dest, body):
    return json.dumps({"src": src, "dest": dest, "body": body})


def init_line(node_id="n1", node_ids=("n1", "n2")):
    return message_line("c0", node_id, {"type": "init", "msg_id": 1,
                                        "node_id": node_id, "node_ids": list(node_ids)})


def stdin_of(*lines):
    return io.StringIO("".join(line + "\n" for line in lines))


def sent_messages(stdout):
    return [json.loads(line) for line in stdout.getvalue().splitlines() if line]


class NodeConcurrencyTest(unittest.TestCase):
    def test_concurrent_sends_produce_whole_lines_and_unique_msg_ids(self):
        stdout, stderr = InterleavingStream(), InterleavingStream()
        node = Node(stdout=stdout, stderr=stderr)
        node.node_id = "n1"
        sender_count, sends_per_sender = 16, 50

        def send_many(sender):
            for i in range(sends_per_sender):
                node.send("c1", {"type": "x", "sender": sender, "i": i})

        senders = [threading.Thread(target=send_many, args=(s,)) for s in range(sender_count)]
        for sender in senders:
            sender.start()
        for sender in senders:
            sender.join()

        messages = sent_messages(stdout)
        self.assertEqual(len(messages), sender_count * sends_per_sender)
        msg_ids = [m["body"]["msg_id"] for m in messages]
        self.assertEqual(len(set(msg_ids)), len(msg_ids))
        for log_line in stderr.getvalue().splitlines():
            self.assertTrue(log_line.startswith("Sent {"), log_line)

    def test_reply_leaves_callers_body_unchanged(self):
        stdout = io.StringIO()
        node = Node(stdout=stdout, stderr=io.StringIO())
        node.node_id = "n1"
        body = {"type": "echo_ok", "echo": "hi"}

        node.reply({"src": "c1", "body": {"msg_id": 7}}, body)

        self.assertEqual(body, {"type": "echo_ok", "echo": "hi"})
        reply = sent_messages(stdout)[0]["body"]
        self.assertEqual(reply["in_reply_to"], 7)
        self.assertIn("msg_id", reply)

    def test_slow_handler_does_not_block_other_messages(self):
        fast_handled = threading.Event()

        def handle_slow(request):
            fast_handled.wait(5)
            node.reply(request, {"type": "slow_ok"})

        def handle_fast(request):
            node.reply(request, {"type": "fast_ok"})
            # Only reachable while handle_slow is still waiting, i.e. concurrently.
            fast_handled.set()

        stdout = io.StringIO()
        node = Node(stdin=stdin_of(init_line(),
                                   message_line("c1", "n1", {"type": "slow", "msg_id": 2}),
                                   message_line("c2", "n1", {"type": "fast", "msg_id": 3})),
                    stdout=stdout, stderr=io.StringIO())
        node.on("slow", handle_slow)
        node.on("fast", handle_fast)

        started = time.monotonic()
        node.main()

        self.assertLess(time.monotonic() - started, 4)
        self.assertEqual([m["body"]["type"] for m in sent_messages(stdout)],
                         ["init_ok", "fast_ok", "slow_ok"])

    def test_init_completes_before_later_handlers_run(self):
        node_ids_seen_by_handler = []
        stdout = io.StringIO()
        node = Node(stdin=stdin_of(init_line("n3", ["n1", "n2", "n3"]),
                                   message_line("c1", "n3", {"type": "who", "msg_id": 2})),
                    stdout=stdout, stderr=io.StringIO())

        def handle_who(request):
            node_ids_seen_by_handler.append(node.node_id)
            node.reply(request, {"type": "who_ok"})

        node.on("who", handle_who)
        node.main()

        self.assertEqual(node_ids_seen_by_handler, ["n3"])
        self.assertTrue(all(m["src"] == "n3" for m in sent_messages(stdout)))

    def test_unknown_type_gets_not_supported_error(self):
        stdout = io.StringIO()
        Node(stdin=stdin_of(init_line(), message_line("c1", "n1", {"type": "nope", "msg_id": 2})),
             stdout=stdout, stderr=io.StringIO()).main()

        error = sent_messages(stdout)[-1]["body"]
        self.assertEqual((error["type"], error["code"], error["in_reply_to"]),
                         ("error", NOT_SUPPORTED, 2))

    def test_unhandled_reply_gets_no_error_back(self):
        stdout = io.StringIO()
        Node(stdin=stdin_of(init_line(),
                            message_line("n2", "n1", {"type": "gossip_ok", "msg_id": 5, "in_reply_to": 9}),
                            message_line("n2", "n1", {"type": "error", "code": 10, "msg_id": 6,
                                                      "in_reply_to": 10})),
             stdout=stdout, stderr=io.StringIO()).main()

        self.assertEqual([m["body"]["type"] for m in sent_messages(stdout)], ["init_ok"])

    def test_failing_handler_gets_crash_error_and_node_keeps_running(self):
        stdout, stderr = io.StringIO(), io.StringIO()
        node = Node(stdin=stdin_of(init_line(),
                                   message_line("c1", "n1", {"type": "boom", "msg_id": 2}),
                                   message_line("c1", "n1", {"type": "ok", "msg_id": 3})),
                    stdout=stdout, stderr=stderr)
        node.on("boom", lambda request: 1 / 0)
        node.on("ok", lambda request: node.reply(request, {"type": "ok_ok"}))
        node.main()

        replies = {m["body"]["in_reply_to"]: m["body"] for m in sent_messages(stdout)}
        self.assertEqual(replies[2]["code"], CRASH)
        self.assertEqual(replies[3]["type"], "ok_ok")
        self.assertIn("ZeroDivisionError", stderr.getvalue())

    def test_registering_a_handler_twice_is_rejected(self):
        node = Node(stdout=io.StringIO(), stderr=io.StringIO())
        node.on("x", lambda request: None)
        with self.assertRaises(ValueError):
            node.on("x", lambda request: None)


if __name__ == "__main__":
    unittest.main()
