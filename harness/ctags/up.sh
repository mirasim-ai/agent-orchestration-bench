#!/bin/bash
# up.sh <B|A> <arm name> <agents>: create the shared bare repo, the task board and one offline container per agent.
# Existing containers are started, not rebuilt. Expects this harness at ~/exp on the Docker host (see README).
set -u
T=$1; NAME=$2; N=$3; R=~/exp/run/$NAME; mkdir -p "$R/shared" "$R/snaps"
if [ ! -d "$R/shared/repo.git" ]; then
  git init -q --bare -b main "$R/shared/repo.git"
  W=$(mktemp -d); git clone -q "$R/shared/repo.git" "$W" 2>/dev/null
  cp -r ~/exp/skel-$T/. "$W/"
  (cd "$W"; git add -A; git -c user.name=lab -c user.email=lab@lab commit -qm start; git push -q origin HEAD:main)
  rm -rf "$W"; echo '[]' > "$R/shared/tasks.json"
fi
chmod -R a+rwX "$R/shared"
for i in $(seq "$N"); do
  C=$NAME-$i
  docker inspect "$C" >/dev/null 2>&1 && { docker start "$C" >/dev/null; continue; }
  if [ "$T" = A ]; then
    # Task A: before/after source trees and bug notes of your own repository, mounted read-only
    M="-v $HOME/reg/${TREES:-trees}:/trees:ro -v $HOME/reg/bugs:/bugs:ro -v $HOME/reg/node_modules:/deps/node_modules:ro -v $HOME/exp/regression:/tools:ro"
    I=${IMAGE_A:?image with node, git, python3}
  else
    M=; I=${IMAGE_B:-programbench/universal-ctags_1776_ctags.243595e:task_cleanroom_v6}
  fi
  docker run -d --name "$C" --network none --cpus 6 --memory 12g --pids-limit 3000 --init $M \
    -v "$R/shared:/shared" -v ~/exp/lab:/opt/lab:ro -e ME=成员$i --entrypoint sleep "$I" infinity >/dev/null
  docker exec -u 0 "$C" bash -c 'ln -sf /opt/lab/task /usr/local/bin/task; [ -f /tools/score ] && ln -sf /tools/score /usr/local/bin/score; [ -f /tools/regcheck.sh ] && ln -sf /tools/regcheck.sh /usr/local/bin/regcheck; mkdir -p /work; chmod 777 /work; git config --system safe.directory "*"; git config --system user.name "$ME"; git config --system user.email lab@lab; git config --system pull.rebase true; git config --system core.quotepath false'
  docker exec "$C" bash -c 'git clone -q /shared/repo.git /work; [ -d /deps ] && ln -sfn /deps/node_modules /work/node_modules; chmod -R a+rwX /shared 2>/dev/null; true'
done
docker ps --filter "name=^$NAME-" --format '{{.Names}}' | wc -l
