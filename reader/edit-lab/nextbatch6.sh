cd ~/rvt-research/edit-lab; C=~/rvt-research/corpus
run() { # tag year file a b part newid
  ./h1edit.sh $2 $3 work/$1_mid.rvt cp:$4:7:0 > work/$1.log 2>&1
  PART=$6 ./h1edit.sh $2 work/$1_mid.rvt work/$1.rvt mv:$5:4:2 >> work/$1.log 2>&1
  sed "s/__A__/$4/;s/__B__/$5/;s/__N__/$7/" rb_mxg.cs > work/$1_rb.cs
  python3 oracle.py $2 $3 $1o work/$1_rb.cs > work/$1_orig.out 2>&1
  python3 oracle.py $2 work/$1.rvt $1n work/$1_rb.cs --audit > work/$1_new.out 2>&1
}
run mp56 2026 $C/2026/56_Snowdon_Towers_Sample_Electrical.rvt 1730370 1730359 Partitions/39 1771170
run mp59 2026 $C/2026/59_Snowdon_Towers_Sample_Site.rvt 1352274 1351457 Partitions/100 1384721
