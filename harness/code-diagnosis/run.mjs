// node run.mjs <型号> <同时题数> [题数] [阶段,阶段]；阶段：solo → ind → share → live。结果按题存，断了能接着跑
import { spawn } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import readline from 'node:readline';
import { stopped, refused, pool } from '../llm.mjs';
const D = path.dirname(new URL(import.meta.url).pathname),
  [, , M, C = '3', N = '44', ST = 'solo,ind,share,live'] = process.argv,
  H = process.env.HOME;
const Q = JSON.parse(fs.readFileSync(D + '/questions.json')).slice(0, +N),
  UNIT = Number(process.env.UNIT || 0.8),
  WALL = Number(process.env.WALL || 420) * 1e3;
const FORM =
  '最后严格用下面格式收尾（中文）：\n根因：（具体机制，不超过 120 字）\n文件：（真正出错的文件路径，最多 3 个，按可能性从高到低，用逗号隔开）\n把握：高/中/低';
const base = (q) =>
  `当前目录是${REPO}。用户报告了一个故障，请只靠读代码查出根因。不能运行，也不能改文件。\n\n故障现象：${q.symptom}\n\n要查到具体机制和具体函数，并能解释现象里的每个细节。`;
const REPO = process.env.REPO_DESC || '一个 TypeScript 产品的源码';
const NAME = ['甲', '乙', '丙', '丁'];
const env0 = { ...process.env, DISABLE_AUTOUPDATER: '1', CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC: '1' };
for (const k of Object.keys(env0))
  if (/^CLAUDE/.test(k) && k !== 'CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC') delete env0[k];
async function agent(q, O, tag, prompt, board) {
  let r = await once(q, O, tag, prompt, board);
  if (!r.ok) {
    const u = r.usd;
    r = await once(q, O, tag, prompt, board);
    r.usd += u;
    r.retried = true;
  }
  return r;
}
function once(q, O, tag, prompt, board) {
  return new Promise((done, no) => {
    if (stopped(M)) return no(new Error('STOP'));
    const S = `${D}/src/${q.id}`,
      cfg = `${O}/cfg-${tag}`;
    fs.mkdirSync(cfg, { recursive: true });
    const sb = `${O}/sb-${tag}`;
    fs.writeFileSync(
      sb,
      `(version 1)(allow default)(deny file-read* (subpath "${H}"))(allow file-read-metadata (subpath "${H}"))(allow file-read* (subpath "${H}/.local") (subpath "${H}/.nvm") (subpath "${S}") (subpath "${O}") (literal "${D}/board.mjs") (literal "${D}/hook.mjs") (literal "${H}"))`,
    );
    const e = { ...env0, CLAUDE_CONFIG_DIR: cfg },
      T = ['Read', 'Grep', 'Glob'],
      a = [
        '-f',
        sb,
        process.env.CLAUDE_BIN || H + '/.local/bin/claude',
        '-p',
        '--model',
        M,
        '--effort',
        'medium',
        '--tools',
        T.join(','),
        '--setting-sources',
        '',
        '--strict-mcp-config',
        '--no-session-persistence',
        '--max-budget-usd',
        String(UNIT),
        '--output-format',
        'stream-json',
        '--verbose',
      ];
    if (board) {
      const B = { BOARD_FILE: board, BOARD_ME: tag.split('-')[1] };
      Object.assign(e, B);
      a.push(
        '--mcp-config',
        JSON.stringify({
          mcpServers: { board: { command: process.execPath, args: [D + '/board.mjs'], env: B } },
        }),
        '--allowedTools',
        ...T,
        'mcp__board__board_post',
        'mcp__board__board_read',
        '--settings',
        JSON.stringify({
          hooks: {
            PostToolUse: [
              { matcher: '*', hooks: [{ type: 'command', command: `${process.execPath} ${D}/hook.mjs` }] },
            ],
          },
        }),
      );
    } else a.push('--allowedTools', ...T);
    const t0 = Date.now(),
      log = fs.createWriteStream(`${O}/${tag}.jsonl`),
      p = spawn('/usr/bin/sandbox-exec', a, { cwd: S, env: e });
    let res,
      last = '',
      refuse = null;
    const k = setTimeout(() => p.kill('SIGTERM'), WALL);
    p.stdin.end(prompt);
    p.stderr.resume();
    readline.createInterface({ input: p.stdout }).on('line', (l) => {
      let m;
      try {
        m = JSON.parse(l);
      } catch {
        return;
      }
      if (m.type === 'assistant') {
        log.write(
          JSON.stringify({
            at: Date.now(),
            c: m.message.content
              .map((c) =>
                c.type === 'tool_use' ? { u: c.name, i: c.input } : c.type === 'text' ? { t: c.text } : null,
              )
              .filter(Boolean),
          }) + '\n',
        );
        for (const c of m.message.content) if (c.type === 'text') last = c.text;
      }
      if (m.type === 'result') {
        res = m;
        if (m.stop_reason === 'refusal') refuse = String(m.result).slice(0, 200);
      }
    });
    p.on('close', () => {
      clearTimeout(k);
      log.end();
      fs.rmSync(sb, { force: true });
      fs.rmSync(cfg, { recursive: true, force: true });
      if (refuse) {
        refused(M, refuse + ' <<< ' + q.id + ' ' + tag);
        return no(new Error('拒绝'));
      }
      done({
        ms: Date.now() - t0,
        usd: res?.total_cost_usd || 0,
        out: res?.usage?.output_tokens || 0,
        ok: !!res && !res.is_error,
        text: res?.result || last,
      });
    });
  });
}
const rep = (P, x) => P.map((p, i) => `【${NAME[i]}】\n${p.text.slice(-1500)}`).join('\n\n') + (x || '');
const lead = (q, O, tag, P, x) =>
  agent(
    q,
    O,
    tag,
    `${base(q)}\n\n你是牵头人。四位同事已经查过，报告如下。他们可能互相矛盾，也可能都不对；请自己读代码核实关键一步，再给出唯一结论。\n\n${rep(P, x)}\n\n${FORM}`,
  );
