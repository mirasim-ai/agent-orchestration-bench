// 每次工具调用后，把别人新贴的内容送到这个智能体眼前（中途就能改方向）
import fs from 'node:fs';
const F = process.env.BOARD_FILE,
  ME = process.env.BOARD_ME,
  C = F + '.' + ME + '.cur';
let n = 0;
try {
  n = Number(fs.readFileSync(C, 'utf8'));
} catch {}
let L = [];
try {
  L = fs
    .readFileSync(F, 'utf8')
    .trim()
    .split('\n')
    .filter(Boolean)
    .map((l, i) => ({ id: i + 1, ...JSON.parse(l) }));
} catch {}
fs.writeFileSync(C, String(L.length));
const N = L.slice(n).filter((p) => p.by !== ME);
if (N.length)
  process.stdout.write(
    JSON.stringify({
      hookSpecificOutput: {
        hookEventName: 'PostToolUse',
        additionalContext:
          '【发现板有新内容】\n' +
          N.map((p) => `#${p.id} [${p.kind}] ${p.by}：${p.text}（证据：${p.evidence}）`).join('\n') +
          '\n如果它影响你的方向，就据此调整；有相反证据就用 refute 贴出来。',
      },
    }),
  );
