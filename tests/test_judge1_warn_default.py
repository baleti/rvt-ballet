"""judge1 logs Document.GetWarnings() by default (WARN/WARNCOUNT); RVT_JUDGE1_WARN=0 turns it off. Fails on the old opt-in code."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools'))
import rvt_judge1 as j

def main():
    os.environ.pop('RVT_JUDGE1_WARN', None)
    assert 'WARNCOUNT' in j.guest_cs_text(), 'stored-warnings line must be in the default guest script'
    os.environ['RVT_JUDGE1_WARN'] = '0'
    t = j.guest_cs_text(); assert 'WARNCOUNT' not in t and '//WARNLINE' not in t
    os.environ['RVT_JUDGE1_WARN'] = '1'; assert 'WARNCOUNT' in j.guest_cs_text()
    os.environ.pop('RVT_JUDGE1_WARN', None)
    print('ok')

if __name__ == '__main__':
    main()
