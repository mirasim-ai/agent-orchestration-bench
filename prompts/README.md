# Prompts

The prompts are in Chinese, exactly as the agents received them, except that paths, session ids and timestamps are placeholders.

| File | Used by |
|---|---|
| `round3.json` | Round 3, all arms. A session gets task `A` or `B` + `common` + one role: `solo`, `lead` or `worker` |
| `s2.json` | S2: one agent, skeleton first, sessions of at most 20 minutes |
| `s1v1.md` | S1-v1: the master prompt and its subagent type |
| `s1v2.md` | S1-v2: the master prompt, its two subagent types, and the four red-team QA dispatches the master wrote |

`{CT_EXEC}` is the path of `harness/ctags/ct-exec.sh`, `{HOST_HOME}` the home directory of the machine that runs the agents, `{BOX_END}` the session's soft deadline in epoch milliseconds.

Prompts of Rounds 1–2 are inside the scripts: `harness/code-diagnosis/run.mjs` and `harness/hiddenbench/run.mjs`.
