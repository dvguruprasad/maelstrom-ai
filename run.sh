#!/usr/bin/env bash
# Test loop for the Maelstrom workshop.
#
#   ./run.sh              # run the echo test (default)
#   ./run.sh echo         # same thing
#   ./run.sh broadcast    # run the broadcast workload against broadcast.py
#   ./run.sh unit         # run the unit tests in tests/
#   ./run.sh serve        # open the results viewer at http://localhost:8080
#
# On first run this downloads the latest Maelstrom release into ./maelstrom/.
set -euo pipefail

cd "$(dirname "$0")"
ROOT="$(pwd)"
MAELSTROM_DIR="$ROOT/maelstrom"
MAELSTROM="$MAELSTROM_DIR/maelstrom"
URL="https://github.com/jepsen-io/maelstrom/releases/latest/download/maelstrom.tar.bz2"

check_prereqs() {
  local missing=0
  if ! java -version >/dev/null 2>&1; then
    echo "!! Java (JDK 11+) not found.  macOS: brew install openjdk" >&2; missing=1
  fi
  command -v python3 >/dev/null || { echo "!! python3 not found." >&2; missing=1; }
  command -v gnuplot >/dev/null || echo "-- note: gnuplot not found (brew install gnuplot); without it the run ends with valid? :unknown instead of a clean pass." >&2
  command -v dot >/dev/null     || echo "-- note: graphviz not found (brew install graphviz); needed in later chapters." >&2
  [ "$missing" -eq 0 ] || exit 1
}

ensure_maelstrom() {
  if [ ! -x "$MAELSTROM" ]; then
    echo ">> Downloading latest Maelstrom release..."
    curl -fSL "$URL" -o "$ROOT/maelstrom.tar.bz2"
    tar -xjf "$ROOT/maelstrom.tar.bz2" -C "$ROOT"
    rm -f "$ROOT/maelstrom.tar.bz2"
  fi
}

check_prereqs
ensure_maelstrom

cmd="${1:-echo}"
shift || true

# The maelstrom wrapper expects to be run from its own directory, so we
# pass absolute paths for our node binaries.
cd "$MAELSTROM_DIR"
case "$cmd" in
  echo)
    chmod +x "$ROOT/echo.py"
    ./maelstrom test -w echo --bin "$ROOT/echo.py" --node-count 1 --time-limit 10 "$@"
    ;;
  broadcast)
    chmod +x "$ROOT/broadcast.py"
    ./maelstrom test -w broadcast --bin "$ROOT/broadcast.py" --node-count 5 --time-limit 20 --rate 10 "$@"
    ;;
  unit)
    cd "$ROOT"
    python3 -m unittest discover -s tests -v "$@"
    ;;
  serve)
    ./maelstrom serve
    ;;
  *)
    echo "Unknown command: $cmd (try: echo, broadcast, unit, serve)" >&2
    exit 1
    ;;
esac
