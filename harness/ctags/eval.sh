#!/bin/bash
# eval.sh <arm> <snapshot second|last>: score one snapshot with the official ProgramBench evaluator (checkout in ~/pb)
export PATH=$HOME/.local/bin:$PATH
R=~/exp/run/$1; T=universal-ctags__ctags.243595e; s=$2
[ "$s" = last ] && s=$(ls $R/snaps/*.tar.gz | tail -1 | xargs basename | cut -d. -f1)
s=$(printf %06d $((10#$s))); E=~/exp/eval/$1-$s; mkdir -p $E/$T
[ -f $E/score ] && { cat $E/score; exit; }
cp $R/snaps/$s.tar.gz $E/$T/submission.tar.gz
cd ~/pb && uv run programbench eval $E -w 1 -b 2 --docker-cpus 6 --force > $E/log 2>&1
python3 - $E $T $1 $s <<'P' | tee $E/score
import json, sys, glob
E, T, n, s = sys.argv[1:]
d = json.load(open(f'{E}/{T}/{T}.eval.json'))
t = json.load(open(glob.glob('src/programbench/data/tasks/*ctags*/tests.json')[0]))['branches']
ok = {(x['branch'], x['name']) for x in d['test_results'] if x['status'] == 'passed'}
ign = lambda b: {(i if isinstance(i, str) else i.get('name')) for i in t[b].get('ignored_tests', [])}
A = [(b, x) for b in t if not t[b]['ignored'] for x in t[b]['tests'] if x not in ign(b)]
k = sum(a in ok for a in A)
print(n, int(s), k, len(A), '%.1f' % (100 * k / len(A)), d['error_code'])
P
