#!/bin/bash
# The only tool a benchmark agent may use: every command runs inside its own offline container.
#   BOX_END=<epoch_ms> ct-exec.sh <container> sh [timeout_s]   (bash cmd on stdin)
#   BOX_END=<epoch_ms> ct-exec.sh <container> write <path>      (file content on stdin)
#   BOX_END=<epoch_ms> ct-exec.sh <container> edit <path>       (JSON {"old":...,"new":...} on stdin)
set -euo pipefail
C="$1"
OP="$2"
S="$(cd "$(dirname "$0")" && pwd)/host.sh"   # runs a command line on the Docker host

if [[ ! "$C" =~ ^[a-zA-Z0-9_-]+$ ]]; then
  echo "Invalid container name: $C" >&2
  exit 2
fi

time_note() {
  if [ -n "${BOX_END:-}" ]; then
    python3 -c '
import os, time
m = round((int(os.environ["BOX_END"]) - time.time()*1000) / 60000)
if m <= 3:
    print(f"\n[紧急：本段会话只剩约 {max(0,m)} 分钟！请立即提交 git pull --rebase && git push origin HEAD:main、更新 NOTES.md，然后立刻调用 finish 结束本段会话！]")
elif m <= 10:
    print(f"\n[本段会话还剩约 {m} 分钟，记得做完当前小块就提交并 git pull --rebase && git push origin HEAD:main]")
'
  fi
}

case "$OP" in
  sh)
    T="${3:-120}"
    if [[ ! "$T" =~ ^[0-9]+$ ]] || [ "$T" -lt 1 ] || [ "$T" -gt 600 ]; then
      T=120
    fi
    set +e
    OUT=$("$S" "docker exec -i '$C' timeout -k 5 $T bash -s" 2>&1)
    RC=$?
    set -e
    python3 -c '
import sys
s = sys.stdin.read()
if len(s) > 12000:
    print(s[:7000] + f"\n…（截掉 {len(s)-12000} 字）…\n" + s[-5000:], end="")
else:
    print(s, end="")
' <<< "$OUT"
    if [ "$RC" -ne 0 ]; then
      if [ "$RC" -eq 124 ]; then
        echo -e "\n[退出码 124，超时]"
      else
        echo -e "\n[退出码 $RC]"
      fi
    fi
    time_note
    ;;
  write)
    P="$3"
    [[ "$P" == /* ]] || P="/work/$P"
    Q=$(python3 -c 'import shlex,sys; print(shlex.quote(sys.argv[1]))' "$P")
    "$S" "docker exec -i '$C' bash -c \"mkdir -p \\\"\$(dirname $Q)\\\" && cat > $Q\"" 2>&1
    echo "已写入 $P"
    time_note
    ;;
  edit)
    P="$3"
    [[ "$P" == /* ]] || P="/work/$P"
    PAYLOAD=$(python3 -c 'import json,sys; d=json.load(sys.stdin); d["p"]=sys.argv[1]; print(json.dumps(d))' "$P")
    printf '%s' "$PAYLOAD" | "$S" "docker exec -i '$C' python3 -c \"import sys,json;d=json.load(sys.stdin);s=open(d['p']).read();n=s.count(d['old']);print('已修改' if n==1 else f'old 出现了 {n} 次，没有修改');n==1 and open(d['p'],'w').write(s.replace(d['old'],d['new'],1))\"" 2>&1
    time_note
    ;;
  *)
    echo "Usage: ct-exec.sh <container> sh [timeout_s] | write <path> | edit <path>" >&2
    exit 2
    ;;
esac
