# Why External Multi-Agent Orchestration Is Often a Negative Optimization: A Four-Round Empirical & Ablation Study

> **Mira Engineering Research** · December 30, 2026 · 4 progressive rounds · 2,500+ evaluation tasks (including 2,258 official hidden tests) · 1.75B tokens in Rounds 3–4 · ~$745 reference cost across all four rounds · offline Docker containers, 0 violations in the tool-call audit
>
> Data, prompts and scripts are in [this repository](../README.md); `python3 results/summarize.py` recomputes the tables.

---

## Executive Summary

Over the past six months, external multi-agent orchestration has become a dominant assumption in AI software engineering systems: external shared task boards, explicit dependency graphs (DAGs), resident multi-agent fleets, free-form inter-agent discussion, peer cross-review, and hierarchical summary handoffs.

To measure the actual net gain and cost boundary of external multi-agent orchestration on real engineering workloads, we designed and ran four progressive controlled and ablation experiments across **44 real production bugs from our own repository**, **HiddenBench distributed-information reasoning (65 / 44 tasks)**, **170 known + 30 unseen dark regression-test tasks**, and **ProgramBench's cleanroom Universal Ctags rewrite (2,258 official hidden tests)**.

The results do not support the intuition that resident multi-agent fleets clearly outperform a single-master architecture. They surfaced four reproducible engineering findings:

