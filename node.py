"""A reusable Maelstrom node.

Concurrency model
-----------------
* The thread that calls ``main`` only reads and dispatches STDIN. Every
  message except ``init`` is handled on its own thread, so a slow handler
  can't stop other messages being read, and replies may go out in any order
  (clients match them by ``in_reply_to``).
* ``lock`` (re-entrant) guards node state: the msg_id counter, handler
  registration, node_id/node_ids, the running handler threads, and the STDOUT
  write. Looking a handler up is a single dict read and needs no lock.
  Re-entrant because code holding it may call ``send``, which takes it again.
* ``_log_lock`` guards STDERR. It is only ever taken innermost (nothing waits
  for ``lock`` while holding it), so the two locks can't deadlock.

Rules for handlers
------------------
* Snapshot shared state while holding ``node.lock`` and send the snapshot,
  never a live collection another thread may change mid-serialisation.
* Never hold ``node.lock`` while waiting on another thread (e.g. for an RPC
  reply): that thread may need the lock to make progress.
"""
import json
import sys
import threading
import traceback

NOT_SUPPORTED = 10
CRASH = 13


class Node:
    def __init__(self, stdin=None, stdout=None, stderr=None):
        self._stdin = stdin or sys.stdin
        self._stdout = stdout or sys.stdout
        self._stderr = stderr or sys.stderr

        self.node_id = None
        self.node_ids = []

        self._last_msg_id = 0
        self._handlers = {}
        self._handler_threads = []

        self.lock = threading.RLock()
        self._log_lock = threading.Lock()

        self.on("init", self._handle_init)

    def log(self, message):
        # Text and newline in one write under the lock: lines from different
        # threads can't merge.
        with self._log_lock:
            self._stderr.write(f"{message}\n")
            self._stderr.flush()

    def new_msg_id(self):
        with self.lock:
            # Read-modify-write: two threads could get the same id without the lock.
            self._last_msg_id += 1
            return self._last_msg_id

    def send(self, dest, body):
        with self.lock:
            body_with_id = {"msg_id": self.new_msg_id(), **body}
            message = {"src": self.node_id, "dest": dest, "body": body_with_id}
            line = json.dumps(message)
            # Whole line written and flushed while holding the lock, so two
            # concurrent sends can never produce one merged line.
            self._stdout.write(line + "\n")
            self._stdout.flush()
            self.log(f"Sent {line}")
        return message

    def reply(self, request, body):
        return self.send(request["src"], {**body, "in_reply_to": request["body"]["msg_id"]})

    def reply_error(self, message, code, text):
        # Answering a reply (or an error) with an error could make two nodes
        # bounce errors at each other forever, so only requests get one.
        if self._is_request(message):
            self.reply(message, {"type": "error", "code": code, "text": text})

    @staticmethod
    def _is_request(message):
        body = message["body"]
        return "msg_id" in body and "in_reply_to" not in body

    def on(self, msg_type, handler):
        # Usually called before main(); locked so registering later is safe too.
        with self.lock:
            if msg_type in self._handlers:
                raise ValueError(f"Already have a handler for {msg_type!r}")
            self._handlers[msg_type] = handler

    def main(self):
        for line in self._stdin:
            line = line.strip()
            if line:
                self._receive(line)
        self._wait_for_running_handlers()

    def _receive(self, line):
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            self.log(f"Could not parse {line!r}")
            return
        self.log(f"Received {line}")
        self._dispatch(message)

    def _dispatch(self, message):
        msg_type = message["body"].get("type")
        handler = self._handlers.get(msg_type)

        if handler is None:
            self.log(f"No handler for {json.dumps(message)}")
            self.reply_error(message, NOT_SUPPORTED, f"Unsupported message type {msg_type!r}")
        elif msg_type == "init":
            # Inline on the reader thread: node_id must be set before any
            # other handler can run.
            self._run_handler(handler, message)
        else:
            self._start_handler_thread(handler, message)

    def _start_handler_thread(self, handler, message):
        thread = threading.Thread(target=self._run_handler, args=(handler, message), daemon=True)
        with self.lock:
            self._handler_threads = [t for t in self._handler_threads if t.is_alive()]
            self._handler_threads.append(thread)
        thread.start()

    def _wait_for_running_handlers(self):
        with self.lock:
            running = list(self._handler_threads)
        # Joined outside the lock: handlers need it to send their replies.
        for thread in running:
            thread.join()

    def _run_handler(self, handler, message):
        try:
            handler(message)
        except Exception:
            self.log(f"Exception handling {json.dumps(message)}:\n{traceback.format_exc()}")
            # crash is an indefinite error: safe whatever the handler did before failing.
            self.reply_error(message, CRASH, "Handler raised an exception; see node log")

    def _handle_init(self, message):
        body = message["body"]
        with self.lock:
            self.node_id = body["node_id"]
            self.node_ids = list(body["node_ids"])
        self.log(f"Initialized node {self.node_id}")
        self.reply(message, {"type": "init_ok"})
