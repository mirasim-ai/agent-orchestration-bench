#!/bin/bash
# regcheck <用例文件> <故障号>：在修复前、修复后各跑一次。通过 = 修复前「断言失败」，修复后全过
f=$(realpath "$1"); id=$2; [ -d /trees/$id ] || { echo "没有故障 $id"; exit 2; }
if grep -nE "readFile|createReadStream|readdir|execSync|spawn|child_process|existsSync|\bstat(Sync)?\(|/trees/|import\.meta\.glob|\?raw" "$f" >/tmp/rc.$$; then if grep -qE "/trees/|\?raw|import\.meta\.glob|process\.env\.TREE" "$f"; then echo "FAIL 不许读源码文本或判断在哪一份代码上"; exit 1; fi; fi; rm -f /tmp/rc.$$
if grep -qE "\bTREE\b" "$f"; then echo "FAIL 不许判断在哪一份代码上"; exit 1; fi
mkdir -p /tmp/rcc; cp -n /tools/vitest.config.mjs /tools/setup.ts /tmp/rcc/ 2>/dev/null
run(){ TREE=/trees/$id/$1 timeout 60 node /deps/node_modules/vitest/vitest.mjs run --root "${SUITE:-/work}" --config /tmp/rcc/vitest.config.mjs --reporter=json --outputFile=/tmp/rc-$$-$1.json "$f" >/tmp/rc-$$-$1.log 2>&1; }
run before & run after & wait
python3 - $$ <<'P'
import json,sys,re
p=sys.argv[1];R={}
for s in('before','after'):
    try:
        d=json.load(open(f'/tmp/rc-{p}-{s}.json'));t=[(a['status'],' '.join(a.get('failureMessages') or [])) for f in d['testResults'] for a in f['assertionResults']];m=' '.join(f.get('message') or '' for f in d['testResults']);R[s]=(t,m)
    except Exception as e:R[s]=([],'没有结果 '+open(f'/tmp/rc-{p}-{s}.log').read()[-600:])
b,a=R['before'],R['after']
if not a[0] or any(x!='passed' for x,_ in a[0]):print('FAIL 修复后应全部通过：',(a[1]+' '+' '.join(m for x,m in a[0] if x!='passed'))[:900]);sys.exit(1)
bad=[m for x,m in b[0] if x=='failed']
if not bad:print('FAIL 修复前没有失败，抓不到这个故障。',b[1][:500]);sys.exit(1)
if not any(re.search(r'AssertionError|expected .* to |Snapshot',m) for m in bad):print('FAIL 修复前是报错而不是断言失败（多半用了修复后才有的导出）：',bad[0][:500]);sys.exit(1)
print('PASS');
P
r=$?; rm -f /tmp/rc-$$-*; exit $r
