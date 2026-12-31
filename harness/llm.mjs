// 一次无工具的模型调用；任何拒绝 / 拦截都会写 STOP，之后全部停下
import { spawn } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
const R = path.dirname(new URL(import.meta.url).pathname);
export const STOP = R + '/STOP';
export const stopped = (m) => fs.existsSync(STOP + '-' + m);
const CFG = path.join(os.tmpdir(), 'bench-claude-config');
fs.mkdirSync(CFG, { recursive: true });
// 每个型号累计 2 次拒绝就全停；被拒的内容不重发
export function refused(model, why) {
  fs.appendFileSync(R + '/REFUSALS', model + ' ' + why.replace(/\s+/g, ' ') + '\n');
  const n = fs
    .readFileSync(R + '/REFUSALS', 'utf8')
    .split('\n')
    .filter((l) => l.startsWith(model + ' ')).length;
  if (n >= 2) fs.writeFileSync(STOP + '-' + model, '');
}
export const spend = { usd: 0, calls: 0, out: 0, inp: 0 };
const env = {
  ...process.env,
  CLAUDE_CONFIG_DIR: CFG,
  DISABLE_AUTOUPDATER: '1',
  CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC: '1',
};
for (const k of Object.keys(env))
  if (/^CLAUDE/.test(k) && !['CLAUDE_CONFIG_DIR', 'CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC'].includes(k))
    delete env[k];
export function ask(model, system, prompt, effort = 'low', tries = 2) {
  return new Promise((ok, no) => {
    if (stopped(model)) return no(new Error('STOP'));
    const p = spawn(
      process.env.CLAUDE_BIN || 'claude',
      [
        '-p',
        '--model',
        model,
        '--effort',
        effort,
        '--tools',
        '',
        '--setting-sources',
        '',
        '--strict-mcp-config',
        '--no-session-persistence',
        '--system-prompt',
        system,
        '--output-format',
        'json',
      ],
      { env, cwd: os.tmpdir() },
    );
    let o = '';
    const t = setTimeout(() => p.kill('SIGTERM'), 180e3);
    p.stdout.on('data', (d) => (o += d));
    p.stdin.end(prompt);
    p.on('close', async () => {
      clearTimeout(t);
      let r;
      try {
        r = JSON.parse(o);
        if (Array.isArray(r)) r = r.find((x) => x.type === 'result');
      } catch {}
      if (r) {
        spend.usd += r.total_cost_usd || 0;
        spend.calls++;
        spend.out += r.usage?.output_tokens || 0;
        spend.inp +=
          (r.usage?.input_tokens || 0) +
          (r.usage?.cache_creation_input_tokens || 0) +
          (r.usage?.cache_read_input_tokens || 0);
      }
      if (r && r.stop_reason === 'refusal') {
        refused(model, String(r.result).slice(0, 200) + ' <<< ' + prompt.slice(0, 300));
        return no(new Error('拒绝，丢弃这一题'));
      }
      if (!r || r.is_error || !r.result) {
        if (tries > 1) return ask(model, system, prompt, effort, tries - 1).then(ok, no);
        return no(new Error('失败 ' + o.slice(0, 200)));
      }
      ok(r.result);
    });
  });
}
export async function pool(items, n, fn) {
  const q = [...items];
  await Promise.all(
    Array.from({ length: n }, async () => {
      while (q.length) await fn(q.shift());
    }),
  );
}
