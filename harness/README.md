# Harness

These are the scripts we ran, cleaned of machine-specific paths and reformatted. Comments and prompts are in Chinese.

| Folder | Experiment | Can you rerun it as is? |
|---|---|---|
| `hiddenbench/` | HiddenBench, six ways to share information | Yes |
| `code-diagnosis/` | Rounds 1–2, root-causing real bugs | With questions from your own repository |
| `ctags/` | Rounds 3–4, Task B: rewriting Universal Ctags | Yes, with Antigravity CLI and a Docker host |
| `regression/` | Round 3, Task A: regression tests for fixed bugs | With bugs from your own repository |
| `audit/` | Tokens, cost and tool-call audit from session transcripts | With your own transcripts |

## HiddenBench

Needs Node 20+, Claude Code (`CLAUDE_BIN` overrides the binary) and `ANTHROPIC_API_KEY`: every call uses an empty config directory, so your normal login is not visible to it.

```sh
cd harness/hiddenbench
curl -L -o benchmark.json https://huggingface.co/datasets/YuxuanLi1225/HiddenBench/resolve/1e3c25b1fd798c6717f4df0463edd3825c8e37f9/benchmark.json
node run.mjs claude-sonnet-5-6 6                 # <model> <tasks in parallel> [arms] [number of tasks]
python3 retention.py res-claude-sonnet-5-6.jsonl  # how many single-holder facts were said
```

`run.mjs` appends to `res-<model>.jsonl` and skips what is already there. Two refusals stop a model for good (`harness/STOP-<model>`). To check our own logs, pass `../../results/hiddenbench/claude-sonnet-5-6.jsonl` to `retention.py`.

## Code diagnosis

macOS only: each agent runs under `sandbox-exec` with read access to one source tree and nothing else in your home directory except `~/.local` and `~/.nvm`, where Claude Code and Node usually live. Also needs `ANTHROPIC_API_KEY`.

1. Write `questions.json` in the shape of `questions.example.json`, from fix commits in your repository.
2. Export the source as it was before each fix to `src/<id>/`, without git history.
3. `REPO_DESC='…' node run.mjs claude-sonnet-5-6 3`, then `node judge.mjs claude-sonnet-5-6`.

`board.mjs` is the live discovery board (an MCP server); `hook.mjs` pushes new posts to the other agents after each tool call.

## Ctags rewrite

You need a Linux Docker host (ours: 16 vCPU, 61 GiB), and [ProgramBench](https://github.com/facebookresearch/ProgramBench) checked out in `~/pb` there (ours: v1.2.5, commit `895f659`). Copy the host-side files:

```sh
ssh user@host 'mkdir -p ~/exp/lab'
scp -r harness/ctags/{up.sh,snap.sh,eval.sh,skel-B} user@host:exp/
scp harness/ctags/task user@host:exp/lab/ && ssh user@host 'chmod +x ~/exp/lab/task'
```

On the machine that runs the agents:

```sh
export BENCH_ROOT=$PWD BENCH_HOST=user@host   # leave BENCH_HOST unset if Docker runs on this machine
```

- **Round 3 and S2** run as Antigravity CLI dynamic workflows with a subagent type named `lab_worker`, whose only allowed tool is `run_command` on `ct-exec.sh`. Arguments we used:
  - `wf_arm.py`: `{"task": "B", "n": 1|4|8, "total_hours": 8, "name": "n_team8B"}`
  - `wf_ablate_s2.py`: `{"name": "n_fresh1B", "extra_snap_arm": ""}`
- **S1** has no runner. Create eight containers with `~/exp/up.sh B n_sub1B_qa 8` and give the master prompt in `prompts/s1v2.md` to an agent that can start subagents.
- **Score** a snapshot on the Docker host: `~/exp/eval.sh n_team8B last`. For S1, take the snapshot first: `~/exp/snap.sh B n_sub1B_qa 3333`.

## Regression tests

`regcheck.sh` runs one test file against the source before and after a fix. It passes only if the test fails by assertion before and passes after; tests that read source text or check which tree they run on are rejected. `score` runs it over the whole suite.

Put `up.sh` and `task` on the Docker host as above, the contents of `regression/` in `~/exp/regression`, and `regression/skel-A` in `~/exp/skel-A`. Under `~/reg`, prepare `trees/bNNN/{before,after}`, `bugs/bNNN.md` and a shared `node_modules` with Vitest. Set `IMAGE_A` to an image with Node, git and Python 3.

## Audit

`audit/usage.py <brain dir> <conversation id>…` produced the numbers in `results/sessions.jsonl`.

`audit/tool_calls.py <sessions root>` audits Mira session records (`<agent>/<session>/turns.jsonl`) for tool-call waiting time. It reports gross tool time, per-session union waiting, foreground waiting excluding background `Workflow` lifetimes, per-tool long tails, and failed/rerun workflows. It prints only metadata and tool summaries, never command bodies or session text.

```sh
python3 harness/audit/tool_calls.py ~/.mirasim/sessions
python3 harness/audit/tool_calls.py ~/.mirasim/sessions --json
python3 -m unittest discover -s harness/audit -p 'test_*.py'
```
