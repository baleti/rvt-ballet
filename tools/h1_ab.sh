#!/bin/bash
cd ~/src/rvt-sheets-vg; export PATH=$HOME/rvt-env/bin:$PATH
F=~/rvt-research/corpus/2020/20_Residential_Sample_Project.rvt
python tools/gtree.py $F 232432 8 2>&1 | head -60
echo DONE
