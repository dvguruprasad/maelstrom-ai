# CLAUDE.md

Guidance for Claude when working in this repository.

## What this is

A learning repo for working through the [Maelstrom](https://github.com/jepsen-io/maelstrom)
distributed-systems workshop (jepsen-io). Each chapter's node is written in Python 3
and tested with Maelstrom. The goal is understanding, so explain the reasoning behind
design choices (concurrency, message flow, fault handling) and check claims against
the Maelstrom docs or source rather than memory.

## Commands

```sh
./run.sh              # run the echo workload against echo.py (default)
./run.sh echo [flags] # extra flags pass through to `maelstrom test`
./run.sh broadcast [flags]  # broadcast workload: 5 nodes, 20 s, rate 10 by default
./run.sh unit         # unit tests in tests/ (node.py concurrency behaviour)
./run.sh serve        # results viewer at http://localhost:8080
```

## Workflow rule

After **every** code change, run the tests: `./run.sh unit` plus the Maelstrom test for
each affected workload (for node.py changes, every workload built on it). If anything
fails, fix it before moving on to the next feature/story. Ask the user for review at
the agreed checkpoints before starting the next feature.

Useful flags: `--node-count N`, `--time-limit S`, `--rate R`, `--concurrency N`,
`--latency MS`, `--nemesis partition`, `--availability total`, `--log-stderr`,
`--log-net-send --log-net-recv`.

Prerequisites (macOS): `brew install openjdk gnuplot graphviz`. Without gnuplot the
perf checker errors and the overall result is `valid? :unknown` even if the workload passes.

`run.sh` downloads the latest Maelstrom release into `./maelstrom/` on first run
(git-ignored). Results land in `maelstrom/store/latest/`: `history.txt`, `results.edn`,
`messages.svg`, and `node-logs/n*.log` (each node's stderr).

## Layout

- `node.py` - reusable Node: STDIN reader, handler registry, per-message handler
  threads, locks, send/reply/log, error replies. All workloads build on it.
- `tests/test_node.py` - unit tests for node.py's concurrency guarantees
- `echo.py` - chapter 2, echo workload (done)
- `broadcast.py` - chapter 3.1, gossip broadcast over the given topology. Node-to-node
  messages use type `gossip` (fire-and-forget, no reply); client requests use `broadcast`.
- `run.sh` - test runner; add a case per workload as chapters are added
- `README.md` - setup notes and chapter progress checklist

## Protocol rules (from doc/protocol.md)

- Nodes read JSON messages from STDIN, one per line, and write JSON messages to STDOUT.
  **Nothing but messages may go to STDOUT**: a stray print fails the run.
- Logging goes to STDERR (optional, but STDERR is the only place for it).
- Reply to `init` with `init_ok`; remember `node_id` and use it as `src`.
- `msg_id` must be unique per node; replies set `in_reply_to` to the request's `msg_id`.
- Error replies use `{"type": "error", "code": ..., "text": ...}`; codes < 1000 are
  Maelstrom's, and definite vs indefinite matters for checkers.

## Conventions

- Python 3 standard library only; no third-party packages.
- Write intention-revealing code: good, consistent names for classes, methods and
  variables. Comment only what is hard to understand (locks, concurrency primitives,
  protocol subtleties); never comment code whose intent the names already reveal.
- Don't mutate argument dicts (copy before adding fields, as `reply` does).
- Once nodes become multi-threaded (broadcast onwards): one reader thread for STDIN,
  handlers off the reader thread, a re-entrant lock around msg_id allocation + the
  STDOUT write, a separate lock for logging, snapshot shared state under the lock
  before sending it, and never hold the lock while waiting for an RPC reply.
- Simulated network facts worth remembering: client<->node messages have zero latency
  and are never partitioned; latency and partitions only affect node<->node traffic.
