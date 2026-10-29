#!/usr/bin/env python3
"""make_gate_evidence.py OUT.json ROWS.tsv : oracle matrix evidence file for `python -m savegate gate open RVT <year> --evidence OUT.json`.
ROWS.tsv columns: year, row, file sha8, result (OPEN_OK / FAIL ...), date, note. Only OPEN_OK rows count; the file lists every row so a reviewer sees failures too."""
import sys,json,collections
out,rows=sys.argv[1:3]; R=[l.rstrip('\n').split('\t') for l in open(rows) if l.strip() and not l.startswith('#')]
by=collections.defaultdict(lambda:{'pass':0,'fail':0,'rows':[]})
for y,row,sha,res,date,*note in R:
    b=by[y]; b['pass' if res=='OPEN_OK' else 'fail']+=1; b['rows'].append({'row':row,'sha8':sha,'result':res,'date':date,'note':' '.join(note)})
json.dump({'oracle':'Revit API open in offline CI guest (write-lab tools/open_test.py, api_stage)','years':by},open(out,'w'),indent=1)
print({y:(v['pass'],v['fail']) for y,v in by.items()})
