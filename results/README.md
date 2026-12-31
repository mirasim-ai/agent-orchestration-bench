# Results

`python3 results/summarize.py` recomputes the report's tables from these files.

| File | What it holds |
|---|---|
| `code-diagnosis/round1.json` | Round 1: a five-bug pilot, and the timing of the anchoring case in section 2.1 |
| `code-diagnosis/scores.jsonl` | Round 2: 44 bugs, one line each, anonymized. `score` is 2 = real mechanism found, 1 = right area only, 0 = missed. The report counts only 2. Costs and times include every agent the arm needed. Judge: Claude Sonnet, on shuffled conclusions without arm names. Q32 is the case where peer review made all four agents wrong |
| `hiddenbench/*.jsonl` | Round 2: every answer and discussion. Arms: `full` one agent with all facts; `alone` four votes, no contact; `free` free-form chat; `structured` two rounds of facts plus a challenge; `star` reports to a leader; `board` raw facts first. Haiku stopped at task 45, which the model refused, under a rule set before the run |
| `sessions.jsonl` | Rounds 3–4: one line per agent session with start, duration, tokens, tool calls and estimated cost. `start_s` counts from the arm's first session and includes the 41-minute pause described in the report's limitations |
| `usage-summary.json` | The same, summed per arm, with the rate card |
| `ctags/scores.json` | Task B: official ProgramBench pass counts per module for every scored snapshot. `at_s` is running time in seconds, pause excluded. `n_sub1B_diag1line` is the one-line diagnostic patch, not an official score |
| `regression/scores.json` | Task A: known bugs locked by a passing test, and unseen bugs caught |

Costs are estimates at one uniform rate card, not invoices. `off_whitelist_tool_calls` counts any tool call that did not go through `ct-exec.sh`.
