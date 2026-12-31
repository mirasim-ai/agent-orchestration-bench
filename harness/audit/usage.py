#!/usr/bin/env python3
"""usage.py <brain dir> <conversation id>...: tokens, cost, duration and off-whitelist tool calls per session.

Reads Antigravity CLI transcripts (<brain dir>/<id>/.system_generated/logs/transcript.jsonl).
The only allowed way to touch a file or run a command is ct-exec.sh; anything else counts as off-whitelist.
"""
import datetime
import json
import sys
from pathlib import Path

RATE = dict(input=2.0, output=12.0, cache_read=0.20)  # USD per 1M tokens
FORBIDDEN = {"read_file", "write_file", "edit_file", "search_web"}


def session(path):
    tok = dict(input=0, output=0, cache_read=0)
    times, tools, off, peak, models = [], 0, 0, 0, set()
    for line in path.read_text(errors="replace").splitlines():
        try:
            x = json.loads(line)
        except ValueError:
            continue
        if x.get("created_at"):
            times.append(datetime.datetime.fromisoformat(x["created_at"].replace("Z", "+00:00")).timestamp())
        if x.get("model"):
            models.add(x["model"])
        i, o, c = (int(x.get(k) or 0) for k in ("input_tokens", "output_tokens", "cache_read_tokens"))
        tok["input"] += i
        tok["output"] += o
        tok["cache_read"] += c
        peak = max(peak, i + c)
        for call in x.get("tool_calls") or []:
            name = call.get("name") or call.get("tool_name") or ""
            tools += 1
            args = call.get("args") or call.get("arguments") or {}
            cmd = args.get("CommandLine", "") if isinstance(args, dict) else str(args)
            off += name in FORBIDDEN or (name == "run_command" and "ct-exec.sh" not in cmd)
    return dict(
        models=sorted(models),
        duration_s=round(max(times) - min(times)) if times else 0,
        **{k + "_tokens": v for k, v in tok.items()},
        max_context_tokens=peak,
        tool_calls=tools,
        off_whitelist_tool_calls=off,
        est_cost_usd=round(sum(tok[k] * RATE[k] for k in RATE) / 1e6, 2),
    )


if __name__ == "__main__":
    for cid in sys.argv[2:]:
        p = Path(sys.argv[1]) / cid / ".system_generated/logs/transcript.jsonl"
        print(json.dumps(dict(session=cid, **session(p))))
