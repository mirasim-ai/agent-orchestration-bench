#!/usr/bin/env python3
"""Recompute the report's tables from the data in this folder: python3 results/summarize.py"""
import json
from collections import defaultdict
from pathlib import Path

D = Path(__file__).parent
lines = lambda p: [json.loads(x) for x in open(D / p)]
mean = lambda v: sum(v) / len(v)

print("== 44 production bugs (Claude Sonnet): root cause found, cost per bug")
Q = lines("code-diagnosis/scores.jsonl")
solo = [s for q in Q for s in q["solo"]]
base = round(mean([s["usd"] for s in solo]), 2)
print(f"  {'1 agent (mean of 4 runs)':<26}{100 * mean([s['score'] == 2 for s in solo]):.0f}%  ${base:.2f}")
for k in ("independent_then_merge", "live_board", "cross_review"):
    v = [q[k] for q in Q]
    usd = round(mean([x["usd"] for x in v]), 2)
    print(f"  {k:<26}{100 * mean([x['score'] == 2 for x in v]):.0f}%  ${usd:.2f}  {usd / base:.1f}x")

print("== HiddenBench: correct answers")
for m in ("sonnet-5-6", "haiku-5-5"):
    arms = defaultdict(list)
    for r in lines(f"hiddenbench/claude-{m}.jsonl"):
        arms[r["arm"]].append(r["ok"])
    print(f"  {m:<11}", "  ".join(f"{a} {sum(v)}/{len(v)} {100 * mean(v):.0f}%" for a, v in arms.items()))

S = lines("sessions.jsonl")
use = defaultdict(lambda: defaultdict(float))
for s in S:
    u = use[s["arm"]]
    u["n"] += 1
    u["h"] += s["duration_s"] / 3600
    u["usd"] += s["est_cost_usd"]
    u["tok"] += s["input_tokens"] + s["output_tokens"] + s["cache_read_tokens"]
    u["tools"] += s["tool_calls"]
    u["off"] += s["off_whitelist_tool_calls"]
final = {}
C = json.loads((D / "ctags/scores.json").read_text())
for s in C["snapshots"]:
    if s["arm"] not in final or s["at_s"] > final[s["arm"]]["at_s"]:
        final[s["arm"]] = s
print("== Rounds 3-4 (Gemini Neon XHigh)")
for a, u in use.items():
    p = final.get(a, {}).get("passed")
    tail = f"  {p}/{C['total_tests']} {100 * p / C['total_tests']:.1f}%  ${1000 * u['usd'] / p:.1f} per 1,000 passed" if p else ""
    print(f"  {a:<11}{u['n']:>3.0f} sessions {u['h']:.2f} h  ${u['usd']:.2f}  ${u['usd'] / u['h']:.1f}/h  {u['tools']:.0f} tool calls ({u['off']:.0f} off-whitelist){tail}")
print(f"  total {sum(u['tok'] for u in use.values()) / 1e9:.2f}B tokens, ${sum(u['usd'] for u in use.values()):.0f}")
long8 = sorted(s["cache_read_tokens"] / 1e6 for s in S if s["arm"] == "n_team8B" and s["duration_s"] > 2400)
print("  n_team8B long sessions, cache reads (M):", [round(x, 1) for x in long8])
qa = [s for s in S if s["role"] == "red-team-qa"]
work = [s["duration_s"] / 60 for s in S if s["arm"] == "n_sub1B_qa" and s["role"] == "worker"]
print(f"  S1-v2 workers {min(work):.0f}-{max(work):.0f} min; QA {min(s['duration_s'] for s in qa) / 60:.0f}-{max(s['duration_s'] for s in qa) / 60:.0f} min, ${sum(s['est_cost_usd'] for s in qa):.2f}")
solo52 = next(s for s in C["snapshots"] if s["arm"] == "n_soloB" and s["at_s"] == 3100)["passed"]
g = [100 * (final[a]["passed"] - b) / C["total_tests"] for a, b in (("n_fresh1B", solo52), ("n_sub1B_qa", final["n_fresh1B"]["passed"]), ("n_team8B", final["n_sub1B_qa"]["passed"]))]
print("  +20 pp split: short context %.1f pp (%.0f%%), parallel + QA %.1f pp (%.0f%%), not reached by S1-v2 %.1f pp (%.0f%%)" % sum(((x, 100 * x / sum(g)) for x in g), ()))
