# Agent Orchestration Bench

English · [简体中文](README.zh-CN.md)

Does putting an external orchestration layer (shared task board, resident agents, free-form chat, manager summaries) on top of coding agents help? We ran four rounds of controlled experiments and ablations to find out. This repository holds the report, the data behind its tables, the prompts and the scripts.

**Read the report:** [English](report/report.en.md) · [中文](report/report.zh-CN.md)

## What we found

ProgramBench cleanroom rewrite of Universal Ctags, 2,258 official hidden tests, about one hour of wall clock, same model (Gemini Neon XHigh) and same host for every arm:

| Arm | Passed | Est. cost |
|---|---:|---:|
| 1 agent, one long session | 39.5% | $13.3 |
| 1 agent, skeleton first, fresh context every 20 minutes at most (S2) | 45.6% | $11.8 |
| 4 resident agents on a task board | 52.6% | $77.5 |
| **1 master + 21 short-lived native subagents + red-team QA (S1-v2)** | **56.8%** | **$56.2** |
| 8 resident agents on a task board | 59.5% | $123.3 |

- **Large build.** Of the 8-agent board's 20-point lead over one agent, short contexts account for about 30%, and parallel subagents plus a closing QA pass for about 56%, with no external board. S1-v2 did not reach the last 2.7 points, at 54% less cost. With one run per arm, we measured no clear net gain from the external board.
- **Small debugging tasks.** On 44 real bugs, four cooperating agents cost 4.4–7.7 times as much as one, for 2–5 more points of accuracy.
- **Handoffs.** On HiddenBench, written summaries lost 53–61% of the facts only one agent held. Pasting raw facts first raised accuracy from 85–86% to 97% (Claude Sonnet) and from 52–57% to 84% (Claude Haiku).

Read the [limitations](report/report.en.md#6-limitations--reproducibility) before quoting these numbers. The main ones: large-build arms are single runs, S1-v2's prompt was written after we saw why S1-v1 failed, and the 8-agent arm had 8 containers while the single-agent arms had one.

## What is here

| Path | Contents |
|---|---|
| [`report/`](report) | The report in English and Chinese, with figures |
| [`results/`](results) | Data behind the tables, and `summarize.py` to recompute them |
| [`prompts/`](prompts) | Prompts of the large builds (Rounds 3–4), as used, in Chinese |
| [`harness/`](harness) | Scripts for every round, with instructions to rerun them |

Recompute the tables (Python 3, no dependencies):

```sh
python3 results/summarize.py
```

## What is not here

The 44 debugging questions and the 200 regression-test bugs (Task A) come from our private codebase. Their descriptions, source code and fixes are not published; you get the scripts, which work on your own repository, and anonymized scores. The ctags code the agents wrote is not included either, so that it does not end up as a ready-made answer to a public benchmark.

Paths, host names and session ids were replaced with placeholders such as `{CT_EXEC}`. The wording of the prompts is otherwise unchanged.

## License

Code is under the [MIT License](LICENSE). The report, prompts and results are under CC BY 4.0, see [LICENSE-DATA.md](LICENSE-DATA.md), which also lists third-party material.

By [Mira](https://mira.pro) Engineering Research.
