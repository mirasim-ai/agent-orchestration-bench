#!/usr/bin/env python3
"""retention.py <results.jsonl> [benchmark.json]: share of facts held by one agent only that were actually said.

Rough keyword-overlap measure: a hidden fact counts as said when at least 60% of its words of 5+ letters
appear anywhere in the group's messages.
"""
import json
import re
import sys
from pathlib import Path

bench = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(__file__).with_name("benchmark.json")
hidden = {t["id"]: t["hidden_information"] for t in json.loads(bench.read_text())}
seen = {}
for line in open(sys.argv[1]):
    r = json.loads(line)
    if not r.get("log"):
        continue
    text = " ".join(m["s"] for m in r["log"]).lower()
    for fact in hidden[r["id"]]:
        words = set(re.findall(r"[a-z]{5,}", fact.lower()))
        seen.setdefault(r["arm"], []).append(sum(w in text for w in words) / max(1, len(words)) >= 0.6)
for arm, v in seen.items():
    print(f"{arm:<11}{sum(v)}/{len(v)}  {100 * sum(v) / len(v):.0f}%")
