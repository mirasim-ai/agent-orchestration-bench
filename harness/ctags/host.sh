#!/bin/bash
# host.sh '<command line>': run it on the Docker host. Set BENCH_HOST=user@host to go through ssh; unset = this machine.
if [ -n "${BENCH_HOST:-}" ]; then exec ssh -o ServerAliveInterval=15 "$BENCH_HOST" "$@"; else exec bash -c "$*"; fi
