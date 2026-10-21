cd ~/src/rvt-sheets-dev; export PATH=$HOME/rvt-env/bin:$PATH
F=~/rvt-research/corpus/2024/43_Snowdon_Towers_Sample_Structural.rvt
python tools/prim_lengths.py $F 124194 > ~/prim_len_124194.txt 2>&1
python tools/prim_lengths.py $F 594746 > ~/prim_len_594746.txt 2>&1
echo DONE >> ~/prim_len_594746.txt
