#!/bin/bash
# h1_loads.sh : remote-host job: rst_basic Roof Level 417295 element-set check (class breakdown incl. loads)
cd ~/src/rvt-sheets-vg; export PATH=$HOME/rvt-env/bin:$PATH
mkdir -p out/c10
python tools/check_elements.py ~/rvt-research/corpus/2020/18_rst_basic_sample_project.rvt 417295 > out/c10/ce417295.txt 2>&1
echo DONE
