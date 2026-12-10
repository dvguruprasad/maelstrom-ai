# maelstrom-ai

Working through the [Maelstrom](https://github.com/jepsen-io/maelstrom) distributed-systems workshop.

## Prerequisites (macOS)

```sh
brew install openjdk gnuplot graphviz
```

Maelstrom needs JDK 11+. The servers here are plain Python 3 with no extra packages.

## Test loop

```sh
./run.sh          # runs the echo workload against echo.py
./run.sh broadcast  # runs the broadcast workload against broadcast.py
./run.sh unit     # unit tests for node.py
./run.sh serve    # results viewer at http://localhost:8080
```

The first run downloads the latest Maelstrom release into `./maelstrom/`.
Results and node logs go to `./maelstrom/store/latest/`.
Look at `node-logs/n0.log` for anything the server wrote to stderr.

Extra flags are passed through to Maelstrom, for example `./run.sh echo --log-stderr`.

## Progress

- [x] 1. Echo (`echo.py`)
- [ ] 2. Unique IDs
- [x] Reusable concurrent node (`node.py`)
- [x] 3.1 Broadcast: gossip over the topology (`broadcast.py`)
- [ ] 3.2 Broadcast performance and fault tolerance