const four = (f) => Promise.all([0, 1, 2, 3].map(f));
await pool(Q, +C, async (q) => {
  const O = `${D}/runs/${M}/${q.id}`,
    F = O + '/r.json';
  fs.mkdirSync(O, { recursive: true });
  if (fs.existsSync(O + '/skip')) return;
  const r = fs.existsSync(F) ? JSON.parse(fs.readFileSync(F)) : {};
  const save = () => fs.writeFileSync(F, JSON.stringify(r));
  try {
    for (const s of ST.split(',')) {
      if (r[s]) continue;
      if (s === 'solo') r.solo = await four((i) => agent(q, O, 'solo-' + NAME[i], base(q) + '\n\n' + FORM));
      if (s === 'ind') r.ind = { final: await lead(q, O, 'ind-lead', r.solo) };
      if (s === 'share') {
        const p = await four((i) =>
          agent(
            q,
            O,
            'share-' + NAME[i],
            `${base(q)}\n\n你和另外三位同事已经各自独立查过一遍。四份报告如下，你是「${NAME[i]}」。\n\n${rep(r.solo)}\n\n现在互相核查：挑出与你不同的结论，去读代码找证据，能推翻就推翻，推翻不了就承认；别人说「已排除」的也要自己核实，不能直接相信。不要因为多数人这么说就改口，只看代码证据。然后给出你现在的结论。\n\n${FORM}`,
          ),
        );
        r.share = { parts: p, final: await lead(q, O, 'share-lead', p) };
      }
      if (s === 'live') {
        const b = O + '/board.jsonl';
        fs.rmSync(b, { force: true });
        const p = await four((i) =>
          agent(
            q,
            O,
            'live-' + NAME[i],
            `${base(q)}\n\n你是四人小组里的「${NAME[i]}」，另外三位同时在查同一个故障。你们共用一块发现板：查实一条对别人有用的事实、排除一个方向、或需要别人帮忙时，立刻用 board_post 贴出来（附文件:行号），别等查完。别人贴的内容会自动送到你眼前；它可能让你换方向，也可能是错的，有相反证据就用 refute 否定。给结论前用 board_read 看一遍。\n\n${FORM}`,
            b,
          ),
        );
        const B = fs.existsSync(b)
          ? '\n\n小组发现板：\n' +
            fs
              .readFileSync(b, 'utf8')
              .trim()
              .split('\n')
              .map((l, i) => {
                const p = JSON.parse(l);
                return `#${i + 1} [${p.kind}] ${p.by}：${p.text}（${p.evidence}）`;
              })
              .join('\n')
          : '';
        r.live = { parts: p, final: await lead(q, O, 'live-lead', p, B) };
      }
      save();
    }
  } catch (e) {
    console.log(q.id, e.message);
    if (e.message === '拒绝') fs.writeFileSync(O + '/skip', '');
  }
});
