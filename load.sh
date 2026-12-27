#!/usr/bin/env bash
# usage: ./load.sh [requests] [parallel]
seq "${1:-20000}" | xargs -P "${2:-10}" -I{} curl -s -o /dev/null -w '%{http_code}\n' \
  -H 'Content-Type: application/json' \
  -d '{"region":"cairo","operator":"op_a","latency_ms":120,"throughput":8}' \
  http://localhost:30080/predict | sort | uniq -c
