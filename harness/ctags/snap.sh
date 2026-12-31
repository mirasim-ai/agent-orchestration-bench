#!/bin/bash
# snap.sh <A|B> <arm> <second>: archive origin/main and the task board as they are now
R=~/exp/run/$2; F=$R/snaps/$(printf %06d $3)
git --git-dir=$R/shared/repo.git archive --format=tar.gz -o $F.tar.gz main; cp $R/shared/tasks.json $F.tasks.json
