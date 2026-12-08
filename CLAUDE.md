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
./run.sh serve        # results viewer at http://localhost:8080
```

Useful flags: `--node-count N`, `--time-limit S`, `--rate R`, `--concurrency N`,
`--latency MS`, `--nemesis partition`, `--availability total`, `--log-stderr`,
`--log-net-send --log-net-recv`.

Prerequisites (macOS): `brew install openjdk gnuplot graphviz`. Without gnuplot the
perf checker errors and the overall result is `valid? :unknown` even if the workload passes.

`run.sh` downloads the latest Maelstrom release into `./maelstrom/` on first run
(git-ignored). Results land in `maelstrom/store/latest/`: `history.txt`, `results.edn`,
`messages.svg`, and `node-logs/n*.log` (each node's stderr).

## Layout

- `echo.py` - chapter 2, echo workload (done)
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
- Don't mutate argument dicts (copy before adding fields, as `reply` does).
- Once nodes become multi-threaded (broadcast onwards): one reader thread for STDIN,
  handlers off the reader thread, a re-entrant lock around msg_id allocation + the
  STDOUT write, a separate lock for logging, snapshot shared state under the lock
  before sending it, and never hold the lock while waiting for an RPC reply.
- Simulated network facts worth remembering: client<->node messages have zero latency
  and are never partitioned; latency and partitions only affect node<->node traffic.
