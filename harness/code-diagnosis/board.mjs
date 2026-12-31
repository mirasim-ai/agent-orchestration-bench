// 发现板：stdio MCP 服务。只收三类带证据的内容，写进这次运行的 board.jsonl
import fs from 'node:fs';
import readline from 'node:readline';
const F = process.env.BOARD_FILE,
  ME = process.env.BOARD_ME;
const all = () => {
  try {
    return fs
      .readFileSync(F, 'utf8')
      .trim()
      .split('\n')
      .filter(Boolean)
      .map((l, i) => ({ id: i + 1, ...JSON.parse(l) }));
  } catch {
    return [];
  }
};
const tools = [
  {
    name: 'board_post',
    description:
      '把一条对别人有用的内容贴到共享发现板，其他三位会立刻看到。kind: finding=查实的发现；ruled_out=已排除的方向；need=需要别人帮忙查的具体问题；refute=用证据否定某条（写明编号）。只写事实和证据，不写猜测。',
    inputSchema: {
      type: 'object',
      properties: {
        kind: { type: 'string', enum: ['finding', 'ruled_out', 'need', 'refute'] },
        text: { type: 'string', description: '一两句话' },
        evidence: { type: 'string', description: '文件:行号 和关键代码' },
      },
      required: ['kind', 'text', 'evidence'],
    },
  },
  { name: 'board_read', description: '读整块发现板。', inputSchema: { type: 'object', properties: {} } },
];
const show = (p) => `#${p.id} [${p.kind}] ${p.by}：${p.text}（证据：${p.evidence}）`;
readline.createInterface({ input: process.stdin }).on('line', (l) => {
  let m;
  try {
    m = JSON.parse(l);
  } catch {
    return;
  }
  if (m.id === undefined) return;
  const ok = (r) => process.stdout.write(JSON.stringify({ jsonrpc: '2.0', id: m.id, result: r }) + '\n');
  if (m.method === 'initialize')
    return ok({
      protocolVersion: m.params.protocolVersion,
      capabilities: { tools: {} },
      serverInfo: { name: 'board', version: '1' },
    });
  if (m.method === 'tools/list') return ok({ tools });
  if (m.method === 'tools/call') {
    const a = m.params.arguments || {};
    if (m.params.name === 'board_post') {
      fs.appendFileSync(
        F,
        JSON.stringify({
          at: Date.now(),
          by: ME,
          kind: a.kind,
          text: String(a.text).slice(0, 600),
          evidence: String(a.evidence).slice(0, 500),
        }) + '\n',
      );
      return ok({ content: [{ type: 'text', text: '已贴出' }] });
    }
    return ok({ content: [{ type: 'text', text: all().map(show).join('\n') || '（还没有内容）' }] });
  }
  ok({});
});
