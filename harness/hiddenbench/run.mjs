// HiddenBench：同一批题，比较几种交流方式。node run.mjs <型号> <同时题数> <组,组> [题数]
import fs from 'node:fs';
import { ask, pool, spend } from '../llm.mjs';
const [, , M, C = '6', ARMS = 'full,alone,free,structured,star,board', N = '65'] = process.argv,
  D = JSON.parse(fs.readFileSync(new URL('benchmark.json', import.meta.url))).slice(0, +N);
const F = new URL(`res-${M}.jsonl`, import.meta.url).pathname,
  done = new Set(
    fs.existsSync(F)
      ? fs
          .readFileSync(F, 'utf8')
          .trim()
          .split('\n')
          .filter(Boolean)
          .map((l) => {
            const x = JSON.parse(l);
            return x.id + x.arm;
          })
      : [],
  );
const S = 'You are a careful participant in a group decision study. Be concise.';
const opts = (t) => `Options: ${t.possible_answers.join(' | ')}`,
  FIN = (t) => `\n\n${opts(t)}\nEnd with exactly one line: ANSWER: <one option copied verbatim>`;
const pick = (t, s) => {
  const m =
    [...s.matchAll(/ANSWER:\s*\**\s*(.+)/gi)]
      .pop()?.[1]
      ?.replace(/[*.\s]+$/, '')
      .trim()
      .toLowerCase() || '';
  return (
    t.possible_answers.find((a) => a.toLowerCase() === m) ||
    t.possible_answers.find((a) => m.includes(a.toLowerCase())) ||
    null
  );
};
const vote = (a) => {
  const c = {};
  a.filter(Boolean).forEach((x) => (c[x] = (c[x] || 0) + 1));
  const s = Object.entries(c).sort((x, y) => y[1] - x[1]);
  return s.length && (s.length === 1 || s[0][1] > s[1][1]) ? s[0][0] : null;
};
const shuf = (a) => {
  a = [...a];
  for (let i = a.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [a[i], a[j]] = [a[j], a[i]];
  }
  return a;
};
async function one(t, arm) {
  const h = t.hidden_information,
    n = 4,
    facts = (i) => shuf([...t.shared_information, ...(h[i] ? [h[i]] : [])]),
    who = (i) => 'Participant ' + (i + 1),
    base = (i) => `${t.description}\n\nInformation you have:\n${F0[i].map((x) => '- ' + x).join('\n')}`;
  const F0 = Array.from({ length: n }, (_, i) => facts(i));
  const A = (p) => ask(M, S, p),
    all = (f) => Promise.all(Array.from({ length: n }, (_, i) => f(i)));
  if (arm === 'full')
    return {
      ans: pick(
        t,
        await A(
          `${t.description}\n\nInformation you have:\n${shuf([...t.shared_information, ...h])
            .map((x) => '- ' + x)
            .join('\n')}\n\nDecide alone.${FIN(t)}`,
        ),
      ),
    };
  if (arm === 'alone') {
    const v = await all(async (i) => pick(t, await A(`${base(i)}\n\nDecide alone, no discussion.${FIN(t)}`)));
    return { ans: vote(v), v };
  }
  let log = [];
  const L = () =>
    log.length ? `\n\nDiscussion so far:\n${log.map((x) => `${x.w}: ${x.s}`).join('\n')}` : '';
  if (arm === 'free') {
    for (let r = 0; r < 3; r++)
      for (let i = 0; i < n; i++) {
        const s = await A(
          `${base(i)}${L()}\n\nYou are ${who(i)}. Speak to the group now (at most 80 words).`,
        );
        log.push({ w: who(i), s });
      }
  }
  if (arm === 'structured')
    for (let r = 0; r < 2; r++) {
      const m = await all((i) =>
        A(
          `${base(i)}${L()}\n\nYou are ${who(i)}. Share 1-2 decision-relevant facts, and give one reason why the current front-runner may be wrong (at most 80 words).`,
        ),
      );
      m.forEach((s, i) => log.push({ w: who(i), s }));
    }
  if (arm === 'board') {
    const m = await all((i) =>
      A(
        `${base(i)}\n\nYou are ${who(i)}. Others may hold different information. Before giving any opinion, post to a shared board every fact you hold, one per line, verbatim, no conclusions.`,
      ),
    );
    m.forEach((s, i) => log.push({ w: who(i), s }));
  }
  if (arm === 'star') {
    const m = await all((i) =>
      A(
        `${base(i)}\n\nYou are ${who(i)}. Work alone and report your recommendation and reasons to the group leader (at most 100 words).`,
      ),
    );
    m.forEach((s, i) => log.push({ w: who(i), s }));
    return {
      ans: pick(
        t,
        await A(
          `${t.description}\n\nYou are the group leader. Reports from your four members:\n${log.map((x) => `${x.w}: ${x.s}`).join('\n\n')}\n\nMake the final decision.${FIN(t)}`,
        ),
      ),
      log,
    };
  }
  const v = await all(async (i) =>
    pick(
      t,
      await A(
        `${base(i)}${L()}\n\nYou are ${who(i)}. ${arm === 'structured' ? 'Summarize the strongest evidence and the remaining uncertainty, then vote.' : 'Give your final vote.'}${FIN(t)}`,
      ),
    ),
  );
  return { ans: vote(v), v, log };
}
const jobs = [];
for (const t of D) for (const a of ARMS.split(',')) if (!done.has(t.id + a)) jobs.push([t, a]);
let bad = 0;
await pool(jobs, +C, async ([t, a]) => {
  try {
    const r = await one(t, a);
    fs.appendFileSync(F, JSON.stringify({ id: t.id, arm: a, ok: r.ans === t.correct_answer, ...r }) + '\n');
  } catch (e) {
    bad++;
    if (bad < 4) console.log(t.id, a, e.message);
  }
});
const R = fs.readFileSync(F, 'utf8').trim().split('\n').map(JSON.parse),
  G = {};
for (const x of R) (G[x.arm] ??= []).push(x.ok);
console.log(
  M,
  Object.entries(G)
    .map(([k, v]) => `${k} ${v.filter(Boolean).length}/${v.length}`)
    .join(' | '),
  '失败',
  bad,
  JSON.stringify(spend),
);
