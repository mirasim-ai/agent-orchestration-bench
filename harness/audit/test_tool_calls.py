import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tool_calls


class ToolCallAuditTests(unittest.TestCase):
    def write_session(self, root: Path, session: str, turns: list) -> None:
        path = root / "claude" / session / "turns.jsonl"
        path.parent.mkdir(parents=True)
        path.write_text("\n".join(json.dumps(turn) for turn in turns) + "\n", encoding="utf-8")

    def test_union_counts_overlapping_calls_once(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.write_session(
                root,
                "s1",
                [
                    {
                        "sessionId": "s1",
                        "startedAt": 0,
                        "updatedAt": 10_000,
                        "toolCalls": [
                            {"name": "Bash", "status": "done", "startedAt": 0, "endedAt": 5_000},
                            {"name": "Read", "status": "done", "startedAt": 2_000, "endedAt": 7_000},
                        ],
                    }
                ],
            )
            calls, turns, errors = tool_calls.load_records(root)
            summary = tool_calls.summarize(calls, turns)
            self.assertEqual(errors, [])
            self.assertEqual(summary["gross_tool_seconds"], 10.0)
            self.assertEqual(summary["session_union_tool_seconds"], 7.0)
            self.assertEqual(summary["non_workflow_union_seconds"], 7.0)
            self.assertEqual(summary["session_union_wait_share"], 0.7)

    def test_workflow_lifetime_is_separate_from_foreground_wait(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.write_session(
                root,
                "s1",
                [
                    {
                        "sessionId": "s1",
                        "startedAt": 0,
                        "updatedAt": 20_000,
                        "toolCalls": [
                            {"name": "Workflow", "status": "done", "startedAt": 0, "endedAt": 20_000},
                            {"name": "Bash", "status": "done", "startedAt": 5_000, "endedAt": 10_000},
                        ],
                    }
                ],
            )
            calls, turns, _ = tool_calls.load_records(root)
            summary = tool_calls.summarize(calls, turns)
            self.assertEqual(summary["workflow"]["union_seconds"], 20.0)
            self.assertEqual(summary["non_workflow_union_seconds"], 5.0)
            self.assertEqual(summary["session_union_tool_seconds"], 20.0)

    def test_long_bash_and_workflow_rerun_counters(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.write_session(
                root,
                "s1",
                [
                    {
                        "sessionId": "s1",
                        "startedAt": 0,
                        "updatedAt": 120_000,
                        "toolCalls": [
                            {"name": "Bash", "status": "done", "startedAt": 0, "endedAt": 90_000},
                            {"name": "Workflow", "status": "failed", "summary": "重跑批次", "startedAt": 0, "endedAt": 120_000},
                        ],
                    }
                ],
            )
            calls, turns, _ = tool_calls.load_records(root)
            summary = tool_calls.summarize(calls, turns)
            self.assertEqual(summary["bash"]["over_30s_count"], 1)
            self.assertEqual(summary["bash"]["over_60s_count"], 1)
            self.assertEqual(summary["bash"]["over_30s_gross_seconds"], 90.0)
            self.assertEqual(summary["workflow"]["failed_count"], 1)
            self.assertEqual(summary["workflow"]["rerun_count"], 1)

    def test_malformed_line_is_reported_not_silently_dropped(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "claude" / "s1" / "turns.jsonl"
            path.parent.mkdir(parents=True)
            path.write_text("not-json\n", encoding="utf-8")
            calls, turns, errors = tool_calls.load_records(root)
            self.assertEqual(calls, [])
            self.assertEqual(turns, [])
            self.assertEqual(len(errors), 1)

    def test_cli_emits_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.write_session(
                root,
                "s1",
                [{"sessionId": "s1", "startedAt": 0, "updatedAt": 1_000, "toolCalls": []}],
            )
            # Add one call so the CLI does not take the no-data exit path.
            path = root / "claude" / "s1" / "turns.jsonl"
            turn = json.loads(path.read_text(encoding="utf-8"))
            turn["toolCalls"] = [{"name": "Read", "status": "done", "startedAt": 0, "endedAt": 1_000}]
            path.write_text(json.dumps(turn) + "\n", encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(Path(tool_calls.__file__)), str(root), "--json"],
                check=True,
                capture_output=True,
                text=True,
            )
            payload = json.loads(result.stdout)
            self.assertEqual(payload["calls"], 1)
            self.assertEqual(payload["by_tool"][0]["name"], "Read")


if __name__ == "__main__":
    unittest.main()
