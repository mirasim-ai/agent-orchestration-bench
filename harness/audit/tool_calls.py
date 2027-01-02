#!/usr/bin/env python3
"""Audit tool-call waiting time in Mira session records.

Input: <sessions-root>/*/*/turns.jsonl
Output: aggregate JSON or Markdown. Session text and command bodies are never printed.
"""

from __future__ import annotations

import argparse
import collections
import json
import statistics
import sys
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple


def percentile(values: List[float], fraction: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    return ordered[round((len(ordered) - 1) * fraction)]


def merged_seconds(intervals: Iterable[Tuple[float, float]]) -> float:
    merged: List[List[float]] = []
    for start, end in sorted(intervals):
        if not merged or start > merged[-1][1]:
            merged.append([start, end])
        elif end > merged[-1][1]:
            merged[-1][1] = end
    return sum(end - start for start, end in merged) / 1000.0


def load_records(root: Path) -> Tuple[List[dict], List[dict], List[str]]:
    calls: List[dict] = []
    turns: List[dict] = []
    errors: List[str] = []
    for path in sorted(root.glob("*/*/turns.jsonl")):
        try:
            with path.open(encoding="utf-8") as handle:
                for line_number, line in enumerate(handle, 1):
                    try:
                        turn = json.loads(line)
                    except json.JSONDecodeError as exc:
                        errors.append(f"{path}:{line_number}: {exc}")
                        continue
                    session_id = turn.get("sessionId") or path.parent.name
                    start = turn.get("startedAt")
                    end = turn.get("updatedAt")
                    if isinstance(start, (int, float)) and isinstance(end, (int, float)) and end >= start:
                        turns.append({"session": session_id, "start": start, "end": end})
                    for call in turn.get("toolCalls") or []:
                        call_start = call.get("startedAt")
                        call_end = call.get("endedAt")
                        if not (
                            isinstance(call_start, (int, float))
                            and isinstance(call_end, (int, float))
                            and call_end >= call_start
                        ):
                            continue
                        calls.append(
                            {
                                "session": session_id,
                                "name": call.get("name") or "unknown",
                                "summary": call.get("summary") or "",
                                "status": call.get("status") or "unknown",
                                "start": call_start,
                                "end": call_end,
                                "seconds": (call_end - call_start) / 1000.0,
                            }
                        )
        except OSError as exc:
            errors.append(f"{path}: {exc}")
    return calls, turns, errors


def summarize(calls: List[dict], turns: List[dict]) -> dict:
    wall_seconds = sum((turn["end"] - turn["start"]) / 1000.0 for turn in turns)
    per_session: Dict[str, List[Tuple[float, float]]] = collections.defaultdict(list)
    for call in calls:
        per_session[call["session"]].append((call["start"], call["end"]))
    session_union_seconds = sum(merged_seconds(intervals) for intervals in per_session.values())
    non_workflow_seconds = merged_seconds(
        (call["start"], call["end"]) for call in calls if call["name"] != "Workflow"
    )

    by_tool: Dict[str, List[dict]] = collections.defaultdict(list)
    for call in calls:
        by_tool[call["name"]].append(call)
    tool_rows = []
    for name, rows in by_tool.items():
        durations = [row["seconds"] for row in rows]
        tool_rows.append(
            {
                "name": name,
                "count": len(rows),
                "gross_seconds": round(sum(durations), 3),
                "mean_seconds": round(statistics.mean(durations), 3),
                "p95_seconds": round(percentile(durations, 0.95), 3),
                "max_seconds": round(max(durations), 3),
                "failed": sum(row["status"] == "failed" for row in rows),
            }
        )
    tool_rows.sort(key=lambda row: row["gross_seconds"], reverse=True)

    bash = [row for row in calls if row["name"] == "Bash"]
    workflow = [row for row in calls if row["name"] == "Workflow"]
    long_bash = [row for row in bash if row["seconds"] >= 30]
    rerun_workflow = [row for row in workflow if "重跑" in row["summary"]]

    return {
        "sessions": len({call["session"] for call in calls} | {turn["session"] for turn in turns}),
        "turns": len(turns),
        "calls": len(calls),
        "wall_seconds": round(wall_seconds, 3),
        "gross_tool_seconds": round(sum(call["seconds"] for call in calls), 3),
        "session_union_tool_seconds": round(session_union_seconds, 3),
        "non_workflow_union_seconds": round(non_workflow_seconds, 3),
        "session_union_wait_share": round(session_union_seconds / wall_seconds, 6) if wall_seconds else 0.0,
        "non_workflow_wait_share": round(non_workflow_seconds / wall_seconds, 6) if wall_seconds else 0.0,
        "median_call_seconds": round(statistics.median(call["seconds"] for call in calls), 3) if calls else 0.0,
        "p95_call_seconds": round(percentile([call["seconds"] for call in calls], 0.95), 3),
        "max_call_seconds": round(max((call["seconds"] for call in calls), default=0.0), 3),
        "by_tool": tool_rows,
        "bash": {
            "count": len(bash),
            "over_30s_count": len(long_bash),
            "over_30s_gross_seconds": round(sum(row["seconds"] for row in long_bash), 3),
            "over_60s_count": sum(row["seconds"] >= 60 for row in bash),
            "over_60s_gross_seconds": round(sum(row["seconds"] for row in bash if row["seconds"] >= 60), 3),
            "max_seconds": round(max((row["seconds"] for row in bash), default=0.0), 3),
        },
        "workflow": {
            "count": len(workflow),
            "gross_seconds": round(sum(row["seconds"] for row in workflow), 3),
            "union_seconds": round(merged_seconds((row["start"], row["end"]) for row in workflow), 3),
            "failed_count": sum(row["status"] == "failed" for row in workflow),
            "rerun_count": len(rerun_workflow),
            "rerun_gross_seconds": round(sum(row["seconds"] for row in rerun_workflow), 3),
            "max_seconds": round(max((row["seconds"] for row in workflow), default=0.0), 3),
        },
    }


def format_duration(seconds: float) -> str:
    minutes, secs = divmod(round(seconds), 60)
    hours, minutes = divmod(minutes, 60)
    if hours:
        return f"{hours}h {minutes}m {secs}s"
    return f"{minutes}m {secs}s"


def render_markdown(summary: dict, calls: List[dict], errors: List[str]) -> str:
    lines = [
        "# Tool-call waiting audit",
        "",
        f"- Sessions: {summary['sessions']}",
        f"- Turns: {summary['turns']}",
        f"- Tool calls: {summary['calls']}",
        f"- Turn wall time: {format_duration(summary['wall_seconds'])}",
        f"- Tool-active waiting (session union): {format_duration(summary['session_union_tool_seconds'])} ({summary['session_union_wait_share']:.1%})",
        f"- Foreground waiting (excluding Workflow): {format_duration(summary['non_workflow_union_seconds'])} ({summary['non_workflow_wait_share']:.1%})",
        f"- Gross tool time: {format_duration(summary['gross_tool_seconds'])} (parallel calls overlap; not real waiting)",
        "",
        "## By tool",
        "",
        "| Tool | Calls | Gross | Mean | P95 | Max | Failed |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for row in summary["by_tool"][:20]:
        lines.append(
            f"| {row['name']} | {row['count']} | {format_duration(row['gross_seconds'])} | "
            f"{row['mean_seconds']:.3f}s | {row['p95_seconds']:.3f}s | {row['max_seconds']:.3f}s | {row['failed']} |"
        )

    lines.extend(
        [
            "",
            "## Long tails",
            "",
            f"- Bash >=30s: {summary['bash']['over_30s_count']} calls, {format_duration(summary['bash']['over_30s_gross_seconds'])}",
            f"- Bash >=60s: {summary['bash']['over_60s_count']} calls, {format_duration(summary['bash']['over_60s_gross_seconds'])}",
            f"- Workflow: {summary['workflow']['count']} calls, union {format_duration(summary['workflow']['union_seconds'])}, max {summary['workflow']['max_seconds']:.3f}s",
            f"- Workflow failures: {summary['workflow']['failed_count']}; reruns: {summary['workflow']['rerun_count']} ({format_duration(summary['workflow']['rerun_gross_seconds'])})",
            "",
            "## Slowest foreground calls",
            "",
            "| Seconds | Tool | Status | Session | Summary |",
            "|---:|---|---|---|---|",
        ]
    )
    foreground = sorted((row for row in calls if row["name"] != "Workflow"), key=lambda row: row["seconds"], reverse=True)
    for row in foreground[:20]:
        summary_text = row["summary"].replace("|", "\\|")[:160]
        lines.append(f"| {row['seconds']:.3f} | {row['name']} | {row['status']} | {row['session']} | {summary_text} |")

    lines.extend(
        [
            "",
            "## Interpretation",
            "",
            "- Session-union waiting counts each session separately; concurrent sessions can overlap in real time.",
            "- Workflow rows are background task lifetimes, not proof that launch blocked.",
            "- Parallel batches can give fast tools the batch end time; treat single-call timing as an upper bound when timing scope is unknown.",
            "- The audit reports evidence only; it does not prove a 10x end-to-end speedup.",
        ]
    )
    if errors:
        lines.extend(["", "## Parse errors", ""])
        lines.extend(f"- {error}" for error in errors)
    return "\n".join(lines) + "\n"


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Audit tool-call waiting time in Mira session records")
    parser.add_argument("root", type=Path, help="directory containing <agent>/<session>/turns.jsonl")
    parser.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
    args = parser.parse_args(argv)

    calls, turns, errors = load_records(args.root)
    if not calls:
        print(f"No tool calls found under {args.root}", file=sys.stderr)
        return 2
    summary = summarize(calls, turns)
    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    else:
        print(render_markdown(summary, calls, errors))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
