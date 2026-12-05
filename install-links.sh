#!/bin/bash
# The tools in this repo find each other through the historic paths ~/src/rvt-sheets, ~/src/savegate, ~/src/rvt-extract, ~/src/rvt-core, ~/src/rvt-qa
# and ~/rvt-research (code). This script points those paths into this clone. Run once after cloning; existing real directories are left alone.
R=$(cd "$(dirname "$0")" && pwd); mkdir -p ~/src
for d in rvt-sheets savegate rvt-extract rvt-core rvt-qa; do [ -e ~/src/$d ] || ln -s "$R/$d" ~/src/$d; done
[ -e ~/rvt-research ] || ln -s "$R/reader" ~/rvt-research
[ -e ~/src/rvt-ballet ] || ln -s "$R" ~/src/rvt-ballet
echo "linked into $R"