1. **On routine multi-minute debugging tasks, multi-agent orchestration is a strict negative optimization.** Across 44 real production bugs (Claude Sonnet), adding 4-agent collaboration increased per-task cost by **4.4×–7.7×** (`$0.23 → $1.01–$1.78`) for only **+2–5 pp** accuracy, and in one case peer review talked the group out of a diagnosis two agents already had right.
2. **When information is genuinely distributed, manager summaries drop more than half of all unique facts, and free-form chat drops some too.** Replicating HiddenBench (arXiv:2505.11556), we found that written summaries dropped **53%** (Sonnet) to **61%** (Haiku) of single-agent-only facts, and free-form chat dropped **27%** to **61%**. Replacing chat and summaries with raw-fact pasting before synthesis jumped accuracy from `85%–86%` to **`97%`** on Claude Sonnet and from `52%–57%` to **`84%`** on Claude Haiku.
3. **On large-scale software builds, ablations took the "+20 pp resident-fleet advantage" apart.** In a 1-hour wall-clock cleanroom rewrite of Universal Ctags (2,258 hidden tests), a naive solo baseline scored `39.5%` while a resident 8-agent task-board fleet hit `59.5%` (`$123`). Our ablations split that 20-point gap into three parts:
   - **~30% (+6.1 pp: `39.5% → 45.6%`) came from a skeleton-first SOP + fresh-context slices of at most 20 minutes (S2)** — one serial agent in a single container spent just **`$11.82`** over 58 minutes, nearly matching the naive solo agent's 2.57-hour / `$44` run (`47.0%`) while cutting agent time by **63%** and cost by **73%**.
   - **~56% (+11.2 pp: `45.6% → 56.8%`) came from multi-way parallelism + a closing Red-Team QA pass**, with no external resident task board (each parallel path in our setup used its own container to match the 8-agent fleet; the container's standalone effect was not separately measured).
   - **The remaining ~14% (2.7 pp) S1-v2 did not reach.** With one run per arm we cannot tell whether that is the task board or run-to-run variance. What we can say is that **we measured no clear net gain from external orchestration**.
   - **Resident fleets impose a severe "cache snowball tax."** Seven of the eight 50-minute worker sessions reached `45.4M–63.9M` cache-read tokens (`$15.6 / agent-hour`). By contrast, **1 high-reasoning Harness Master + streaming ephemeral native subagents + independent Red-Team QA (`S1-v2`)** achieved an unpatched blind score of **`56.8%` (`1,282 / 2,258`)** at **`$56.20`** — **`54%`** less than the resident 8-agent fleet.
4. **Architectural conclusion:** Foundation-model harnesses (Claude Code, Codex, Gemini) are rapidly internalizing master planning and ephemeral subagent dispatch. Layering a resident external multi-agent orchestration architecture on top amplifies cost and error on small tasks while imposing a steep cache-snowball tax on large builds. Instead of heavy external orchestration, four underlying engineering mechanisms account for the measured gains: **short context lifecycles (skeleton-first + 20-minute slicing, or 9–19-minute disposable workers), raw-fact handoff protocols (≤15-line factual deltas + direct git pushes), a decoupled Red-Team QA verification pass at convergence, and tiered execution isolation (separate code directories locally, single-task containers for heavy workloads, splitting containers only on port, database, or dependency conflicts).**

---

## 1. Experimental Protocol & Isolation Audit

To make every number auditable and reproducible:

- **Controlled hardware, model, and pricing:** All large-scale arms ran on the exact same model (**Gemini Neon XHigh**), the exact same 16-vCPU / 61 GiB EC2 host, and identical offline Docker containers (**6 vCPU, 12 GiB RAM, `--network none`**). Estimated reference costs use one uniform rate card (`$2 / $12 / $0.20` per 1M input / output / cache-read tokens).
- **Strict cleanroom rules & full tool-call audits:** Task B provides zero source code — only an executable reference binary `/workspace/executable` that agents may invoke for black-box differential testing, never inspect or disassemble. Post-run automated audits over every tool call across **Round 3** (64 sessions, 6,911 tool calls) and **Round 4 / S1-v2** (44 sessions, 2,352 tool calls) verified **0 host file reads, 0 network calls, and 0 cleanroom violations**.
- **Full transparency on failure modes:** We report both our S1-v1 unpatched blind failure (`25.7%` raw due to a single missing CLI flag check vs. `60.0%` post-hoc diagnostic) and the `0 / 30` dark-test boundary on Task A.

---

## 2. Rounds 1–2: Small-Task Debugging & Distributed Handoffs

### 2.1 44 Real Production Bugs in Our Codebase (Claude Sonnet)

We sampled **44 recently merged production bug fixes** from our own repository, rolled the workspace back to each pre-fix commit, hid git history and ground-truth patches, and had Claude Sonnet grade the shuffled, unlabeled conclusions against the real root cause across four protocols:

| Protocol | Root-Cause Accuracy | Cost / Bug | Cost Multiplier | Key Failure Mode |
|---|---:|---:|---:|---|
| **1 Solo Agent** | **84%** | **$0.23** | **1.0×** | Strongest cost-accuracy frontier |
| 4 Independent + Merge | 89% | $1.05 | 4.6× | Nearly 5× spend for +2 bugs |
| 4 Shared Live Discovery Board | 86% | $1.01 | 4.4× | Early false lead hijacks all 4 agents |
| 4 Solo + Peer Cross-Review | 86% | $1.78 | 7.7× | Most expensive; flipped correct answers wrong |

Two concrete failures stood out:
- **Groupthink reversal:** On a host memory-leak bug, 2 of 4 agents independently found the true root cause — yet during cross-review, all 4 switched to wrong answers.
- **Locked in within 9 seconds:** Round 1 was a five-bug pilot. On its unexpected-logout bug, all four agents posted the same plausible but wrong lead to the shared board between second 38 and second 46; nobody changed direction afterwards and all failed, while 3 of 4 agents in the no-communication control found the real cause.

### 2.2 Distributed Information: HiddenBench Replication (Sonnet n=65 / Haiku n=44)

When critical facts are genuinely split across four agents, does conversational orchestration help? Replicating HiddenBench (arXiv:2505.11556):

| Handoff Protocol | Claude Sonnet (n=65) | Claude Haiku (n=44) | Gap vs. Raw-Facts (Haiku) |
|---|---:|---:|---:|
| Free-form multi-agent chat | 85% | 57% | -27 pp |
| Structured discussion (share 1–2 facts and challenge the front-runner each round) | 95% | 75% | -9 pp |
| Independent reports → Manager decides | 86% | 52% | -32 pp |
| **Paste raw facts first, then decide** | **97%** | **84%** | **Optimal baseline** |
| Reference: Single agent with all facts | 97% | 98% | — |

(Haiku covers 44 tasks because the model refused task 45 and the run stopped there under a preset rule.)

A rough keyword-overlap count of facts held by one agent only shows why manager summaries underperform: **only 47% (Sonnet) and 39% (Haiku) of them made it into the written reports**, so more than half were gone before the decision-maker saw anything. Free-form chat kept 73% (Sonnet) and 39% (Haiku); pasting raw facts kept nearly 100%. Consistent with Google/MIT error-amplification findings (arXiv:2512.08296), extra communication layers hurt weaker models most sharply.

![Figure 1: 44-bug debugging accuracy vs. cost and HiddenBench handoff protocol comparison](assets/en/fig1-small-tasks-handoff.png)

---

## 3. Round 3: Large-Scale Engineering Tasks (Why Resident Fleets Initially Looked Unbeatable)

Because small-task results cannot be extrapolated to multi-hour software projects (cf. Anthropic's *Scaling Agents* and Agensh 1.5, arXiv:2612.26966), we tested two demanding large-scale tasks across 1, 4, and 8 agents in isolated 6C/12G offline Docker containers (64 sessions, 6,911 tool calls, Gemini Neon):

- **Task A (Real Production Engineering):** Automatically write Vitest behavior regression tests for **170 real historical bugs** in our repository (must fail pre-fix and pass post-fix; static source-reading cheats blocked), plus **30 hidden unseen bugs** to test generalization.
- **Task B (Open Benchmark):** ProgramBench's **cleanroom Universal Ctags rewrite** — 170 programming languages, 5 output formats, CLI options, Optlib regex engine — blind-graded against **2,258 official hidden tests**.

### Task A Results (170 Known Bugs + 30 Unseen Dark Tests)

| Arm | Wall Clock | Agent Hours | Independent `regcheck` | Pass Rate | 30 Unseen Dark Bugs | Est. Ref. Cost |
|---|---:|---:|---:|---:|---:|---:|
| 1 Solo (`n_soloA`) | 146 min | 2.55 h | 155 / 170 | 91.2% | 0 / 30 | $48.7 |
| 4-Agent Board (`n_team4A`) | 58 min | 3.86 h | 164 / 170 | 96.5% | 0 / 30 | $76.0 |
| **8-Agent Board (`n_team8A`)** | **28 min** | **3.68 h** | **164 / 170** | **96.5%** | **0 / 30** | **$56.4** |

> **Reality check:** Even where 16–18 unseen bugs modified the exact same files as known bugs, all three arms scored **`0 / 30`** on unseen dark tests. Targeted regression suites lock down known regressions effectively, but do not replace general property-based tests for discovering unknown bugs.

### Task B Initial Results (Universal Ctags · 2,258 Official Hidden Tests)

| Arm | Wall Clock | Agent Hours | Hidden Tests Passed | Pass Rate | Codebase / Commits | Est. Ref. Cost |
|---|---:|---:|---:|---:|---|---:|
| Solo @ 52m (`n_soloB`) | 52 min | 0.86 h | 892 / 2,258 | 39.5% | 35.2M tok single seg | $13.3 |
| Solo final (`n_soloB`) | 147 min | 2.57 h | 1,061 / 2,258 | 47.0% | 28.4k LOC · 38 commits | $43.9 |
| 4-Agent Board (`n_team4B`) | 65 min | 4.34 h | 1,187 / 2,258 | 52.6% | 36.0k LOC · 54 commits | $77.5 |
| 8-Agent Board @ 20m (`n_team8B`) | 20 min | 2.67 h | 1,056 / 2,258 | 46.8% | Iso-compute checkpoint | $31.9 |
| **8-Agent Board final (`n_team8B`)** | **59 min** | **7.93 h** | **1,344 / 2,258** | **59.5%** | **48.7k LOC · 107 commits** | **$123.3** |

At face value, Round 3 suggested a clear win for a resident 8-agent task-board fleet: **+20.0 pp** ahead of solo at 1 hour (`59.5%` vs. `39.5%`) and matching the 147-minute solo run in just 20 minutes. However, that comparison left critical variables confounded.

---

## 4. Round 4 & S1-v2: Taking the Orchestration Advantage Apart

Auditing the Round 3 harness exposed a critical experimental confound:

> *"If 8 agents on an external task board can solve this, why didn't we test 1 top-reasoning master agent spawning native parallel subagents? Round 3's solo arm had no subagent tool and a one-line role prompt (“you are the only one on this project”) — confounding parallelism, fresh context, and explicit external orchestration."*

To isolate each factor cleanly, we reused the exact same EC2 host, model (`Gemini Neon XHigh`), and 2,258-test blind suite to run three targeted ablations:

- **S2 (`n_fresh1B`):** Strictly 1 serial agent in 1 container, but equipped with the same skeleton-first SOP + **fresh contexts of at most 20 minutes** — isolating the pure gain of modular discipline and short contexts.
- **S1-v1 (`n_sub1B`):** **1 XHigh Master + native parallel ephemeral subagents across 8 isolated containers**, with zero external task board and zero resident workers.
- **S1-v2 (`n_sub1B_qa`):** Identical to S1-v1, adding one principled step before freeze: **dispatching independent Red-Team QA subagents** (fresh context, distinct from the CLI author) to adversarially diff-test public CLI entrypoints, flag ordering, edge inputs, and clean-directory portable builds.

### Complete Ablation Matrix (Task B · ProgramBench 2,258 Official Hidden Tests)

| Arm | Architecture | Wall Clock | Agent-h | Passed | Pass Rate | Est. Cost | Cost / Agent-h |
|---|---|---:|---:|---:|---:|---:|---:|
| `n_soloB` @ 52m | 1 long session, no SOP | 52 min | 0.86 h | 892 / 2,258 | 39.5% | $13.3 | $15.5/h |
| `n_soloB` final | 1 agent, 3 long sessions (~50m) | 147 min | 2.57 h | 1,061 / 2,258 | 47.0% | $43.90 | $17.1/h |
| **S2 (`n_fresh1B`)** | **1 serial agent + SOP + 20m fresh ctx** | **58 min** | **0.96 h** | **1,029 / 2,258** | **45.6%** | **$11.82** | **$12.3/h** |
| `n_team4B` | 4 resident task-board agents | 65 min | 4.34 h | 1,187 / 2,258 | 52.6% | $77.50 | $17.9/h |
| `n_team8B` | 8 resident task-board agents (~50m) | 59 min | 7.93 h | 1,344 / 2,258 | 59.5% | $123.27 | $15.6/h |
| S1-v1 (`n_sub1B`) raw | 1 Master + 16 subagents (no Red-Team QA) | 52.7 min | 5.64 h | 581 / 2,258 | 25.7%* | $70.96 | $12.6/h |
| ↳ S1-v1 1-line diag | Post-hoc 1-line CLI flag fix (diagnostic only) | 52.7 min | 5.64 h | 1,355 / 2,258 | 60.0%* | $70.96 | $12.6/h |
| **S1-v2 (`n_sub1B_qa`)** | **1 Master + 21 subagents + Red-Team QA (unpatched blind)** | **54.9 min** | **5.52 h** | **1,282 / 2,258** | **56.8%** | **$56.20** | **$10.2/h** |

*\*Transparency note: S1-v1 actually outperformed the 8-agent board on the 1,505 upstream parser unit tests (`774` vs. `728`), but its single-owner `cli.py` missed skipping `--verbose/-V` during `--options=NONE` pre-scanning, tripping `RC=1` across 1,504 unit tests. Rather than citing a post-hoc patch as an official benchmark score, we added independent Red-Team QA to the master SOP and ran a completely fresh, unpatched S1-v2.*

![Figure 2: Task B ablation Pareto frontier and attribution waterfall across 2,258 hidden tests](assets/en/fig2-ctags-ablation.png)

### Per-Module Blind Test Matrix (Why Independent Red-Team QA Closes the Gap)

| Official Test Suite | Tests | `n_soloB@52m` | `S2 (n_fresh1B)` | `n_team8B` ($123.3) | `S1-v1` raw ($71.0) | **`S1-v2` unpatched ($56.2)** |
|---|---:|---:|---:|---:|---:|---:|
| **`test_harvest_units` (Core upstream parsers)** | 1,505 | 368 (24.5%) | 475 (31.6%) | 728 (48.4%) | 1 (0.1%) | **732 (48.6%) · On par** |
| **`eval.tests` (170-language coverage)** | 227 | 215 (94.7%) | 224 (98.7%) | 225 (99.1%) | 223 (98.2%) | **224 (98.7%)** |
| **`errors_edge + options_gaps` (CLI errors/edge)** | 60 | 26 (43.3%) | 27 (45.0%) | 42 (70.0%) | 25 (41.7%) | **37 (61.7%) · +20.0 pp** |
| `test_harvest_tmain` (Deep CLI behavior) | 209 | 71 (34.0%) | 77 (36.8%) | 105 (50.2%) | 94 (45.0%) | 75 (35.9%) |
| Other modules (formats / sort / Optlib / interactive) | 257 | 212 (82.5%) | 226 (87.9%) | 244 (94.9%) | 238 (92.6%) | 214 (83.3%) |
| **Total (Unpatched Official Blind)** | **2,258** | **892 (39.5%)** | **1,029 (45.6%)** | **1,344 (59.5%)** | **581 (25.7%)** | **1,282 (56.8%)** |
| **Est. Cost per 1,000 Passed Hidden Tests** | — | $15.0 | **$11.5** | $91.7 | $122.1 | **$43.8 (-52% vs. 8-agent)** |

### Three Takeaways From the Ablation

1. **Attribution of the ~20 pp gain:**
   - **~30% (+6.1 pp: `39.5% → 45.6%`) comes from fresh context + modular SOP (S2).** Running 5 sessions of at most 20 minutes (peak context `36k–207k`) in a single container cost just **`$11.82`**, nearly matching the 2.57-hour / `$44` solo run (**63% less agent time, 73% lower cost**). This aligns closely with UIUC's empirical findings (arXiv:2611.33893).
   - **~56% (+11.2 pp) comes from multi-way parallelism + Red-Team QA, without an external task board; the last ~14% (2.7 pp) S1-v2 did not reach, so we measured no clear net gain from external orchestration** (each parallel path in this experiment was assigned one container to match the 8-agent board's resources; the standalone effect of per-worker containers was not tested separately). In S1-v1 and S1-v2, the master agent never suffered context overflow (S1-v2 peak master context: **`203.7k` tokens**; S1-v1: `233.5k` / `$4.40`), maintained high streaming concurrency with zero merge conflicts by having subagents `git pull --rebase && push` and return ≤15-line raw-fact reports, and scored **`56.8%` (`1,282 / 2,258`)** unpatched at **`$56.20`** — **54% cheaper** than `n_team8B`. The 4 independent Red-Team QA subagents cost just $6.35 total (11.3% of run spend), yet caught three critical classes of defects in the final 17 minutes or so: (1) hardened 266 adversarial CLI/flag-order/error/encoding cases from 188 to 255 (lifting blind `errors_edge + options_gaps` by +20.0 pp over S1-v1 to 61.7%); (2) uncovered and rewrote 8 O(N³) catastrophic ReDoS hangs across 845 poisoned-input fuzz tests; and (3) fixed a `#define` truncation bug hitting 877 times across real `/usr/include/*.h` system headers. On the core upstream parser suite (`test_harvest_units`, 1,505 tests — two-thirds of the benchmark), unpatched S1-v2 scored 732 (48.6%), on par with the resident 8-agent board (728, 48.4%), while cutting cost per 1,000 passed hidden tests by 52% ($43.8 vs. $91.7). The 62 tests it trails by are mostly in deep CLI behavior (75 vs. 105) and the other format modules (214 vs. 244).
2. **The Cache Snowball Tax of Resident Fleets:** The 8 resident agents ran 50-minute sessions, and seven of the eight reached **`45.4M–63.9M` cache-read tokens** (the other: `21.9M`), or `$15.6 / agent-h`. Ephemeral workers live 9–19 minutes (Red-Team QA: 5–16), push and exit, at **`$10.2 / agent-h`**. S1-v2 beat the 4-agent resident board (`52.6%` / `65m` / `$77.5`) on score, time and cost, and cost **54%** less than the 8-agent board (`$56.20` vs. `$123.27`; `$43.8` vs. `$91.7` per 1,000 passed tests).
3. **Independent Red-Team QA replaces resident multi-agent chatter:** You do not need 8 long-lived workers chatting on a board just to prevent single-point CLI blind spots. A dedicated, independent Red-Team QA subagent at the end of the run provides cross-perspective verification at a fraction of the token cost.

![Figure 3: Resident 8-agent cache snowball vs. S1-v2 streaming ephemeral subagents + Red-Team QA timeline](assets/en/fig3-lifecycle-cache.png)

---

## 5. Architectural Synthesis & System Design Implications

Synthesizing all four rounds clarifies the technical boundary between resident external orchestration and a **Harness Master + Ephemeral Subagents** architecture:

![Figure 4: Architecture comparison — resident external orchestration vs. Harness Master + ephemeral subagents](assets/en/fig4-architecture-fork.png)

Across the four core technical dimensions that govern engineering quality and token economics, our evidence points to four concrete system-design principles:

1. **Scheduling & Context Lifecycle — Replace Resident Fleets with a Light Master + Ephemeral Subagents:** Foundation harnesses (Claude Code, Codex, Gemini) are rapidly optimizing internal planning and subagent dispatch. Running long-lived 50-minute resident sessions on an external board duplicates that logic while inflating per-session cache reads to `45M–64M tokens` (`$15.6 / agent-h`). Bounding workers to 9–19-minute disposable subagents that push and exit keeps the master light (`~204k` peak context, `$3.78` master spend), cutting unit cost to `$10.2 / agent-h` and total run cost by 54%.
2. **Handoff Protocol — Pass Raw Facts, Not Free-Form Chat or Summaries:** Free-form discussion induces groupthink (flipping correct diagnoses wrong in our 44-bug benchmark), while written summaries drop 53%–61% of single-node unique facts (HiddenBench). Routing code through a single git mainline (`git pull --rebase && push`) and restricting subagent reports to ≤15-line raw factual deltas preserves unique evidence while preventing master context bloat.
3. **Verification Topology — Use Decoupled Red-Team QA Instead of Continuous Cross-Chatter:** Comparing S1-v1 and S1-v2 shows that single-owner implementation paths can leave fatal public-entrypoint blind spots, yet solving that does not require 8 resident agents conversing throughout the run. A dedicated, independent Red-Team QA pass at convergence (fresh context, adversarial CLI/fuzz/header testing) cost just `$6.35` (11.3% of total spend), lifted blind CLI error/edge pass rate by +20.0 pp, and caught 8 O(N³) ReDoS hangs plus an 877-hit header truncation bug.
4. **Tiered Execution Isolation & Runtime Guardrails:** S1-v2 achieved high parallelism with zero merge conflicts via separate code copies, clean module boundaries, and frequent merges (assigning one container per path matched the 8-agent fleet's resources rather than proving per-worker containers are mandatory). A cost-effective isolation hierarchy starts with independent directories per subagent, moves heavy workloads into one container per task, and splits into separate containers only when concrete port, database, or system-dependency conflicts arise — paired with persisted state, multi-hour resume, and hard time/budget circuit breakers.

---

## 6. Limitations & Reproducibility

- **Sample size:** Task B ablation arms are `n=1` full 1-hour runs — a gap of a few points is not conclusive. S2's 73% cost reduction, the absence of 45–64M cache reads with ephemeral subagents, and Red-Team QA catching single-author CLI blind spots are all visible in the usage logs and per-module scores; whether they hold on other kinds of tasks is untested.
- **S1-v2 is not a fully independent blind run:** its code was written from scratch and scored without patches, but its prompt was written after we had seen why S1-v1 failed the official tests, and it tells Red-Team QA to focus on CLI flag order and entrypoint errors. That makes the improvement from S1-v1 to S1-v2 look better than an uninformed rerun would.
- **Round 3 was interrupted once:** the solo arms of Tasks A and B and the 8-agent arm of Task B stopped for about 41 minutes after roughly 52 minutes of running, because the workflow runner works in slices. No agent was working during the pause, and all wall-clock and agent-hour figures exclude it.
- **Task boundary:** Both large-scale tasks (regression generation, ctags rewrite) are modular with objective machine verifiers. Tightly coupled or subjective tasks see much smaller parallelism gains and should stay single-agent.
- **Container-count asymmetry & untested single-container multi-directory setup:** Solo arms (`n_soloB`, `S2`) used 1 container (6 vCPU / 12 GiB RAM), whereas multi-agent arms (`n_team8B`, `S1-v1`, `S1-v2`) used 8 containers so the subagent runs matched the 8-agent fleet's resources; this container-count difference between solo and multi-agent arms was not tested separately. In addition, we followed Anthropic's *Building a C compiler* setup with one container per worker and did not benchmark multiple independent directories inside a single container (by contrast, arXiv:2611.33893 runs all subagents in one shared container on ProgramBench), so our experiment does not establish per-subagent dedicated containers as a prerequisite for high parallelism or zero conflicts.
- **Reproducibility:** The containers, task board, snapshot and official scoring scripts for Task B, the prompts of the large-scale rounds, the full HiddenBench discussion logs, and per-session usage and audit results for Rounds 3–4 are in [this repository](../README.md), enough to rerun Task B on standard ProgramBench. The 44 bugs and Task A come from our private codebase: the questions, source and fixes are not published, only the method scripts and anonymized scores. Bring your own repository to reuse the setup.
