// 盲评：每题 4 份单人 + 3 份小组结论打乱后一起评，评委不知道来源。node judge.mjs <被测型号> <评委型号>
import fs from 'node:fs';
import { ask, pool, spend } from '../llm.mjs';
const [, , M, J = 'claude-sonnet-5-6'] = process.argv,
  Q = JSON.parse(fs.readFileSync('questions.json')),
  F = `runs/${M}/judge-${J}.json`,
  G = fs.existsSync(F) ? JSON.parse(fs.readFileSync(F)) : {};
await pool(Q, 4, async (q) => {
  const f = `runs/${M}/${q.id}/r.json`;
  if (G[q.id] || !fs.existsSync(f)) return;
  const r = JSON.parse(fs.readFileSync(f));
  if (!r.live) return;
  const it = [
    ...r.solo.map((p, i) => ['solo' + i, p.text]),
    ['ind', r.ind.final.text],
    ['share', r.share.final.text],
    ['live', r.live.final.text],
  ];
  for (let i = it.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [it[i], it[j]] = [it[j], it[i]];
  }
  const p = `给故障排查结论打分，只看是否查中真实根因，不看文笔和自信程度。\n\n故障现象：${q.symptom}\n\n真实根因：${q.truth}\n\n2 = 说中了真实机制；1 = 方向或位置对，但关键机制没说中，或只作为几个并列可能之一；0 = 没查中。\n\n${it.map((x, i) => `=== 结论 ${i + 1} ===\n${x[1].slice(-1100)}`).join('\n\n')}\n\n每份结论一行，只输出：编号|分数|不超过 20 字的理由`;
  try {
    const a = [
      ...(await ask(J, '你是严格、一致的评分员。', p, 'medium')).matchAll(
        /^\D*(\d+)\s*\|\s*([012])\s*\|(.*)$/gm,
      ),
    ];
    if (a.length !== it.length) return console.log(q.id, '格式不对', a.length);
    G[q.id] = Object.fromEntries(a.map((x) => [it[x[1] - 1][0], [+x[2], x[3].trim()]]));
    fs.writeFileSync(F, JSON.stringify(G));
  } catch (e) {
    console.log(q.id, e.message);
  }
});
console.log(Object.keys(G).length, '题已评', JSON.stringify(spend));
